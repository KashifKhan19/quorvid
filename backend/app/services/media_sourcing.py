"""
Visual sourcing for each scene: stock video/photo (Pexels/Pixabay, need a
free key) > Wikipedia article images (real photos, ZERO key required --
this is what keeps a from-scratch install from falling back to flat color
cards) > AI-generated image (if a key is configured) > generated gradient
card (guaranteed fallback -- the pipeline can never get stuck with "no
visual", but it's the last resort, not the common case).
"""

from __future__ import annotations

import glob
import hashlib
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import httpx

from ..config import CACHE_DIR, Settings

logger = logging.getLogger("app.media_sourcing")

MediaType = Literal["video", "image", "generated", "reference"]


@dataclass
class MediaAsset:
    path: Path
    type: MediaType
    width: int
    height: int


def _cache_path(key: str, suffix: str) -> Path:
    h = hashlib.sha1(key.encode()).hexdigest()[:20]
    return CACHE_DIR / f"{h}{suffix}"


_WIKI_SKIP_EXTENSIONS = (".svg", ".gif", ".djvu", ".pdf", ".ogv", ".ogg", ".webm", ".tif", ".tiff")
_WIKI_HEADERS = {"User-Agent": "Quorvid/1.0 (self-hosted video generator; no contact configured)"}


# Content presets for CreateVideoRequest.visual_filter. Matched as whole words against the
# stock provider's own description of each result (Pexels URL slug/alt text, Pixabay tags) --
# added after a Christmas-tree clip, a skull poster and a red face-like blur all landed in
# Islamic-channel videos from perfectly innocent queries ("family video call", "antique scale").
_FAMILY_BLOCKED = {
    "halloween", "skull", "skulls", "skeleton", "skeletons", "zombie", "zombies", "horror", "scary",
    "creepy", "ghost", "ghosts", "demon", "demons", "devil", "satan", "satanic", "witch", "witches",
    "blood", "bloody", "gore", "corpse", "beer", "wine", "whiskey", "vodka", "alcohol", "cocktail",
    "cocktails", "drunk", "bikini", "swimsuit", "lingerie", "underwear", "sexy", "nude", "kiss",
    "kissing", "nightclub", "casino", "gambling", "cigarette", "smoking", "weapon", "gun", "guns",
}
_ISLAMIC_BLOCKED = _FAMILY_BLOCKED | {
    "christmas", "xmas", "santa", "claus", "easter", "valentine", "valentines", "diwali", "holi",
    "hanukkah", "church", "cathedral", "chapel", "cross", "crucifix", "jesus", "christ", "nativity",
    "buddha", "buddhist", "buddhism", "hindu", "hinduism", "ganesh", "ganesha", "shiva", "krishna",
    "idol", "idols", "statue", "statues", "pagoda", "shrine", "temple", "monk", "monks", "tarot",
    "zodiac", "astrology", "torah", "hebrew", "jewish", "judaism", "synagogue", "menorah", "rabbi", "bible", "biblical",
    "gospel", "angel", "angels", "worship", "singing", "tibetan", "meditation", "yoga", "handcuffs", "prison", "stained", "glass", "lipstick", "makeup",
    "pig", "pigs", "pork", "bacon", "ham", "dog", "dogs", "party", "parties",
    "dance", "dancing", "dancer", "concert", "dj", "guitar", "club", "bar", "pub", "romance",
    "romantic", "couple", "date", "tattoo", "tattoos",
}
_FILTER_PRESETS = {"none": set(), "family": _FAMILY_BLOCKED, "islamic": _ISLAMIC_BLOCKED}


def blocked_terms_for(preset: str, extra: list[str]) -> frozenset[str]:
    terms = set(_FILTER_PRESETS.get((preset or "none").lower(), set()))
    terms |= {t.strip().lower() for t in extra if t and t.strip()}
    return frozenset(terms)


def _describes_blocked(description: str, blocked: frozenset[str]) -> bool:
    if not blocked:
        return False
    return any(w in blocked for w in re.findall(r"[a-z]+", description.lower()))


