"""
Standalone audio utility tools -- sound effects, background-noise removal,
voice conversion. Each runs as a background job like everything else in
this app (generation/processing can take several seconds to a minute).
"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..config import AUDIO_TOOLS_DIR, get_settings
from ..db import job_store
from ..deps import current_user, current_user_with_quota, ensure_feature, ensure_owns
from ..models import SoundEffectRequest
from ..services.auth import check_and_deduct_credits
from ..services.pricing import audio_tool_quote
from ..services.renderer import probe_duration
from ..services.audio_tools import (
    AudioToolError,
    convert_speech,
    generate_sound_effect,
    isolate_audio,
)

router = APIRouter(prefix="/api/audio-tools", tags=["audio-tools"])

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_AUDIO_SECONDS = 60 * 60  # ElevenLabs' own limit for the isolator is one hour


NOISE_REMOVAL_MIN_SECONDS = 5.0


def _require_configured():
    settings = get_settings()
    if not settings.elevenlabs_configured:
        raise HTTPException(400, "This tool isn't available right now. Please try again later.")
    return settings


async def _read_capped(file: UploadFile) -> tuple[bytes, str, str]:
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 50 MB).")
    return content, file.filename or "audio.mp3", file.content_type or "audio/mpeg"


async def _measure_seconds(content: bytes, filename: str) -> float:
    """Length of an uploaded recording -- these tools are billed per minute, so it must be known before charging."""
    suffix = Path(filename).suffix or ".mp3"

    def _probe() -> float:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
            handle.write(content)
            path = Path(handle.name)
        try:
            return probe_duration(path)
        finally:
            path.unlink(missing_ok=True)

    try:
        seconds = await asyncio.to_thread(_probe)
    except Exception:  # noqa: BLE001 -- anything ffprobe can't read
        seconds = 0
    if not seconds or seconds <= 0:
        raise HTTPException(400, "Couldn't read that file. Please upload an MP3, WAV, M4A or video file.")
    if seconds > MAX_AUDIO_SECONDS:
        raise HTTPException(400, "That recording is longer than 60 minutes. Please upload a shorter one.")
    return seconds


# ---- Sound effects ---------------------------------------------------------------

async def _run_sound_effect_job(job_id: str, text: str, duration_seconds: float | None, settings) -> None:
    out_path = AUDIO_TOOLS_DIR / job_id / "output.mp3"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        job_store.update(job_id, status="rendering", progress=40, message="Generating sound effect...")
        audio = await generate_sound_effect(settings, text, duration_seconds)
        out_path.write_bytes(audio)
        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media-audio-tools/{job_id}/output.mp3",
        )
    except AudioToolError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
    except Exception as exc:  # noqa: BLE001
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))


@router.post("/sound-effect")
async def create_sound_effect(req: SoundEffectRequest, user: dict = Depends(current_user_with_quota)):
    settings = _require_configured()
    charged = check_and_deduct_credits(settings, user, "sound_effect")
    record = job_store.create(
        {"text": req.text, "duration_seconds": req.duration_seconds, "kind": "sound_effect"},
        category="sound_effect", user_id=user["id"], credits_charged=charged,
    )
    job_id = record["id"]
    asyncio.create_task(_run_sound_effect_job(job_id, req.text, req.duration_seconds, settings))
    return record


@router.get("/sound-effect/{job_id}")
async def get_sound_effect_job(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    return record


# ---- Noise removal (audio isolation) ---------------------------------------------

async def _run_isolate_job(job_id: str, filename: str, content: bytes, content_type: str, settings) -> None:
    out_path = AUDIO_TOOLS_DIR / job_id / "output.mp3"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        job_store.update(job_id, status="rendering", progress=40, message="Removing background noise...")
        audio = await isolate_audio(settings, filename, content, content_type)
        out_path.write_bytes(audio)
        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media-audio-tools/{job_id}/output.mp3",
        )
    except AudioToolError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
    except Exception as exc:  # noqa: BLE001
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))


@router.post("/isolate")
async def create_isolate_job(file: UploadFile = File(...), user: dict = Depends(current_user_with_quota)):
    settings = _require_configured()
    content, filename, content_type = await _read_capped(file)
    seconds = await _measure_seconds(content, filename)
    if seconds < NOISE_REMOVAL_MIN_SECONDS:
        # The provider refuses very short clips -- say so before anything is charged.
        raise HTTPException(400, f"Noise removal needs a recording of at least {NOISE_REMOVAL_MIN_SECONDS:g} seconds.")
    quote = audio_tool_quote("noise_removal", seconds)
    charged = check_and_deduct_credits(settings, user, "noise_removal", amount=quote.credits)
    record = job_store.create(
        {"filename": filename, "kind": "noise_removal"}, category="noise_removal", user_id=user["id"],
        credits_charged=charged,
    )
    job_id = record["id"]
    asyncio.create_task(_run_isolate_job(job_id, filename, content, content_type, settings))
    return record


@router.get("/isolate/{job_id}")
async def get_isolate_job(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    return record


# ---- Voice changer (speech-to-speech) ---------------------------------------------

async def _run_voice_changer_job(job_id: str, voice_id: str, filename: str, content: bytes, content_type: str, settings) -> None:
    out_path = AUDIO_TOOLS_DIR / job_id / "output.mp3"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        job_store.update(job_id, status="rendering", progress=40, message="Converting voice...")
        audio = await convert_speech(settings, voice_id, filename, content, content_type)
        out_path.write_bytes(audio)
        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media-audio-tools/{job_id}/output.mp3",
        )
    except AudioToolError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
    except Exception as exc:  # noqa: BLE001
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))


@router.post("/voice-changer")
async def create_voice_changer_job(
    voice_id: str = Form(...), file: UploadFile = File(...), user: dict = Depends(current_user_with_quota),
):
    ensure_feature("voice_changer")
    settings = _require_configured()
    content, filename, content_type = await _read_capped(file)
    quote = audio_tool_quote("voice_changer", await _measure_seconds(content, filename))
    charged = check_and_deduct_credits(settings, user, "voice_changer", amount=quote.credits)
    record = job_store.create(
        {"filename": filename, "voice_id": voice_id, "kind": "voice_changer"},
        category="voice_changer", user_id=user["id"], credits_charged=charged,
    )
    job_id = record["id"]
    asyncio.create_task(_run_voice_changer_job(job_id, voice_id, filename, content, content_type, settings))
    return record


@router.get("/voice-changer/{job_id}")
async def get_voice_changer_job(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    return record
