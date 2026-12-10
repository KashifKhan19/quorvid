"""
Script writing: turns a topic/prompt into a structured script (list of
scenes, each with narration text + a visual search query), OR splits a
user-supplied script into the same structure.

Two modes:
  - LLM mode (LLM_API_KEY configured): calls any OpenAI-compatible
    chat-completions endpoint (OpenAI, Groq [free tier], OpenRouter,
    Together, local Ollama, ...) and asks for structured JSON scenes.
  - Template mode (no key): deterministic, topic-driven templates per
    video type. Works with zero setup so the pipeline is never blocked,
    but is intentionally simple -- plugging in an LLM key is what makes
    the writing actually good. Groq's free tier is the easiest zero-cost
    upgrade (https://console.groq.com/keys).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field

import httpx

from ..config import Settings

logger = logging.getLogger("app.script_writer")

_VISUAL_TAG = re.compile(r"^[ 	]*\[visual:\s*(.+?)\][ 	]*$", re.IGNORECASE | re.MULTILINE)

WORDS_PER_SECOND = 2.3  # average natural narration pace, used to size scene count to target duration


@dataclass
class Scene:
    narration: str
    visual_query: str
    on_screen_text: str = ""
    # Richer AI-art generation prompt for this scene's specific story beat (composition, action,
    # setting, lighting) -- used only for movie_explainer/game_lore, only when an AI image
    # provider is configured. Always original/generic description, never a copyrighted name --
    # same rule as visual_query, just with more scene-specific detail for a closer illustration.
    illustration_prompt: str = ""
    # Set when a user-uploaded reference image was matched to this scene -- when present, the
    # pipeline uses that exact image instead of sourcing stock/AI/generated visuals for it.
    reference_image_id: str = ""


@dataclass
class Script:
    title: str
    scenes: list[Scene] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(s.narration for s in self.scenes)


SYSTEM_PROMPT = """You are a professional short-form video scriptwriter who writes highly \
engaging, retention-optimized narration scripts (think top-performing YouTube Shorts/TikTok \
creators). Hook the viewer in the first sentence. Use punchy, spoken-language sentences (no \
markdown, no emojis, no stage directions). Break the script into scenes of 1-3 sentences each.

Copyright rule (always applies, especially for movie/show/game topics): describe plot, characters, \
themes, and events entirely in your OWN original words, as a critic or summarizer would. NEVER \
reproduce actual dialogue/lines from the source material beyond a single short quoted phrase (a few \
words) if truly essential -- this is a narration script, not a transcript, and it will never be \
paired with real clips/screenshots from the source, only generic mood-setting stock footage/AI art. \
Visual queries for this kind of topic must describe a GENRE/MOOD/SETTING (e.g. "dark sci-fi city", \
"medieval castle battle", "detective noir office") for stock-footage matching, never the name of a \
specific copyrighted film/show/game or an instruction to depict its actual copyrighted characters. \
When asked for an "illustration_prompt" (movie/game topics only), write a vivid ORIGINAL scene \
description for an AI image generator: describe the composition, generic character description \
("a hooded figure", "a weathered detective"), setting, action, and lighting for THIS scene's specific \
story beat -- never the copyrighted character's name/likeness or the title itself. This produces new, \
original artwork evoking the moment, not a reproduction of any actual frame.

If a numbered list of "Available reference images" is given, they are REAL photos the user uploaded (their own dog, their product, their event, etc.) -- for any scene whose actual subject matter genuinely matches one, set "reference_image_number" to that image's number, using it as the scene's visual instead of stock/AI. Be reasonably generous here: judge by real-world subject match (does this scene's content depict what's in that photo?), not exact wording overlap -- the image's caption and your narration were written independently and won't share vocabulary. Only assign an image where the match is real; most scenes typically won't have one if only 1-2 images were provided for a many-scene script. Omit the field (or use 0) when nothing matches.