def _pick_relevant(items: list):
    """Picks from just the top 2 of a relevance-ranked search result list --
    Pexels/Pixabay rank by match quality, so favoring the front of the list
    matters more for topical accuracy than randomizing across the full page
    (which was pulling in near-irrelevant results for niche/specific
    queries, e.g. unrelated footage surfacing for a specific historical
    term). Keeps a little variety without sacrificing relevance."""
    return random.choice(items[:2]) if len(items) > 1 else items[0]


class MediaSourcer:
    def __init__(self, settings: Settings, blocked_terms: frozenset[str] = frozenset()):
        self.settings = settings
        self.blocked = blocked_terms
        # Filtered and unfiltered searches for the same query can pick different results, so
        # they must not share a cache entry (a blocked clip cached by an unfiltered run would
        # otherwise be reused as-is).
        self._cache_tag = (
            ":filter=" + hashlib.sha1(",".join(sorted(blocked_terms)).encode()).hexdigest()[:8]
            if blocked_terms else ""
        )
        # More candidates to choose from when some will be filtered out.
        self._per_page = 15 if blocked_terms else 5

    def _allowed(self, items: list, describe) -> list:
        kept = [it for it in items if not _describes_blocked(describe(it), self.blocked)]
        if len(kept) < len(items):
            logger.info("visual filter skipped %d of %d stock results", len(items) - len(kept), len(items))
        return kept

    # Wikipedia's "pageimages" lead image for a film/game/show article is very often its official
    # poster/box art -- Wikipedia hosts those under a narrow "non-free use, for identifying THIS
    # encyclopedia article only" exception that does not extend to reuse elsewhere. Safe for most
    # topics (nature, history, science -- genuinely freely-licensed photos), but not safe to risk
    # for content that's specifically ABOUT a copyrighted film/show/game, where a title-matching
    # search is disproportionately likely to land exactly on that non-free poster.
    _SKIP_WIKIPEDIA_FOR = {"movie_explainer", "game_lore"}

    # For these two types, a scene-specific illustration ("a hooded figure reaching for a
    # spinning top on a rain-streaked ledge") is more useful than generic mood stock footage
    # ("dream layers") -- so when one was written and an AI key is configured, try it FIRST
    # rather than only as a last resort.
    _PREFER_ILLUSTRATION_FOR = {"movie_explainer", "game_lore"}

    def resolve_reference_image(self, asset_id: str) -> Optional[MediaAsset]:
        """Looks up a user-uploaded reference image by id. Returns None (never raises) if
        it's missing/unreadable so a bad id can never take down a render -- the pipeline
        falls back to normal visual sourcing for that scene in that case."""
        from ..config import IMAGE_UPLOADS_DIR
        matches = list(IMAGE_UPLOADS_DIR.glob(f"{glob.escape(asset_id)}.*"))
        if not matches:
            logger.warning("Reference image %s not found on disk", asset_id)
            return None
        try:
            return self._probe_asset(matches[0], "reference")
        except Exception:
            logger.warning("Reference image %s could not be read", asset_id, exc_info=True)
            return None

    async def get_visual_for_scene(
        self, query: str, aspect_ratio: str, prefer: str = "auto", video_type: str = "",
        illustration_prompt: str = "",
    ) -> MediaAsset:
        orientation = "portrait" if aspect_ratio == "9:16" else ("square" if aspect_ratio == "1:1" else "landscape")
        art_prompt = illustration_prompt.strip() or query

        # "ai_video" (real AI-generated video clips, real per-second cost) is deliberately
        # its OWN prefer value, never bundled into "auto" -- unlike every other visual tier
        # in this waterfall, this one costs real money per scene, so it must be explicitly
        # chosen by the user, never triggered silently. If it fails (no credits, API error,
        # not configured), it falls through to the same stock/AI-image/gradient waterfall
        # "auto" uses, rather than leaving the scene with nothing.
        if prefer == "ai_video":
            asset = await self._try(self._runway_video_clip, query, art_prompt, aspect_ratio, video_type)
            if asset:
                return asset

        if prefer == "ai" and self.settings.STABILITY_API_KEY:
            asset = await self._try(self._stability_image, art_prompt, aspect_ratio, video_type)
            if asset:
                return asset

        if (
            prefer in ("auto", "ai_video") and self.settings.STABILITY_API_KEY
            and video_type in self._PREFER_ILLUSTRATION_FOR and illustration_prompt.strip()
        ):
            asset = await self._try(self._stability_image, art_prompt, aspect_ratio, video_type)
            if asset:
                return asset

        if prefer in ("stock", "auto", "ai_video"):
            providers = [self._pexels_video, self._pixabay_video, self._pexels_photo, self._pixabay_photo]
            if video_type not in self._SKIP_WIKIPEDIA_FOR:
                providers.append(self._wikipedia_photo)  # zero-key fallback -- real photos, not gradients
            for fn in providers:
                asset = await self._try(fn, query, orientation)
                if asset:
                    return asset

        if prefer in ("auto", "ai_video") and self.settings.STABILITY_API_KEY:
            asset = await self._try(self._stability_image, art_prompt, aspect_ratio, video_type)
            if asset:
                return asset

        return self._generated_fallback(query, aspect_ratio)

    @staticmethod
    async def _try(fn, *args):
        try:
            return await fn(*args)
        except Exception as exc:  # noqa: BLE001
            logger.info("visual source %s failed for %r: %s", fn.__name__, args, exc)
            return None

    # ---- Pexels -----------------------------------------------------------------

    async def _pexels_video(self, query: str, orientation: str) -> Optional[MediaAsset]:
        if not self.settings.pexels_configured:
            return None
        cache = _cache_path(f"pexels-video:{query}:{orientation}{self._cache_tag}", ".mp4")
        if cache.exists():
            return self._probe_asset(cache, "video")

        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": self.settings.PEXELS_API_KEY},
                params={"query": query, "orientation": orientation, "per_page": self._per_page, "size": "medium"},
            )
            resp.raise_for_status()
            videos = self._allowed(
                resp.json().get("videos", []),
                lambda v: f"{v.get('url', '')} {' '.join(map(str, v.get('tags') or []))}",
            )
            if not videos:
                return None
            video = _pick_relevant(videos)
            files = sorted(video["video_files"], key=lambda f: f.get("width", 0))
            target = next((f for f in files if 640 <= f.get("width", 0) <= 1600), files[-1])
            await _download(client, target["link"], cache)

        return self._probe_asset(cache, "video")

    async def _pexels_photo(self, query: str, orientation: str) -> Optional[MediaAsset]:
        if not self.settings.pexels_configured:
            return None
        cache = _cache_path(f"pexels-photo:{query}:{orientation}{self._cache_tag}", ".jpg")
        if cache.exists():
            return self._probe_asset(cache, "image")

        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": self.settings.PEXELS_API_KEY},
                params={"query": query, "orientation": orientation, "per_page": self._per_page},
            )
            resp.raise_for_status()
            photos = self._allowed(
                resp.json().get("photos", []), lambda ph: f"{ph.get('url', '')} {ph.get('alt') or ''}",
            )
            if not photos:
                return None
            photo = _pick_relevant(photos)
            await _download(client, photo["src"]["large2x"], cache)

        return self._probe_asset(cache, "image")

    # ---- Pixabay -----------------------------------------------------------------

    async def _pixabay_video(self, query: str, orientation: str) -> Optional[MediaAsset]:
        if not self.settings.pixabay_configured:
            return None
        cache = _cache_path(f"pixabay-video:{query}:{orientation}{self._cache_tag}", ".mp4")
        if cache.exists():
            return self._probe_asset(cache, "video")

        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                "https://pixabay.com/api/videos/",
                params={"key": self.settings.PIXABAY_API_KEY, "q": query, "per_page": 20},
            )
            resp.raise_for_status()
            hits = self._allowed(resp.json().get("hits", []), lambda h: h.get("tags", ""))
            wanted_portrait = orientation == "portrait"
            hits = [h for h in hits if (h["videos"]["medium"]["height"] > h["videos"]["medium"]["width"]) == wanted_portrait] or hits
            if not hits:
                return None
            hit = _pick_relevant(hits)
            await _download(client, hit["videos"]["medium"]["url"], cache)

        return self._probe_asset(cache, "video")

    async def _pixabay_photo(self, query: str, orientation: str) -> Optional[MediaAsset]:
        if not self.settings.pixabay_configured:
            return None
        cache = _cache_path(f"pixabay-photo:{query}:{orientation}{self._cache_tag}", ".jpg")
        if cache.exists():
            return self._probe_asset(cache, "image")

        po = "vertical" if orientation == "portrait" else ("horizontal" if orientation == "landscape" else "all")
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                "https://pixabay.com/api/",
                params={"key": self.settings.PIXABAY_API_KEY, "q": query, "orientation": po, "per_page": 20, "image_type": "photo"},
            )
            resp.raise_for_status()
            hits = self._allowed(resp.json().get("hits", []), lambda h: h.get("tags", ""))
            if not hits:
                return None
            hit = _pick_relevant(hits)
            await _download(client, hit["largeImageURL"], cache)

        return self._probe_asset(cache, "image")

    # ---- Wikipedia (zero-key, real photos) -----------------------------------------

    async def _wikipedia_photo(self, query: str, orientation: str) -> Optional[MediaAsset]:
        """No API key needed: searches Wikipedia articles matching the query and
        uses the article's lead image. Good hit rate for concrete/photographable
        subjects; filtered to skip maps/diagrams/icons (svg) and non-image files
        so it doesn't hand back something that looks bad as a video background."""
        cache = _cache_path(f"wikipedia:{query}", ".jpg")
        if cache.exists():
            return self._probe_asset(cache, "image")

        async with httpx.AsyncClient(timeout=15, headers=_WIKI_HEADERS) as client:
            resp = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 10,
                    "prop": "pageimages", "piprop": "original", "format": "json",
                },
            )
            resp.raise_for_status()
            pages = list(resp.json().get("query", {}).get("pages", {}).values())

            candidates = []
            for p in pages:
                src = (p.get("original") or {}).get("source")
                if not src:
                    continue
                if src.lower().split("?")[0].endswith(_WIKI_SKIP_EXTENSIONS):
                    continue
                width, height = p["original"].get("width", 0), p["original"].get("height", 0)
                if width < 500 or height < 350:  # too small to hold up as a video background
                    continue
                candidates.append(src)

            if not candidates:
                return None

            await _download(client, _pick_relevant(candidates), cache)

        return self._probe_asset(cache, "image")

    # ---- AI image generation (optional) -------------------------------------------

    # The generation style needs to match the content, not just "look impressive" -- a
    # photorealistic style suffix on every request meant "cartoon" videos were coming back as
    # realistic sci-fi renders instead of anything resembling an animated cartoon.
    _STYLE_SUFFIX_BY_TYPE = {
        "cartoon": "vibrant 2D/3D animated cartoon style, colorful, family-friendly, Pixar-like rendering",
        "movie_explainer": "cinematic, dramatic lighting, high detail, professional film still",
        "game_lore": "fantasy concept art, painterly, dramatic lighting, high detail digital illustration",
        "motivational": "cinematic, high detail, professional photography, warm inspiring light",
        "history": "cinematic, high detail, professional photography, historical atmosphere",
        "story": "cinematic, high detail, professional photography, moody atmosphere",
    }
    _DEFAULT_STYLE_SUFFIX = "cinematic, high detail, professional photography"

    async def _stability_image(self, query: str, aspect_ratio: str, video_type: str = "") -> Optional[MediaAsset]:
        if not self.settings.STABILITY_API_KEY:
            return None
        cache = _cache_path(f"stability:{query}:{aspect_ratio}:{video_type}", ".png")
        if cache.exists():
            return self._probe_asset(cache, "image")

        style = self._STYLE_SUFFIX_BY_TYPE.get(video_type, self._DEFAULT_STYLE_SUFFIX)
        ar = {"16:9": "16:9", "9:16": "9:16", "1:1": "1:1"}.get(aspect_ratio, "16:9")
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                "https://api.stability.ai/v2beta/stable-image/generate/core",
                headers={"Authorization": f"Bearer {self.settings.STABILITY_API_KEY}", "Accept": "image/*"},
                files={"none": ""},
                data={"prompt": f"{query}, {style}", "aspect_ratio": ar, "output_format": "png"},
            )
            resp.raise_for_status()
            cache.write_bytes(resp.content)

        return self._probe_asset(cache, "image")

    async def _runway_video_clip(
        self, query: str, art_prompt: str, aspect_ratio: str, video_type: str = "",
    ) -> Optional[MediaAsset]:
        """A real AI-generated video clip (not a still image panned via Ken Burns) --
        real per-second cost, requires RUNWAY_API_KEY. Generates a starting frame first
        (Stability if configured, else whatever stock/Wikipedia photo is available -- the
        video model just needs SOME image to animate) and animates it. A fixed clip length
        is requested (not the scene's exact duration) -- the existing render pipeline
        already trims/loops video assets of any length to fit a scene, exactly like stock
        footage, so there's no need to match duration exactly here."""
        if not self.settings.ai_video_provider_configured:
            return None
        from .video_gen import VideoGenError, generate_video_clip

        cache = _cache_path(f"runway-video:{query}:{aspect_ratio}:{video_type}", ".mp4")
        if cache.exists():
            return self._probe_asset(cache, "video")

        source_asset = None
        if self.settings.STABILITY_API_KEY:
            source_asset = await self._try(self._stability_image, art_prompt, aspect_ratio, video_type)
        if source_asset is None:
            orientation = "portrait" if aspect_ratio == "9:16" else ("square" if aspect_ratio == "1:1" else "landscape")
            for fn in (self._pexels_photo, self._pixabay_photo, self._wikipedia_photo):
                source_asset = await self._try(fn, query, orientation)
                if source_asset:
                    break
        if source_asset is None:
            logger.info("Runway video generation skipped for %r: no source image available to animate", query)
            return None

        style = self._STYLE_SUFFIX_BY_TYPE.get(video_type, self._DEFAULT_STYLE_SUFFIX)
        full_prompt = f"{art_prompt}, {style}"
        generated = False
        # Replicate first (takes normal cards, verified working); Runway only as the fallback.
        if self.settings.replicate_configured:
            from .replicate_video import ReplicateVideoError, generate_clip
            try:
                await generate_clip(
                    self.settings, full_prompt, aspect_ratio, 5, "480p", cache,
                    image_bytes=source_asset.path.read_bytes(),
                )
                generated = True
            except ReplicateVideoError:
                logger.info("Replicate video generation failed for %r", query, exc_info=True)
        if not generated and self.settings.runway_configured:
            try:
                await generate_video_clip(self.settings, source_asset.path, full_prompt, aspect_ratio, duration=5, out_path=cache)
                generated = True
            except VideoGenError:
                logger.info("Runway video generation failed for %r", query, exc_info=True)
        if not generated:
            return None

        return self._probe_asset(cache, "video")

    # ---- Guaranteed fallback -------------------------------------------------------

    def _generated_fallback(self, query: str, aspect_ratio: str) -> MediaAsset:
        """Procedural gradient card with the scene keywords -- always succeeds,
        no network needed. Keeps the pipeline unblockable."""
        from .visual_fallback import generate_gradient_card
        from ..models import ASPECT_RATIO_DIMENSIONS

        width, height = ASPECT_RATIO_DIMENSIONS[aspect_ratio]
        cache = _cache_path(f"gradient:{query}:{aspect_ratio}", ".png")
        if not cache.exists():
            generate_gradient_card(query, width, height, cache)
        return MediaAsset(path=cache, type="generated", width=width, height=height)

    @staticmethod
    def _probe_asset(path: Path, media_type: MediaType) -> MediaAsset:
        from .renderer import probe_dimensions
        w, h = probe_dimensions(path)
        return MediaAsset(path=path, type=media_type, width=w, height=h)


