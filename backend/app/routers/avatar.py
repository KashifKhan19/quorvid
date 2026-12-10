"""
Talking-head avatar videos via D-ID. Runs as a background job like
everything else in this app -- generation takes 10-40s+ depending on script
length, not something an HTTP request should sit and wait on.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from ..config import AVATAR_DIR, get_settings
from ..db import job_store
from ..deps import current_user, current_user_with_quota, ensure_feature, ensure_owns
from ..models import AvatarRequest, JobResponse
from ..services.auth import check_and_deduct_credits
from ..services.avatar import (
    AVATAR_VOICES,
    AvatarGenerationError,
    fetch_avatar_presets,
    generate_avatar_video,
    get_credits,
)
from ..services.renderer import extract_thumbnail, probe_duration

router = APIRouter(prefix="/api/avatar", tags=["avatar"])


def _preview(text: str, max_len: int = 120) -> str:
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


@router.get("/voices")
async def list_avatar_voices():
    return AVATAR_VOICES


@router.get("/presets")
async def get_avatar_presets(user: dict = Depends(current_user)):
    settings = get_settings()
    return await fetch_avatar_presets(settings)


@router.get("/credits")
async def avatar_credits(user: dict = Depends(current_user)):
    settings = get_settings()
    if not settings.d_id_configured:
        return {"configured": False}
    data = await get_credits(settings)
    if data is None:
        return {"configured": True, "remaining": None}
    return {"configured": True, "remaining": data.get("remaining")}


async def _run_avatar_job(job_id: str, script: str, source_image_url: str, voice_id: str, settings) -> None:
    out_dir = AVATAR_DIR / job_id
    try:
        job_store.update(job_id, status="rendering", progress=30, message="Generating avatar video (this can take up to a minute)...")
        output_path = await generate_avatar_video(settings, script, source_image_url, voice_id, out_dir)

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
            output_url=f"/media-avatar/{job_id}/output.mp4",
            thumbnail_url=f"/media-avatar/{job_id}/thumbnail.jpg" if thumbnail_path and thumbnail_path.exists() else None,
            duration_seconds=round(duration, 2) if duration else None,
        )
    except AvatarGenerationError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
    except Exception as exc:  # noqa: BLE001
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))


@router.post("", response_model=JobResponse)
async def create_avatar(req: AvatarRequest, user: dict = Depends(current_user_with_quota)):
    ensure_feature("avatar")
    settings = get_settings()
    if not settings.d_id_configured:
        raise HTTPException(400, "Avatar videos aren't available right now. Please try again later.")
    charged = check_and_deduct_credits(settings, user, "avatar")
    record = job_store.create(
        {"script": _preview(req.script), "source_image_url": req.source_image_url, "voice_id": req.voice_id, "kind": "avatar"},
        category="avatar", user_id=user["id"], credits_charged=charged,
    )
    job_id = record["id"]
    asyncio.create_task(_run_avatar_job(job_id, req.script, req.source_image_url, req.voice_id, settings))
    return record


@router.get("/{job_id}", response_model=JobResponse)
async def get_avatar_job(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "avatar job not found")
    ensure_owns(record, user)
    return record
