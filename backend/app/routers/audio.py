"""
Script -> narration audio, no video. Runs as a background job like
everything else in this app rather than a synchronous request/response:
measured synthesis time for a long script (~8,000 characters) was 3m44s --
fine as a background job with progress, not something an HTTP request
should sit and wait on (risks timeouts, and gives zero feedback either way).
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from ..config import AUDIO_DIR, get_settings
from ..db import credit_store, job_store
from ..deps import current_user, current_user_with_quota, ensure_owns
from ..models import AudioRequest, JobResponse
from ..services.pricing import audio_quote, charge
from ..services.tts import STANDARD_VOICE, TTSEngine, resolve_voice

router = APIRouter(prefix="/api/audio", tags=["audio"])


def _preview(text: str, max_len: int = 120) -> str:
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


async def _run_audio_job(audio_id: str, script: str, voice: str, settings, explicit_voice: bool = False, force_free: bool = False) -> None:
    out_path = AUDIO_DIR / audio_id / "output.mp3"
    tts = TTSEngine(settings)
    try:
        job_store.update(audio_id, status="rendering", progress=30, message="Synthesizing narration...")
        result = await tts.synthesize(script, voice, out_path, explicit_voice=explicit_voice, force_free=force_free)
        job_store.update(
            audio_id, status="completed", progress=100, message="Done",
            output_url=f"/media-audio/{audio_id}/output.mp3",
            duration_seconds=round(result.duration, 2),
        )
    except Exception as exc:  # noqa: BLE001
        job_store.update(audio_id, status="failed", message="Failed", error=str(exc))


@router.post("", response_model=JobResponse)
async def script_to_audio(req: AudioRequest, user: dict = Depends(current_user_with_quota)):
    settings = get_settings()
    voice = resolve_voice(req.voice, "custom")  # "custom" -> a solid general-purpose default when voice="auto"

    explicit_voice = req.voice not in ("", "auto", STANDARD_VOICE)
    quote = audio_quote(settings, req.script, req.voice)
    charged, free_slot = charge(settings, user, "audio", quote.credits, quote.free_eligible)
    record = job_store.create(
        {"script": _preview(req.script), "voice": voice, "kind": "audio"}, category="audio", user_id=user["id"],
        credits_charged=charged,
    )
    audio_id = record["id"]
    if free_slot is not None:
        credit_store.attach_free_pool(free_slot, audio_id)
    (AUDIO_DIR / audio_id).mkdir(parents=True, exist_ok=True)

    asyncio.create_task(_run_audio_job(audio_id, req.script, voice, settings, explicit_voice, req.voice == STANDARD_VOICE))
    return record


@router.get("/{audio_id}", response_model=JobResponse)
async def get_audio_job(audio_id: str, user: dict = Depends(current_user)):
    record = job_store.get(audio_id)
    if record is None:
        raise HTTPException(404, "audio job not found")
    ensure_owns(record, user)
    return record