async def _download(client: httpx.AsyncClient, url: str, dest: Path) -> None:
    async with client.stream("GET", url) as resp:
        resp.raise_for_status()
        with dest.open("wb") as f:
            async for chunk in resp.aiter_bytes(1 << 16):
                f.write(chunk)


# ---- Standalone image generation ------------------------------------------------------
# Prompt + style + aspect ratio -> one image, independent of the video pipeline (no scene,
# no video_type). Deliberately separate from MediaSourcer's scene-visual methods above --
# those cache by content hash (fine for "reuse the same background for this query"), but a
# standalone generator should produce a genuinely FRESH image every time the user clicks
# Generate, even for an identical prompt/style/aspect combo, so it never writes into the
# shared visual cache.

IMAGE_STYLE_SUFFIXES = {
    "photorealistic": "photorealistic, high detail, professional photography, sharp focus",
    "cinematic": "cinematic, dramatic lighting, high detail, professional film still, shallow depth of field",
    "cartoon": "vibrant 2D/3D animated cartoon style, colorful, family-friendly, Pixar-like rendering",
    "anime": "anime style, cel-shaded, vibrant colors, detailed line art, Japanese animation",
    "fantasy_art": "fantasy concept art, painterly, dramatic lighting, high detail digital illustration",
    "digital_painting": "digital painting, detailed brushwork, rich color, concept-art quality",
    "watercolor": "watercolor painting, soft edges, delicate washes of color, textured paper",
    "three_d_render": "3D render, octane render, studio lighting, highly detailed, smooth surfaces",
    "sketch": "pencil sketch, hand-drawn line art, cross-hatching, black and white",
    "minimalist": "minimalist flat design, simple shapes, clean lines, limited color palette",
}


