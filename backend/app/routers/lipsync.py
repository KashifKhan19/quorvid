"""
Local, free, no-API talking-head avatar -- runs as its own task (not through
the shared render queue) since it's comparatively quick once the env is warm,
mirroring avatar.py's own pattern.
"""

from __future__ import annotations

import asyncio
import glob
import logging

from fastapi import APIRouter, Depends, HTTPException

from ..config import IMAGE_UPLOADS_DIR, LIPSYNC_DIR, get_settings
from ..db import job_store
from ..deps import current_user, current_user_with_quota, ensure_feature, ensure_owns
from ..models import JobResponse, LipSyncRequest
from ..services.auth import check_and_deduct_credits
from ..services.lipsync import LipSyncError, generate_lipsync_video, lipsync_configured
from ..services.renderer import convert_audio_to_wav, extract_thumbnail, probe_duration
from ..services.tts import TTSEngine, resolve_voice

router = APIRouter(prefix="/api/lipsync", tags=["lipsync"])
logger = logging.getLogger("app.routers.lipsync")


def _preview(text: str, max_len: int = 120) -> str:
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


@router.get("/configured")
async def lipsync_status():
    return {"configured": lipsync_configured()}


async def _run_lipsync_job(job_id: str, script: str, source_image_asset_id: str, voice: str) -> None:
    out_dir = LIPSYNC_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        matches = list(IMAGE_UPLOADS_DIR.glob(f"{glob.escape(source_image_asset_id)}.*"))
        if not matches:
            raise LipSyncError("That uploaded photo could not be found -- it may have been deleted. Upload it again.")
        source_image_path = matches[0]

        job_store.update(job_id, status="generating_voice", progress=20, message="Synthesizing narration...")
        settings = get_settings()
        tts = TTSEngine(settings)
        resolved_voice = resolve_voice(voice, "custom")
        tts_result = await tts.synthesize(script, resolved_voice, out_dir / "narration.mp3")
        narration_wav = await asyncio.to_thread(convert_audio_to_wav, tts_result.audio_path, out_dir / "narration.wav")

        job_store.update(job_id, status="rendering", progress=40, message="Animating the photo to match the narration (can take a minute or two)...")
        output_path = await generate_lipsync_video(source_image_path, narration_wav, out_dir)

        job_store.update(job_id, progress=90, message="Finalizing...")
        thumbnail_path = out_dir / "thumbnail.jpg"
        duration = None
        try:
            duration = probe_duration(output_path)
            extract_thumbnail(output_path, thumbnail_path, min(1.0, duration / 2) if duration else 0.5)
        except Exception:  # noqa: BLE001
            thumbnail_path = None  # non-fatal -- the video itself is still valid

        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media-lipsync/{job_id}/output.mp4",
            thumbnail_url=f"/media-lipsync/{job_id}/thumbnail.jpg" if thumbnail_path and thumbnail_path.exists() else None,
            duration_seconds=round(duration, 2) if duration else None,
        )
    except LipSyncError as exc:
        # Already a short, clean, plain-English message meant for the UI -- see
        # services/lipsync.py's own handling of exactly this concern.
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
    except Exception as exc:  # noqa: BLE001
        # Anything NOT already a LipSyncError is an unanticipated failure (a bad audio
        # file, a permissions error, etc.) -- the real exception is logged server-side
        # for debugging, but the user only ever sees one clean, generic message, never
        # a raw Python exception/traceback in the product's UI.
        logger.exception("Unexpected failure in lip-sync job %s", job_id)
        job_store.update(job_id, status="failed", message="Failed", error="Something went wrong while generating this video. Please try again.")


@router.post("", response_model=JobResponse)
async def create_lipsync(req: LipSyncRequest, user: dict = Depends(current_user_with_quota)):
    ensure_feature("lipsync")
    if not lipsync_configured():
        raise HTTPException(400, "Lip Sync isn't available right now. Please try again later.")
    charged = check_and_deduct_credits(get_settings(), user, "lip_sync")
    record = job_store.create(
        {"script": _preview(req.script), "source_image_asset_id": req.source_image_asset_id, "voice": req.voice, "kind": "lip_sync"},
        category="lip_sync", user_id=user["id"], credits_charged=charged,
    )
    job_id = record["id"]
    asyncio.create_task(_run_lipsync_job(job_id, req.script, req.source_image_asset_id, req.voice))
    return record


@router.get("/{job_id}", response_model=JobResponse)
async def get_lipsync_job(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "lip-sync job not found")
    ensure_owns(record, user)
    return record