Respond with ONLY valid JSON, no commentary, in this exact shape:
{
  "title": "short catchy title",
  "scenes": [
    {"narration": "...", "visual_query": "2-4 word stock-footage search query for this scene", "on_screen_text": "optional short punchy caption overlay, or empty string", "illustration_prompt": "optional, movie_explainer/game_lore only -- see instructions above", "reference_image_number": 0}
  ]
}"""

VIDEO_TYPE_GUIDANCE = {
    "history": "Tell it like a gripping historical narrative with vivid, specific detail and stakes.",
    "story": "Tell it like a compelling short story with a clear narrative arc.",
    "explainer": "Explain the topic clearly and simply, like a great teacher, building one idea at a time.",
    "motivational": "Write it with high-energy, inspiring, second-person ('you') motivational tone.",
    "listicle": "Structure it as a numbered countdown/list format (e.g. '5. ... 4. ...').",
    "news": "Write it in a crisp, factual, journalistic news-anchor tone.",
    "cartoon": "Write it in a fun, playful, family-friendly tone suitable for an animated/cartoon video.",
    "movie_explainer": (
        "Recap and analyze the film/show's plot, characters, and themes like a top movie-explainer "
        "YouTuber -- clear setup, rising tension, the big turn/twist, and payoff, plus a beat of 'why "
        "it works' analysis. Entirely in your own words (see copyright rule). Visual queries must "
        "describe mood/genre/setting only (e.g. 'tense interrogation room', 'car chase night city'), "
        "never the title or its actual characters/actors. Populate illustration_prompt for every scene "
        "with a vivid, original depiction of that scene's specific moment (generic character "
        "descriptions, setting, action, lighting -- see illustration_prompt instructions)."
    ),
    "game_lore": (
        "Explain the game's story/lore/world like a top lore-explainer YouTuber -- clear timeline of "
        "events, key characters and their motivations, and what it all means for the world/plot. "
        "Entirely in your own words (see copyright rule). Visual queries must describe mood/genre/"
        "setting only (e.g. 'ruined fantasy castle', 'cyberpunk city rain'), never the title or its "
        "actual characters. Populate illustration_prompt for every scene with a vivid, original "
        "depiction of that scene's specific moment (generic character descriptions, setting, action, "
        "lighting -- see illustration_prompt instructions)."
    ),
    "custom": "",
}

# Rotated per scene index in _write_images_only_with_template so an undescribed image
# still gets a distinct sentence instead of the exact same one repeated for every scene.
_IMAGES_ONLY_FALLBACK_PHRASES = [
    "Here's a look at {topic}.",
    "Another moment from {topic}.",
    "Take a closer look at {topic}.",
    "This captures {topic} perfectly.",
    "A glimpse into {topic}.",
    "More from {topic}.",
    "Continuing the story of {topic}.",
    "Here's another side of {topic}.",
    "A different angle on {topic}.",
    "One more look at {topic}.",
]
_IMAGES_ONLY_FALLBACK_NO_TOPIC = [
    "Here's a look at this moment.",
    "Another moment worth sharing.",
    "Take a closer look at this one.",
    "This one captures something special.",
    "A glimpse into this moment.",
    "Here's another moment.",
    "Continuing the story.",
    "Here's another side of the story.",
    "A different angle on things.",
    "One more moment worth showing.",
]


class ScriptWriter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def write_from_prompt(
        self, prompt: str, video_type: str, target_duration: int, reference_images: list[dict] | None = None,
        images_only: bool = False,
    ) -> Script:
        reference_images = reference_images or []

        if images_only and reference_images:
            # The video is built AROUND the images, not the other way around: scene count is
            # forced to match image count (one scene per image) instead of being derived from
            # target_duration, and every scene is guaranteed an image -- no stock/AI fallback.
            if self.settings.llm_configured:
                try:
                    return await self._write_images_only_with_llm(prompt, video_type, reference_images)
                except Exception:
                    logger.exception("LLM images-only script generation failed, falling back to template")
            return self._write_images_only_with_template(prompt, video_type, reference_images)

        if self.settings.llm_configured:
            try:
                # The LLM decides image placement itself (it sees both the actual scene content
                # and the image descriptions together) -- far more reliable than matching two
                # independently-written texts by shared keywords after the fact, which is what
                # broke this for real prompts: an LLM-written scene and a user's own image
                # caption essentially never share exact vocabulary, and for movie_explainer/
                # game_lore visual_query is deliberately keyword-stripped for copyright reasons,
                # so keyword matching could never have worked for those types at all.
                return await self._write_with_llm(prompt, video_type, target_duration, reference_images)
            except Exception:
                logger.exception("LLM script generation failed, falling back to template mode")
        script = self._write_with_template(prompt, video_type, target_duration)
        await self._assign_reference_images(script, reference_images)
        return script

    async def script_from_user_text(
        self, raw_text: str, reference_images: list[dict] | None = None, images_only: bool = False,
    ) -> Script:
        """Splits a user-supplied script into scenes. Paragraph breaks = scene breaks;
        a paragraph with no breaks is chunked into ~2-sentence scenes."""
        reference_images = reference_images or []
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw_text.strip()) if p.strip()]
        if len(paragraphs) <= 1:
            # One block with no blank lines: it gets chunked into ~2-sentence scenes below, so a
            # "[visual: ...]" tag can't apply to a specific scene -- drop tags rather than let
            # them be spoken as narration.
            sentences = re.split(r"(?<=[.!?])\s+", _VISUAL_TAG.sub("", raw_text).strip())
            paragraphs = [" ".join(sentences[i:i + 2]) for i in range(0, len(sentences), 2)]

        # A paragraph can pin its own stock-footage search with a trailing "[visual: ...]" line
        # (stripped from the narration). Scenes without one get queries from the LLM when it's
        # configured -- raw keyword extraction from a sentence ("first honey extremely low")
        # finds mismatched footage, which is the weakest part of a pasted-script video.
        explicit: list[str] = []
        narrations: list[str] = []
        for p in paragraphs:
            tag = _VISUAL_TAG.search(p)
            explicit.append(tag.group(1).strip() if tag else "")
            narrations.append(_VISUAL_TAG.sub("", p).strip())
        paragraphs = narrations

        queries = list(explicit)
        missing = [i for i, q in enumerate(queries) if not q]
        if missing and self.settings.llm_configured:
            try:
                generated = await self._llm_visual_queries([paragraphs[i] for i in missing])
                for i, q in zip(missing, generated):
                    queries[i] = q
            except Exception:
                logger.exception("LLM visual-query generation failed, falling back to keyword extraction")
        scenes = [
            Scene(narration=p, visual_query=queries[i] or _fallback_visual_query(p, i))
            for i, p in enumerate(paragraphs) if p.strip()
        ]
        title = _keywords_from_text(paragraphs[0], max_words=6).title() if paragraphs else "Untitled"
        script = Script(title=title, scenes=scenes)
        await self._assign_reference_images(script, reference_images)

        if images_only and reference_images:
            # The user already wrote their own scenes -- we can't force the narration to match
            # image count, but "images only" still means no stock/AI ever, so any scene that
            # didn't get a confident match falls back to round-robin through the provided
            # images rather than sourcing an outside visual.
            _fill_unmatched_with_round_robin(script, reference_images)

        return script

    async def _llm_visual_queries(self, narrations: list[str]) -> list[str]:
        """One stock-footage search query per narration paragraph, written by the LLM so it
        describes something actually filmable that illustrates the line."""
        numbered = "\n\n".join(f"[{i + 1}] {n}" for i, n in enumerate(narrations))
        payload = {
            "model": self.settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": (
                    "You pick stock-footage search queries for a narrated video. For each numbered "
                    "narration paragraph, write ONE query (2-5 words) for a concrete, filmable, "
                    "visually striking shot that illustrates that paragraph -- real subjects, "
                    "places, objects, animals or actions (e.g. 'honey dripping golden spoon', "
                    "'egyptian pyramids sunset aerial'). Never abstract concepts, never people's "
                    "names, never text. Prefer cinematic nature/science/macro footage that stock "
                    "libraries actually have. Reply ONLY with JSON: {\"queries\": [\"...\", ...]} "
                    "with exactly one query per paragraph, in order."
                )},
                {"role": "user", "content": numbered},
            ],
            "temperature": 0.4,
            "response_format": {"type": "json_object"},
            "max_tokens": 4000,
        }
        data = json.loads(await self._post_chat_completion(payload))
        queries = [str(q).strip() for q in data.get("queries", [])]
        if len(queries) != len(narrations):
            raise ValueError(f"expected {len(narrations)} queries, got {len(queries)}")
        return queries

    async def _assign_reference_images(self, script: Script, reference_images: list[dict]) -> None:
        """Used for the template-writer and user-pasted-script paths (the LLM-script path
        decides this itself, inline, with full generation context -- see _write_with_llm).
        Tries an LLM call for the same semantic-match reasoning when a key is available (a
        user's own script and a user's own image caption share even less vocabulary than an
        LLM script does, so keyword matching is at its weakest exactly here); falls back to
        keyword overlap only when no LLM is configured at all."""
        if not reference_images:
            return
        if self.settings.llm_configured:
            try:
                await self._llm_assign_reference_images(script, reference_images)
                return
            except Exception:
                logger.exception("LLM reference-image matching failed, falling back to keyword overlap")
        _match_reference_images(script, reference_images)

    async def _llm_assign_reference_images(self, script: Script, reference_images: list[dict]) -> None:
        images_block = "\n".join(f"[{i + 1}] {img.get('description', '').strip()}" for i, img in enumerate(reference_images))
        scenes_block = "\n".join(f"{i + 1}. {s.narration}" for i, s in enumerate(script.scenes))
        user_prompt = (
            "Available reference images (real photos the user uploaded):\n"
            f"{images_block}\n\n"
            "Script scenes:\n"
            f"{scenes_block}\n\n"
            "For each scene number, decide which image number (if any) genuinely depicts that "
            "scene's subject matter -- judge by real-world content match, not shared wording "
            "(the scenes and image captions were written independently). Only assign an image "
            "where the match is real; most scenes should get none if few images were provided."
        )
        payload = {
            "model": self.settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": (
                    'Respond with ONLY valid JSON: {"assignments": [{"scene": 1, "image": 2}, ...]}. '
                    "Omit scenes with no genuine match -- do not force an assignment for every scene."
                )},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "max_tokens": 2000,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.LLM_API_KEY}"},
                json=payload,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

        data = json.loads(content)
        for assignment in data.get("assignments", []):
            scene_num, image_num = assignment.get("scene"), assignment.get("image")
            if not (isinstance(scene_num, int) and isinstance(image_num, int)):
                continue
            if 1 <= scene_num <= len(script.scenes) and 1 <= image_num <= len(reference_images):
                script.scenes[scene_num - 1].reference_image_id = reference_images[image_num - 1].get("asset_id", "")

    # Scenes per LLM call. ~18s of narration per scene is what this model naturally produces
    # at good pacing, so this is ~4-5 minutes of video per call -- verified safe against
    # Groq's free-tier 8,000 tokens/minute cap for this model. A video longer than that used
    # to silently plateau around ~4-5 minutes regardless of the requested duration, since a
    # single completion beyond this size risks that cap; long videos now get split across
    # multiple chained chunk calls instead (see _write_with_llm below), each one staying
    # under this same tested-safe size.
    _CHUNK_SCENE_TARGET = 14

    async def _write_with_llm(
        self, prompt: str, video_type: str, target_duration: int, reference_images: list[dict] | None = None,
    ) -> Script:
        guidance = VIDEO_TYPE_GUIDANCE.get(video_type, "")
        reference_images = reference_images or []
        target_words = int(target_duration * WORDS_PER_SECOND)
        target_scenes = max(5, round(target_duration / 18))

        if target_scenes <= self._CHUNK_SCENE_TARGET:
            # Common case (up to ~5 min): one completion, same call shape this has always used.
            title, scenes = await self._write_scenes_chunk(
                prompt, video_type, guidance, target_words, target_scenes, reference_images,
            )
            if not scenes:
                raise ValueError("LLM returned no usable scenes")
            return Script(title=title, scenes=scenes)

        # Longer videos: chained chunk calls, each capped at _CHUNK_SCENE_TARGET scenes. Every
        # chunk after the first is given the narration written so far as context, so it
        # continues the story instead of repeating the hook or contradicting earlier scenes;
        # the LAST chunk is explicitly told to wrap up with a real conclusion rather than just
        # stopping when it hits its scene count. A small delay between calls gives Groq's
        # per-minute budget room to recover between chunks rather than relying purely on the
        # 429 retry to absorb it.
        n_chunks = -(-target_scenes // self._CHUNK_SCENE_TARGET)  # ceil division
        all_scenes: list[Scene] = []
        title = prompt
        for i in range(n_chunks):
            chunk_n = target_scenes // n_chunks + (1 if i < target_scenes % n_chunks else 0)
            chunk_words = int(chunk_n * 18 * WORDS_PER_SECOND)
            prior_narration = "\n\n".join(s.narration for s in all_scenes) if i > 0 else None
            chunk_title, chunk_scenes = await self._write_scenes_chunk(
                prompt, video_type, guidance, chunk_words, chunk_n, reference_images,
                prior_narration=prior_narration, is_final=(i == n_chunks - 1),
            )
            if i == 0 and chunk_title:
                title = chunk_title
            all_scenes.extend(chunk_scenes)
            logger.info("Long-video script chunk %d/%d: %d scenes (running total %d)", i + 1, n_chunks, len(chunk_scenes), len(all_scenes))
            if i < n_chunks - 1:
                await asyncio.sleep(2.5)

        if not all_scenes:
            raise ValueError("LLM returned no usable scenes")
        return Script(title=title, scenes=all_scenes)

    async def _write_scenes_chunk(
        self, prompt: str, video_type: str, guidance: str, target_words: int, target_scenes: int,
        reference_images: list[dict], prior_narration: str | None = None, is_final: bool = True,
    ) -> tuple[str, list[Scene]]:
        """One LLM call producing target_scenes scenes -- the whole script when called
        directly from write_from_prompt's single-chunk path (prior_narration=None,
        is_final=True), or one link in a longer chain otherwise."""
        user_prompt = f"Topic: {prompt}\nVideo type: {video_type}. {guidance}\n"

        if prior_narration:
            user_prompt += (
                f"\nThis is a CONTINUATION of an ongoing script -- do NOT repeat the hook/intro "
                f"or re-introduce the topic from scratch, and do NOT repeat anything already "
                f"covered. Story so far (continue naturally from where this leaves off):\n"
                f"---\n{prior_narration}\n---\n"
            )

        user_prompt += (
            f"\nWrite {'the next' if prior_narration else 'a total of'} about {target_words} words "
            f"split across approximately {target_scenes} scenes (each scene ~2-3 sentences, "
            f"~15-20 seconds spoken). Hit this scene count -- do not stop early just because the "
            f"topic feels covered; add more depth, detail, examples, or sub-stories to fill the "
            f"requested length.\n"
            f"Every fact must be plausible and non-fabricated-sounding for a general topic; "
            f"if you are unsure of a specific statistic, speak generally instead of inventing a number."
        )
        if is_final and prior_narration:
            user_prompt += (
                "\nThis is the FINAL part of the script -- the last scene should land a real "
                "conclusion (wrap up the point/story), not just stop mid-thought."
            )
        if reference_images:
            images_block = "\n".join(f"[{i + 1}] {img.get('description', '').strip()}" for i, img in enumerate(reference_images))
            user_prompt += f"\n\nAvailable reference images (see system instructions for how to use these):\n{images_block}"

        payload = {
            "model": self.settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.85,
            "response_format": {"type": "json_object"},
            # Without an explicit budget, "reasoning" models (Groq's gpt-oss family, o-series,
            # etc.) can spend their entire default token allowance on hidden reasoning and
            # return an EMPTY final answer -- surfacing as a 400 "json_validate_failed" with
            # no indication it was a token-budget problem. This isn't optional headroom.
            "max_tokens": 6000,
        }

        content = await self._post_chat_completion(payload)
        data = json.loads(content)
        scenes = []
        for s in data.get("scenes", []):
            if not s.get("narration", "").strip():
                continue
            reference_image_id = ""
            image_number = s.get("reference_image_number") or 0
            if reference_images and isinstance(image_number, int) and 1 <= image_number <= len(reference_images):
                reference_image_id = reference_images[image_number - 1].get("asset_id", "")
            scenes.append(Scene(
                narration=s["narration"].strip(),
                visual_query=s.get("visual_query", "").strip() or _keywords_from_text(s["narration"]),
                on_screen_text=s.get("on_screen_text", "").strip(),
                illustration_prompt=s.get("illustration_prompt", "").strip(),
                reference_image_id=reference_image_id,
            ))
        return (data.get("title") or "").strip(), scenes

    def _write_with_template(self, prompt: str, video_type: str, target_duration: int) -> Script:
        topic = prompt.strip().rstrip(".")
        target_words = int(target_duration * WORDS_PER_SECOND)
        n_beats = max(3, min(10, target_words // 25))

        hooks = {
            "history": f"What really happened with {topic} changed everything that came after it.",
            "story": f"This is the story of {topic}, and it doesn't go the way you'd expect.",
            "explainer": f"Here's what most people get wrong about {topic}.",
            "motivational": f"If you've been putting off {topic}, this is your sign to stop waiting.",
            "listicle": f"Here are the things about {topic} nobody tells you.",
            "news": f"Here's what's happening with {topic} right now.",
            "cartoon": f"Let's go on an adventure and learn all about {topic}!",
            "movie_explainer": f"Here's what {topic} was really about -- and the part most people miss.",
            "game_lore": f"The lore of {topic} runs deeper than most players realize. Here's the story.",
            "custom": f"Let's talk about {topic}.",
        }
        beat_templates = [
            "It starts with a simple idea: {topic} matters more than people assume.",
            "The key thing to understand about {topic} is how it actually works in practice.",
            "A lot of the confusion around {topic} comes down to one overlooked detail.",
            "Once you see {topic} this way, it's hard to unsee it.",
            "There's a common misconception about {topic} that's worth clearing up here.",
            "This is where {topic} gets genuinely interesting.",
            "The impact of {topic} shows up in places you might not expect.",
            "Here's the part about {topic} that most explanations skip over.",
            "Put simply, {topic} comes down to a few core principles.",
            "So what does this mean for you, practically speaking?",
        ]
        outros = {
            "history": f"And that's the story of {topic} -- one that still shapes things today.",
            "story": f"And that's how the story of {topic} came to an end.",
            "explainer": f"So now you know what {topic} is really about.",
            "motivational": "Now go do something about it. You've got this.",
            "listicle": f"And that wraps up what you need to know about {topic}.",
            "news": "We'll keep following this story as it develops.",
            "cartoon": f"Wasn't that a fun adventure learning about {topic}? See you next time!",
            "movie_explainer": f"And that's the real story behind {topic} -- now you're in on it.",
            "game_lore": f"That's the lore of {topic}, at least as far as we know so far.",
            "custom": f"That's the essential story of {topic}.",
        }

        # Template narration reuses the same {topic} phrase in every beat, which -- with no
        # LLM to vary the wording -- means a naive keyword extraction would hand every single
        # scene the SAME visual search query (same stock clip/gradient repeated the whole
        # video, looking static/placeholder-y). Rotating a visual "angle" per scene keeps the
        # narration coherent while giving every scene a genuinely different visual query.
        angles = _visual_angles(video_type)
        opening_angles = {
            "history": "ancient historical scene", "story": "cinematic opening scene",
            "explainer": "concept overview", "motivational": "sunrise beginning",
            "listicle": "bold title screen", "news": "breaking news studio",
            "cartoon": "colorful adventure start", "movie_explainer": "cinematic film reel",
            "game_lore": "fantasy game world", "custom": "abstract intro",
        }
        closing_angles = {
            "history": "historical legacy monument", "story": "story ending scene",
            "explainer": "clear summary", "motivational": "triumphant achievement",
            "listicle": "recap checklist", "news": "news closing shot",
            "cartoon": "happy ending celebration", "movie_explainer": "dramatic movie credits",
            "game_lore": "epic game landscape", "custom": "abstract outro",
        }

        # For movie/game topics the query must never carry the actual title into a stock search
        # or (worse) an AI-image prompt -- mood/genre words alone are both safer and, in practice,
        # what actually matches real stock footage (libraries don't carry scenes from named films).
        _title_unsafe_types = {"movie_explainer", "game_lore"}

        def q(angle: str) -> str:
            if video_type in _title_unsafe_types:
                return angle
            return _keywords_from_text(f"{topic} {angle}", max_words=5)

        scenes = [Scene(
            narration=hooks.get(video_type, hooks["custom"]),
            visual_query=q(opening_angles.get(video_type, opening_angles["custom"])),
        )]
        for i in range(n_beats):
            text = beat_templates[i % len(beat_templates)].format(topic=topic)
            scenes.append(Scene(narration=text, visual_query=q(angles[i % len(angles)])))
        scenes.append(Scene(
            narration=outros.get(video_type, outros["custom"]),
            visual_query=q(closing_angles.get(video_type, closing_angles["custom"])),
        ))

        return Script(title=topic.title()[:80], scenes=scenes)

    async def _write_images_only_with_llm(
        self, prompt: str, video_type: str, reference_images: list[dict],
    ) -> Script:
        """Images-only prompt mode: scene count is forced to exactly len(reference_images) --
        one scene per image, every image used exactly once -- and the LLM is told to build the
        narration AROUND the images (in whatever order tells the best story) rather than write
        independently and hope images fit afterward. The response is validated as a strict
        bijection between scenes and images; any mismatch (wrong scene count, a duplicated or
        missing image_number) is deterministically repaired so no uploaded image is ever
        silently dropped and none is used twice."""
        guidance = VIDEO_TYPE_GUIDANCE.get(video_type, "")
        n = len(reference_images)
        images_block = "\n".join(f"[{i + 1}] {img.get('description', '').strip()}" for i, img in enumerate(reference_images))
        system_prompt = (
            "You are a professional short-form video scriptwriter. You are writing a video built "
            f"ENTIRELY around a fixed set of user-uploaded photos -- there is no other visual source. "
            f"You are given exactly {n} images. Write EXACTLY {n} scenes, one scene per image, using "
            "EVERY image EXACTLY ONCE. Choose whatever order tells the best story (not necessarily the "
            "order the images were given). Each scene's narration must genuinely describe or relate to "
            "what its assigned image shows. Hook the viewer in the first sentence. Punchy, spoken-"
            "language sentences, no markdown, no emojis.\n\n"
            "Respond with ONLY valid JSON, no commentary, in this exact shape:\n"
            '{"title": "short catchy title", "scenes": '
            '[{"narration": "...", "on_screen_text": "optional short caption or empty string", "image_number": 1}]}\n'
            f'The "scenes" array must have EXACTLY {n} entries, and "image_number" values across all '
            f"scenes must be a permutation of 1..{n} -- every number used exactly once, none repeated, none skipped."
        )
        user_prompt = (
            f"Topic / theme: {prompt or 'Tell a good story around these photos.'}\n"
            f"Video type: {video_type}. {guidance}\n\n"
            f"Available images:\n{images_block}"
        )
        payload = {
            "model": self.settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.8,
            "response_format": {"type": "json_object"},
            "max_tokens": 4000,
        }

        # This is the flagship "images only" path, and the fallback below it (the template
        # writer) is a genuinely worse experience when descriptions are sparse/empty -- it has
        # no per-image detail to write from, so it ends up repeating the same generic sentence
        # for every scene (this is exactly how a real report came in: 9 images, no descriptions,
        # one transient LLM failure, and the video came back as the same sentence 9 times). A
        # single blind failure (network blip, malformed JSON, a non-429 provider hiccup) is
        # common enough with free-tier LLM APIs that it shouldn't be allowed to immediately
        # degrade quality this much -- so this retries once on ANY failure, not just 429,
        # before letting the caller fall through to the template writer.
        last_exc: Exception = ValueError("images-only LLM call never ran")
        for attempt in range(2):
            try:
                content = await self._post_chat_completion(payload)
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt == 0:
                    logger.info("Images-only LLM call failed (%s), retrying once after 3s", exc)
                    await asyncio.sleep(3.0)
        else:
            raise last_exc

        data = json.loads(content)
        raw_scenes = [s for s in data.get("scenes", []) if s.get("narration", "").strip()]
        if not raw_scenes:
            raise ValueError("LLM returned no usable scenes")

        scenes = [
            Scene(
                narration=s["narration"].strip(),
                visual_query=_keywords_from_text(s["narration"]),
                on_screen_text=s.get("on_screen_text", "").strip(),
            )
            for s in raw_scenes
        ]
        image_numbers = [s.get("image_number") for s in raw_scenes]
        _assign_images_by_number(scenes, image_numbers, reference_images)
        title = (data.get("title") or prompt or "My Photos").strip()
        return Script(title=title, scenes=scenes)

    async def _post_chat_completion(self, payload: dict) -> str:
        """One chat-completions call, retrying on 429 for as long as the provider's own
        Retry-After keeps saying to. A single retry (the original design here) turned out to
        be not enough once chunked long-video generation started chaining several calls back
        to back -- confirmed live: a 240s-video call followed immediately by a 600s chunked
        call hit 429 on the SECOND chunk, and the one-shot retry wasn't enough to clear
        Groq's rolling per-minute token window, so the whole chunk (and by extension the
        whole long-video generation) failed outright instead of just waiting the extra few
        seconds it needed. Retry-After tells us exactly how long the window needs, so this
        honors it directly rather than guessing -- capped at 4 attempts total so a genuinely
        broken key/endpoint still fails instead of retrying forever."""
        # Transport errors (timeouts, dropped connections) are retried too: a single network
        # blip during visual-query generation used to silently degrade a whole video -- hit
        # live on an Urdu script, where the keyword fallback can't extract anything and every
        # scene became "abstract background".
        async with httpx.AsyncClient(timeout=60) as client:
            for attempt in range(4):
                try:
                    resp = await client.post(
                        f"{self.settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {self.settings.LLM_API_KEY}"},
                        json=payload,
                    )
                except httpx.TransportError as exc:
                    if attempt >= 3:
                        raise
                    logger.info("LLM request failed (attempt %d/4: %s), retrying", attempt + 1, exc)
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                if resp.status_code == 429 and attempt < 3:
                    wait_s = _parse_retry_after(resp) or 5.0
                    logger.info("LLM rate-limited (attempt %d/4), retrying after %.1fs", attempt + 1, wait_s)
                    await asyncio.sleep(wait_s)
                    continue
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]

    def _write_images_only_with_template(
        self, prompt: str, video_type: str, reference_images: list[dict],
    ) -> Script:
        """No-LLM-key (or LLM-failed) fallback for images-only mode: one scene per image,
        deterministically, narration built directly from each image's own description where
        one was given. Real bug found here: when descriptions are missing, every scene used
        to get the exact same generic sentence ("Here's a look at {topic}." x N) -- an
        actual user hit this with 9 undescribed images and got 9 identical sentences back.
        Rotates through several differently-worded fallback phrasings (à la _ANGLES_BY_TYPE's
        visual-query rotation below) so an undescribed scene still reads as a distinct beat,
        not a stutter."""
        topic = (prompt or "").strip().rstrip(".")
        scenes = []
        for i, img in enumerate(reference_images):
            desc = img.get("description", "").strip()
            if desc:
                narration = desc if desc.endswith((".", "!", "?")) else f"{desc}."
            elif topic:
                narration = _IMAGES_ONLY_FALLBACK_PHRASES[i % len(_IMAGES_ONLY_FALLBACK_PHRASES)].format(topic=topic)
            else:
                narration = _IMAGES_ONLY_FALLBACK_NO_TOPIC[i % len(_IMAGES_ONLY_FALLBACK_NO_TOPIC)]
            scene = Scene(narration=narration, visual_query=_keywords_from_text(narration))
            scene.reference_image_id = img.get("asset_id", "")
            scenes.append(scene)
        fallback_title = topic or (reference_images[0].get("description", "") if reference_images else "")
        title = (fallback_title.title()[:80] if fallback_title else "My Photos") or "My Photos"
        return Script(title=title, scenes=scenes)


_GENERIC_ANGLES = [
    "closeup detail", "wide establishing shot", "people talking", "abstract texture",
    "timelapse motion", "hands working", "outdoor landscape", "city street",
]
_ANGLES_BY_TYPE = {
    "history": ["ancient ruins", "old map", "historical artifact", "battle scene",
                "stone architecture", "archive photograph", "statue monument", "candlelit room"],
    "story": ["character silhouette", "misty forest path", "old letter", "night sky stars",
              "quiet village", "footsteps on road", "window rain", "campfire glow"],
    "explainer": ["diagram closeup", "person thinking", "notebook writing", "laptop screen",
                  "classroom whiteboard", "hands pointing chart", "lightbulb concept", "office desk"],
    "motivational": ["sunrise mountain", "runner training", "open road", "climbing summit",
                     "gym workout", "ocean waves", "city skyline dawn", "person journaling"],
    "listicle": ["numbered checklist", "bold text graphic", "everyday objects", "top view desk",
                 "colorful icons", "hands using phone", "shopping items", "calendar planning"],
    "news": ["newsroom desk", "city skyline", "press conference", "breaking headline graphic",
             "crowd of people", "government building", "microphone closeup", "map graphic"],
    "cartoon": ["bright playground", "cartoon forest", "colorful balloons", "toy characters",
                "rainbow sky", "candy colors", "friendly animals", "magic sparkles"],
    # Deliberately genre/mood words only, never a title or character name -- these back
    # generic stock-footage search queries, not depictions of any specific copyrighted work.
    "movie_explainer": ["dramatic film lighting", "tense interrogation room", "car chase night city",
                        "detective noir office", "cinema screen glow", "plot twist silhouette",
                        "movie theater seats", "director clapperboard"],
    "game_lore": ["ruined fantasy castle", "cyberpunk city rain", "ancient game ruins",
                  "epic battle landscape", "mysterious dungeon", "glowing magic portal",
                  "post-apocalyptic wasteland", "starship interior"],
    "custom": _GENERIC_ANGLES,
}


def _visual_angles(video_type: str) -> list[str]:
    return _ANGLES_BY_TYPE.get(video_type, _GENERIC_ANGLES)


_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "to", "in", "on", "for", "is", "are", "was",
    "were", "it", "its", "this", "that", "with", "as", "by", "at", "be", "how", "what",
}


def _parse_retry_after(resp: httpx.Response) -> float | None:
    """Best-effort extraction of how long to wait before retrying a 429 --
    checks the standard Retry-After header first, then falls back to
    parsing it out of Groq-style error messages ('...try again in 3.1s')."""
    header = resp.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    try:
        message = resp.json().get("error", {}).get("message", "")
    except Exception:  # noqa: BLE001
        return None
    match = re.search(r"try again in ([\d.]+)s", message)
    return float(match.group(1)) + 0.5 if match else None


def _keywords_from_text(text: str, max_words: int = 4) -> str:
    words = re.findall(r"[A-Za-z]+", text.lower())
    keywords = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    return " ".join(keywords[:max_words]) if keywords else "abstract background"


# Calm, broadly-appropriate footage to rotate through when a scene's narration yields no
# usable keywords -- _keywords_from_text only reads Latin letters, so a non-English script
# (Urdu, Arabic, Hindi...) with no LLM query would otherwise give EVERY scene the same
# "abstract background" search (a neon swirl clip, repeated for the whole video).
_NEUTRAL_VISUAL_QUERIES = [
    "sunrise over mountains", "calm ocean waves", "sunlight through forest trees",
    "starry night sky", "river flowing over stones", "clouds moving across sky",
    "desert dunes at sunset", "rain drops on green leaf",
]


def _fallback_visual_query(text: str, index: int) -> str:
    query = _keywords_from_text(text)
    if query == "abstract background":
        return _NEUTRAL_VISUAL_QUERIES[index % len(_NEUTRAL_VISUAL_QUERIES)]
    return query


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOPWORDS and len(w) > 2}


REFERENCE_IMAGE_MATCH_THRESHOLD = 0.34  # at least ~a third of the image description's words echoed in the scene


def _match_reference_images(script: Script, reference_images: list[dict]) -> None:
    """Greedily assigns user-uploaded reference images to whichever scenes actually match
    their description (simple keyword overlap -- no ML needed, and this runs identically
    regardless of which script-writing path produced the scenes: LLM, template, or a
    user-pasted script). Scenes with no good match are left alone and source visuals
    normally. Ties/reuse are broken toward spreading images across different scenes
    rather than piling every scene onto one popular image."""
    candidates = [
        (img.get("asset_id", ""), _content_words(img.get("description", "")))
        for img in reference_images
    ]
    candidates = [(aid, words) for aid, words in candidates if aid and words]
    if not candidates:
        return

    used_counts = {aid: 0 for aid, _ in candidates}
    for scene in script.scenes:
        scene_words = _content_words(f"{scene.narration} {scene.visual_query}")
        if not scene_words:
            continue
        scored = sorted(
            ((aid, len(scene_words & iwords) / len(iwords)) for aid, iwords in candidates),
            key=lambda t: (-t[1], used_counts[t[0]]),
        )
        best_aid, best_score = scored[0]
        if best_score >= REFERENCE_IMAGE_MATCH_THRESHOLD:
            scene.reference_image_id = best_aid
            used_counts[best_aid] += 1


def _assign_images_by_number(scenes: list[Scene], image_numbers: list, reference_images: list[dict]) -> None:
    """Applies the LLM's per-scene image_number for images-only mode, repairing to a strict
    bijection (every image used exactly once, none skipped, none duplicated) if the response
    didn't already form one cleanly. Repair is fully deterministic: scenes are first trimmed/
    padded to exactly match the image count (images-only mode's hard guarantee), then any
    scene left without a valid, not-yet-used image_number is paired in order with whichever
    images are still unused -- so no uploaded image is ever silently dropped."""
    n_images = len(reference_images)
    asset_ids = [img.get("asset_id", "") for img in reference_images]
    descriptions = [img.get("description", "").strip() for img in reference_images]

    if len(scenes) > n_images:
        del scenes[n_images:]
        image_numbers = image_numbers[:n_images]
    while len(scenes) < n_images:
        idx = len(scenes)
        desc = descriptions[idx] if idx < len(descriptions) else ""
        narration = (desc if desc.endswith((".", "!", "?")) else f"{desc}.") if desc else "Here's another look."
        scenes.append(Scene(narration=narration, visual_query=_keywords_from_text(narration)))
        image_numbers.append(None)

    used = set()
    unassigned_scene_idxs = []
    for i, scene in enumerate(scenes):
        num = image_numbers[i] if i < len(image_numbers) else None
        if isinstance(num, int) and 1 <= num <= n_images and num not in used:
            scene.reference_image_id = asset_ids[num - 1]
            used.add(num)
        else:
            unassigned_scene_idxs.append(i)

    leftover_numbers = [n for n in range(1, n_images + 1) if n not in used]
    for scene_idx, img_num in zip(unassigned_scene_idxs, leftover_numbers):
        scenes[scene_idx].reference_image_id = asset_ids[img_num - 1]


def _fill_unmatched_with_round_robin(script: Script, reference_images: list[dict]) -> None:
    """Images-only guarantee for user-pasted scripts: any scene that didn't get a confident
    semantic match from _assign_reference_images falls back to cycling through the provided
    images in order, rather than sourcing a stock/AI visual -- "images only" must mean no
    outside visuals ever, even when the script's own wording doesn't clearly point to any
    particular photo."""
    asset_ids = [img.get("asset_id", "") for img in reference_images if img.get("asset_id")]
    if not asset_ids:
        return
    unmatched = [s for s in script.scenes if not s.reference_image_id]
    for i, scene in enumerate(unmatched):
        scene.reference_image_id = asset_ids[i % len(asset_ids)]