async def generate_standalone_image(
    settings: Settings, prompt: str, style: str, aspect_ratio: str, out_dir: Path,
) -> tuple[Path, str]:
    """Tries real AI generation first (Stability, in the chosen style), then falls through
    the same zero-key-friendly waterfall used for scene visuals -- stock photo search
    (style doesn't apply here; a search engine can't be told "in anime style"), then
    Wikipedia, then a guaranteed placeholder gradient card -- so the feature still produces
    something with no keys configured. Returns (path, provider) where provider is one of
    "ai" / "stock" / "placeholder" -- always the tier that ACTUALLY served the request, so
    the UI can be honest about it instead of passing a stock photo off as "AI generated"."""
    out_dir.mkdir(parents=True, exist_ok=True)
    from ..models import image_dimensions
    _w, _h = image_dimensions(aspect_ratio)
    orientation = "square" if _w == _h else ("portrait" if _h > _w else "landscape")
    style_suffix = IMAGE_STYLE_SUFFIXES.get(style, IMAGE_STYLE_SUFFIXES["photorealistic"])

    if settings.STABILITY_API_KEY:
        try:
            return await _standalone_stability_image(settings, prompt, style_suffix, aspect_ratio, out_dir), "ai"
        except Exception:
            logger.exception("Standalone Stability image generation failed, falling back")

    async with httpx.AsyncClient(timeout=20, headers=_WIKI_HEADERS) as client:
        for fn in (_standalone_pexels_photo, _standalone_pixabay_photo, _standalone_wikipedia_photo):
            try:
                path = await fn(settings, client, prompt, orientation, out_dir)
                if path:
                    return path, "stock"
            except Exception as exc:  # noqa: BLE001
                logger.info("standalone image fallback %s failed: %s", fn.__name__, exc)

    from .visual_fallback import generate_gradient_card
    width, height = _w, _h
    path = out_dir / "output.png"
    generate_gradient_card(prompt, width, height, path)
    return path, "placeholder"


