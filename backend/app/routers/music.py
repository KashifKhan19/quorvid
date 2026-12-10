from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from ..config import MUSIC_PREVIEW_DIR, get_settings
from ..services.renderer import MUSIC_STYLES, generate_ambient_bed

router = APIRouter(prefix="/api/music", tags=["music"])

PREVIEW_SECONDS = 12.0


@router.get("/styles")
async def list_music_styles(include_ai: bool = False):
    """The selectable no-copyright background-music library -- every style is 100%
    algorithmically generated (chord progression + rhythmic pulse), so there's no
    downloaded/licensed audio and nothing to attribute."""
    styles = [
        {"key": key, "label": cfg["label"], "mood": cfg["mood"], "preview_url": f"/api/music/preview/{key}"}
        for key, cfg in MUSIC_STYLES.items()
    ]
    # AI-composed music is only offered where the pipeline supports it (Create / Mass Produce,
    # which pass include_ai) and only when the voice provider key it needs is configured.
    if include_ai and get_settings().elevenlabs_configured:
        styles.append({
            "key": "ai", "label": "AI-composed (custom track)",
            "mood": "A unique track written for your video type — richer than the built-in styles",
            "preview_url": None,
        })
    return styles


@router.get("/preview/{style}")
async def preview_music_style(style: str):
    """Generates (once, then caches on disk) a short clip of a style so the picker
    can let the user actually listen before choosing."""
    if style not in MUSIC_STYLES:
        raise HTTPException(404, f"Unknown music style '{style}'")

    from fastapi.responses import FileResponse

    out_path = MUSIC_PREVIEW_DIR / f"{style}.wav"
    if not out_path.exists():
        await asyncio.to_thread(generate_ambient_bed, PREVIEW_SECONDS, out_path, style)
    return FileResponse(out_path, media_type="audio/wav", filename=f"{style}-preview.wav")
