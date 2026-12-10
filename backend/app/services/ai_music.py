"""
AI-composed background music via the ElevenLabs Music API: a custom instrumental track per
video, shaped by the video type, instead of the built-in generated ambient bed.

Opt-in (music_style="ai") and ElevenLabs-only. Any failure returns None so the pipeline falls
back to the built-in bed -- a music hiccup must never fail a video. Tracks are cached by
prompt+length so a retried job does not pay for the same music twice.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Optional

import httpx

from ..config import STORAGE_DIR, Settings

logger = logging.getLogger("app.ai_music")

AI_MUSIC_STYLE = "ai"
_CACHE_DIR = STORAGE_DIR / "cache" / "ai_music"
_MIN_MS, _MAX_MS = 10_000, 300_000  # the track loops under longer videos (see assemble_final)

_PROMPTS = {
    "history": "slow cinematic orchestral underscore, low strings and soft timpani, solemn and curious",
    "story": "warm emotive instrumental underscore, gentle piano and strings, storytelling mood",
    "explainer": "light modern corporate-documentary underscore, soft pulse and airy synth pads, clear and unobtrusive",
    "motivational": "uplifting cinematic build, driving drums and bright strings, inspiring and energetic",
    "listicle": "upbeat modern pop-electronic instrumental, punchy light beat, fun and fast-moving",
    "news": "clean modern news-style underscore, steady pulse, neutral and professional",
    "cartoon": "playful quirky instrumental, pizzicato strings and xylophone, bouncy and cheerful",
    "movie_explainer": "dark tense cinematic underscore, deep drones and low percussion, suspenseful",
    "game_lore": "epic fantasy underscore, choir pads and low brass, mysterious and grand",
    "custom": "calm curious ambient underscore, soft pads and a light pulse",
}


def _prompt_for(video_type: str) -> str:
    base = _PROMPTS.get(video_type, _PROMPTS["custom"])
    # Background music must sit under narration: instrumental, no vocals, no sudden loud hits.
    return f"{base}, instrumental only, no vocals, consistent low dynamics so narration stays clear"


async def compose_music(settings: Settings, video_type: str, duration_seconds: float, out_path: Path) -> Optional[Path]:
    if not settings.elevenlabs_configured:
        return None
    length_ms = int(min(max(duration_seconds, _MIN_MS / 1000) , _MAX_MS / 1000) * 1000)
    prompt = _prompt_for(video_type)
    key = hashlib.sha256(f"{prompt}:{length_ms}".encode()).hexdigest()[:24]
    cached = _CACHE_DIR / f"{key}.mp3"
    if cached.exists():
        return cached
    try:
        async with httpx.AsyncClient(timeout=300) as client:
            resp = await client.post(
                "https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128",
                headers={"xi-api-key": settings.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
                json={"prompt": prompt, "music_length_ms": length_ms},
            )
            resp.raise_for_status()
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(resp.content)
        return cached
    except Exception:
        logger.exception("ElevenLabs music generation failed, falling back to the built-in bed")
        return None