async def _standalone_stability_image(
    settings: Settings, prompt: str, style_suffix: str, aspect_ratio: str, out_dir: Path,
) -> Path:
    # Stability accepts exactly the ratios in ImageAspectRatio; anything else falls back to square.
    ar = aspect_ratio if aspect_ratio in {"1:1", "16:9", "9:16", "4:5", "5:4", "3:2", "2:3", "21:9", "9:21"} else "1:1"
    path = out_dir / "output.png"
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.stability.ai/v2beta/stable-image/generate/core",
            headers={"Authorization": f"Bearer {settings.STABILITY_API_KEY}", "Accept": "image/*"},
            files={"none": ""},
            data={"prompt": f"{prompt}, {style_suffix}", "aspect_ratio": ar, "output_format": "png"},
        )
        resp.raise_for_status()
        path.write_bytes(resp.content)
    _crop_to_ratio(path, ar)
    return path


def _crop_to_ratio(path: Path, ratio: str) -> None:
    """Stability snaps the output to a nearby multiple of 64 (a requested 4:5 comes back as
    ~0.82), which is not what an Instagram 4:5 post or a 16:9 slot wants. Center-crop the few
    extra pixels so the saved file is exactly the requested ratio."""
    from PIL import Image

    w, h = (int(x) for x in ratio.split(":"))
    img = Image.open(path)
    target = w / h
    cur = img.width / img.height
    if abs(cur - target) < 0.002:
        return
    if cur > target:  # too wide -> trim the sides
        new_w = round(img.height * target)
        left = (img.width - new_w) // 2
        img = img.crop((left, 0, left + new_w, img.height))
    else:  # too tall -> trim top and bottom
        new_h = round(img.width / target)
        top = (img.height - new_h) // 2
        img = img.crop((0, top, img.width, top + new_h))
    img.save(path, "PNG")


