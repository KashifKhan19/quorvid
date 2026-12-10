from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..config import get_settings
from ..db import cloned_voice_store, credit_store
from ..deps import current_user, ensure_feature
from ..models import VoiceInfo
from ..services.auth import check_and_deduct_credits
from ..services.captions import CAPTION_STYLES
from ..services.renderer import EDIT_TEMPLATES
from ..services.tts import CURATED_VOICES
from ..services.voice_cloning import (
    VoiceCloningError,
    clone_voice,
    delete_cloned_voice,
    get_cloning_eligibility,
    list_cloned_voices,
    list_library_voices,
)

router = APIRouter(prefix="/api", tags=["config"])

MAX_TOTAL_SAMPLE_BYTES = 50 * 1024 * 1024  # 50 MB total across all sample files


_ALL_VOICES: dict = {"at": 0.0, "voices": []}


async def _all_edge_voices() -> list[dict]:
    """Every standard voice (cached for an hour -- the list rarely changes and the lookup is a network call)."""
    if _ALL_VOICES["voices"] and time.time() - _ALL_VOICES["at"] < 3600:
        return _ALL_VOICES["voices"]
    import edge_tts

    voices = await edge_tts.list_voices()
    _ALL_VOICES.update(at=time.time(), voices=voices)
    return voices


@router.get("/voices", response_model=list[VoiceInfo])
async def list_voices(language: Optional[str] = None):
    """The curated English voices by default. With ?language=ur (or ur-PK, hi, ar, ...) every standard voice for
    that language, so Urdu, Hindi, Arabic and the rest can be chosen explicitly too."""
    wanted = (language or "").strip().lower()
    if not wanted:
        return [VoiceInfo(**v) for v in CURATED_VOICES]
    try:
        voices = [
            VoiceInfo(short_name=v["ShortName"], display_name=v["ShortName"].split("-", 2)[-1].replace("Neural", ""),
                      gender=v["Gender"].lower(), locale=v["Locale"], style_tags=[])
            for v in await _all_edge_voices() if v["Locale"].lower().startswith(wanted)
        ]
    except Exception:  # noqa: BLE001 -- offline / lookup blocked: fall back to what we ship
        voices = [VoiceInfo(**v) for v in CURATED_VOICES if v["locale"].lower().startswith(wanted)]
    return voices


_CAPTION_STYLE_LABELS = {
    "bold": ("Bold", "Big karaoke-highlight captions -- the punchy, high-energy Shorts/TikTok look."),
    "minimal": ("Minimal", "Smaller, thin outline, a subtle highlight -- clean and unobtrusive."),
    "classic": ("Classic", "Plain white subtitle bar, no per-word highlight -- traditional broadcast style."),
}


@router.get("/caption-styles")
async def list_caption_styles():
    return [
        {"key": key, "label": _CAPTION_STYLE_LABELS.get(key, (key.title(), ""))[0],
         "description": _CAPTION_STYLE_LABELS.get(key, (key.title(), ""))[1]}
        for key in CAPTION_STYLES
    ]


@router.get("/templates")
async def list_templates():
    """The CapCut-style editing templates -- scene-transition + Ken Burns intensity."""
    return [{"key": key, "label": cfg["label"], "description": cfg["description"]} for key, cfg in EDIT_TEMPLATES.items()]


@router.get("/voices/clone/eligibility")
async def voice_cloning_eligibility(user: dict = Depends(current_user)):
    """Lets the UI explain clearly WHY cloning is unavailable (no key vs. a plan that
    doesn't include it) instead of only finding out when someone actually tries it."""
    return await get_cloning_eligibility(get_settings())


@router.get("/voices/cloned")
async def list_cloned_voices_endpoint(user: dict = Depends(current_user)):
    settings = get_settings()
    if not settings.elevenlabs_configured:
        return []
    try:
        all_voices = await list_cloned_voices(settings)
    except VoiceCloningError as exc:
        raise HTTPException(502, str(exc))
    if user.get("is_admin"):
        return all_voices  # admins (incl. LOCAL_USER) see every clone on the shared ElevenLabs account
    owned = set(cloned_voice_store.list_for_user(user["id"]))
    return [v for v in all_voices if v.get("voice_id") in owned]


@router.get("/voices/library")
async def list_library_voices_endpoint(user: dict = Depends(current_user)):
    """The studio voice library -- ready-made high-quality voices, no cloning needed."""
    settings = get_settings()
    if not settings.elevenlabs_configured:
        return []
    try:
        return await list_library_voices(settings)
    except VoiceCloningError as exc:
        raise HTTPException(502, str(exc))


@router.post("/voices/clone")
async def clone_voice_endpoint(
    name: str = Form(...), files: list[UploadFile] = File(...), user: dict = Depends(current_user),
):
    ensure_feature("voice_clone")
    settings = get_settings()
    if not settings.elevenlabs_configured:
        raise HTTPException(400, "Voice cloning isn't available right now. Please try again later.")
    if not (1 <= len(files) <= 25):
        raise HTTPException(400, "Provide 1-25 audio sample files.")

    samples = []
    total = 0
    for f in files:
        content = await f.read()
        total += len(content)
        if total > MAX_TOTAL_SAMPLE_BYTES:
            raise HTTPException(413, "Voice samples too large (max 50 MB total).")
        samples.append((f.filename or "sample.mp3", content, f.content_type or "audio/mpeg"))

    charged = check_and_deduct_credits(settings, user, "voice_clone")
    try:
        voice_id = await clone_voice(settings, name, samples)
    except VoiceCloningError as exc:
        if charged:
            credit_store.grant(user["id"], charged, reason="refund", reference="voice_clone")
        # Most common real cause: the account's plan doesn't include Instant Voice Cloning,
        # or the account is already at its voice_limit -- ElevenLabs' own message says
        # exactly which, so it's surfaced verbatim rather than a generic failure.
        raise HTTPException(400, str(exc))
    cloned_voice_store.record(voice_id, user["id"], name)
    return {"voice_id": voice_id, "name": name}


@router.delete("/voices/cloned/{voice_id}")
async def delete_cloned_voice_endpoint(voice_id: str, user: dict = Depends(current_user)):
    settings = get_settings()
    if not settings.elevenlabs_configured:
        raise HTTPException(400, "Voice cloning isn't configured.")
    owner = cloned_voice_store.owner(voice_id)
    # owner is None for a clone that predates this ownership table -- treated as
    # accessible-to-admins-only rather than a free-for-all, same "unowned = don't widen
    # access" instinct as everywhere else in this app.
    if not user.get("is_admin") and owner != user["id"]:
        raise HTTPException(404, "voice not found")
    try:
        await delete_cloned_voice(settings, voice_id)
    except VoiceCloningError as exc:
        raise HTTPException(502, str(exc))
    cloned_voice_store.delete(voice_id)
    return {"deleted": voice_id}


@router.get("/capabilities")
async def capabilities():
    """Tells the frontend which premium integrations are active, so it can
    show honest 'upgrade for better quality' hints instead of silently
    degrading."""
    s = get_settings()
    return {
        "llm_configured": s.llm_configured,
        "elevenlabs_configured": s.elevenlabs_configured,
        "pexels_configured": s.pexels_configured,
        "pixabay_configured": s.pixabay_configured,
        "ai_images_configured": bool(s.STABILITY_API_KEY),
        "ai_video_configured": s.ai_video_provider_configured,
        "gpu_encoding": s.USE_GPU_ENCODING,
        "disabled_features": sorted(s.disabled_features),
    }
