"""
Thumbnail maker. Produces a YouTube-style thumbnail for a finished video: a high-contrast
background (AI-generated via Stability when configured, otherwise the video's own best frame)
with a short, big hook line burned in -- the two things that most affect click-through.

The hook text and the AI image prompt come from the LLM when configured (it sees the title
and script), with plain fallbacks otherwise, so this works with zero keys: frame + text.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

from ..config import Settings

logger = logging.getLogger("app.thumbnail")

# Output sizes: YouTube's recommended 1280x720 for widescreen; 9:16 and 1:1 for Shorts/Reels covers.
_SIZES = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1080, 1080)}

_FONT_CANDIDATES = [
    "C:/Windows/Fonts/ariblk.ttf",                      # Arial Black (Windows)
    "C:/Windows/Fonts/impact.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/Arial_Black.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",  # Debian/Ubuntu (fonts-dejavu-core)
    "/Library/Fonts/Arial Black.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
]

HIGHLIGHT = (255, 212, 0)


class ThumbnailError(Exception):
    pass


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def fallback_hook(title: str) -> str:
    """Up to 4 punchy uppercase words from the title when no LLM is available."""
    words = re.findall(r"[A-Za-z0-9'’%$]+", title or "")
    stop = {"the", "a", "an", "of", "to", "and", "in", "on", "for", "about", "that", "this", "is"}
    keep = [w for w in words if w.lower() not in stop] or words
    return " ".join(keep[:4]).upper() or "WATCH THIS"


async def plan_thumbnail(settings: Settings, title: str, script: str) -> tuple[str, str]:
    """(hook_text, image_prompt). LLM-written when configured, else simple fallbacks."""
    hook = fallback_hook(title)
    prompt = f"{title}, dramatic cinematic lighting, high contrast, vibrant colors, single clear subject"
    if not settings.llm_configured:
        return hook, prompt
    try:
        from .script_writer import ScriptWriter

        payload = {
            "model": settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": (
                    "You design YouTube thumbnails for a facts channel. Given a video title and script, reply "
                    "ONLY with JSON: {\"hook_text\": \"...\", \"image_prompt\": \"...\"}. hook_text: 2-4 words, "
                    "ALL CAPS, the single most curiosity-provoking idea (e.g. 'DEEPER THAN EVEREST'), no "
                    "punctuation except ! or ?. image_prompt: one vivid sentence that VISUALLY DEPICTS the same idea as hook_text "
                    "(a viewer should understand the hook just from the picture): ONE striking photorealistic scene "
                    "with the video's main subject clearly recognisable (e.g. hook 'DEEPER THAN EVEREST' -> a vast dark "
                    "ocean trench with the snowy tip of a mountain far above it), dramatic lighting, high contrast, "
                    "empty space in the lower third for text. No text, letters, logos or real people's names."
                )},
                {"role": "user", "content": f"Title: {title}\n\nScript:\n{script[:1800]}"},
            ],
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
            "max_tokens": 600,
        }
        data = json.loads(await ScriptWriter(settings)._post_chat_completion(payload))
        h = re.sub(r"\s+", " ", str(data.get("hook_text", "")).strip()).upper()
        p = str(data.get("image_prompt", "")).strip()
        if 1 <= len(h.split()) <= 6:
            hook = h
        if p:
            prompt = p
    except Exception:
        logger.exception("LLM thumbnail planning failed, using fallback hook/prompt")
    return hook, prompt


async def stability_background(settings: Settings, prompt: str, aspect_ratio: str) -> bytes:
    if not settings.STABILITY_API_KEY:
        raise ThumbnailError("AI images aren't available right now.")
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(
            "https://api.stability.ai/v2beta/stable-image/generate/core",
            headers={"Authorization": f"Bearer {settings.STABILITY_API_KEY}", "Accept": "image/*"},
            files={"none": ""},
            data={
                "prompt": f"{prompt}, ultra detailed, sharp focus, professional photography, 8k",
                "negative_prompt": "text, letters, words, watermark, logo, signature, blurry, low quality, deformed",
                "aspect_ratio": aspect_ratio if aspect_ratio in _SIZES else "16:9",
                "output_format": "png",
            },
        )
        if resp.status_code != 200:
            raise ThumbnailError(f"Image generation failed ({resp.status_code}).")
        return resp.content


def best_frame(job_dir: Path) -> Image.Image:
    """The video's best frame WITHOUT burned-in captions. The pipeline keeps the pre-caption
    visual track (`visual_concat.mp4`); sample it and keep the sharpest, most colourful frame.
    Falls back to the saved candidate/thumbnail frames, or one grabbed from the final video."""
    import cv2
    import numpy as np

    source = job_dir / "visual_concat.mp4"
    if not source.exists():
        source = job_dir / "output.mp4"
    if source.exists():
        cap = cv2.VideoCapture(str(source))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        best, best_score = None, -1.0
        if total > 0:
            for k in range(1, 13):
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * k / 14))
                ok, frame = cap.read()
                if not ok:
                    continue
                small = cv2.resize(frame, (480, int(480 * frame.shape[0] / frame.shape[1])))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                sharp = cv2.Laplacian(gray, cv2.CV_64F).var()
                hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                colour = float(np.mean(hsv[:, :, 1])) * float(np.std(gray)) ** 0.5
                brightness = float(np.mean(gray))
                if brightness < 25:  # skip near-black frames (fades)
                    continue
                score = sharp ** 0.5 + colour
                if score > best_score:
                    best, best_score = frame, score
        cap.release()
        if best is not None:
            return Image.fromarray(cv2.cvtColor(best, cv2.COLOR_BGR2RGB))

    candidates = sorted(job_dir.glob("_thumb_candidate_*.jpg"))
    if candidates:
        return Image.open(max(candidates, key=lambda p: p.stat().st_size))
    thumb = job_dir / "thumbnail.jpg"
    if thumb.exists():
        return Image.open(thumb)
    raise ThumbnailError("This video's file is missing.")


def _cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Resize + center-crop to exactly `size` (like CSS object-fit: cover)."""
    w, h = size
    scale = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1), Image.LANCZOS)
    left, top = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((left, top, left + w, top + h))