async def _standalone_pexels_photo(
    settings: Settings, client: httpx.AsyncClient, query: str, orientation: str, out_dir: Path,
) -> Optional[Path]:
    if not settings.pexels_configured:
        return None
    resp = await client.get(
        "https://api.pexels.com/v1/search",
        headers={"Authorization": settings.PEXELS_API_KEY},
        params={"query": query, "orientation": orientation, "per_page": 5},
    )
    resp.raise_for_status()
    photos = resp.json().get("photos", [])
    if not photos:
        return None
    photo = _pick_relevant(photos)
    path = out_dir / "output.jpg"
    await _download(client, photo["src"]["large2x"], path)
    return path


async def _standalone_pixabay_photo(
    settings: Settings, client: httpx.AsyncClient, query: str, orientation: str, out_dir: Path,
) -> Optional[Path]:
    if not settings.pixabay_configured:
        return None
    po = "vertical" if orientation == "portrait" else ("horizontal" if orientation == "landscape" else "all")
    resp = await client.get(
        "https://pixabay.com/api/",
        params={"key": settings.PIXABAY_API_KEY, "q": query, "orientation": po, "per_page": 20, "image_type": "photo"},
    )
    resp.raise_for_status()
    hits = resp.json().get("hits", [])
    if not hits:
        return None
    hit = _pick_relevant(hits)
    path = out_dir / "output.jpg"
    await _download(client, hit["largeImageURL"], path)
    return path


async def _standalone_wikipedia_photo(
    settings: Settings, client: httpx.AsyncClient, query: str, orientation: str, out_dir: Path,
) -> Optional[Path]:
    resp = await client.get(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 10,
            "prop": "pageimages", "piprop": "original", "format": "json",
        },
    )
    resp.raise_for_status()
    pages = list(resp.json().get("query", {}).get("pages", {}).values())

    candidates = []
    for p in pages:
        src = (p.get("original") or {}).get("source")
        if not src:
            continue
        if src.lower().split("?")[0].endswith(_WIKI_SKIP_EXTENSIONS):
            continue
        width, height = p["original"].get("width", 0), p["original"].get("height", 0)
        if width < 500 or height < 350:
            continue
        candidates.append(src)

    if not candidates:
        return None
    path = out_dir / "output.jpg"
    await _download(client, _pick_relevant(candidates), path)
    return path