def compose(background: Image.Image, text: str, aspect_ratio: str, out_path: Path) -> Path:
    size = _SIZES.get(aspect_ratio, _SIZES["16:9"])
    img = _cover(background.convert("RGB"), size)
    w, h = size

    # Slight punch: a darkening gradient on the lower part so the text always reads, whatever the image.
    gradient = Image.new("L", (1, h))
    for y in range(h):
        t = max(0.0, (y - h * 0.35) / (h * 0.65))
        gradient.putpixel((0, y), int(185 * min(1.0, t) ** 1.2))
    shade = Image.new("RGB", size, (0, 0, 0))
    img = Image.composite(shade, img, gradient.resize(size))

    draw = ImageDraw.Draw(img)
    font_size = int(h * (0.14 if aspect_ratio == "16:9" else 0.085 if aspect_ratio == "9:16" else 0.11))
    max_width = int(w * 0.9)
    words = text.split()
    while True:
        font = _load_font(font_size)
        lines, line = [], ""
        for word in words:
            trial = f"{line} {word}".strip()
            if draw.textlength(trial, font=font) <= max_width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
        widest = max(draw.textlength(ln, font=font) for ln in lines)
        if (widest <= max_width and len(lines) <= 3) or font_size <= 30:
            break
        font_size -= 4

    stroke = max(4, font_size // 9)
    line_h = int(font_size * 1.08)
    total_h = line_h * len(lines)
    y = h - total_h - int(h * 0.07)
    space_w = draw.textlength(" ", font=font)
    n_words = len(words)
    word_i = 0
    for ln in lines:
        parts = ln.split()
        line_w = sum(draw.textlength(p, font=font) for p in parts) + space_w * (len(parts) - 1)
        x = (w - line_w) / 2
        for p in parts:
            word_i += 1
            fill = HIGHLIGHT if word_i == n_words else (255, 255, 255)  # last word of the hook in yellow
            draw.text((x, y), p, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))
            x += draw.textlength(p, font=font) + space_w
        y += line_h

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=92, optimize=True)
    return out_path
