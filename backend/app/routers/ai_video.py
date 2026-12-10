"""
Standalone AI video clips: a text prompt, optionally animating a start image (an upload, or an
image the user generated). Runs as a background job (generation takes ~30-90 s) and is billed
per 5 seconds of footage -- see services/replicate_video.py for the provider side.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..config import AI_VIDEO_DIR, IMAGES_DIR, get_settings
from ..db import job_store
from ..deps import current_user, current_user_with_quota, ensure_owns
from ..models import JobResponse
from ..services import replicate_video as rv
from ..services.auth import check_and_deduct_credits

router = APIRouter(prefix="/api/ai-video", tags=["ai-video"])
logger = logging.getLogger("app.routers.ai_video")

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


@router.get("/options")
async def options():
    """What the page can offer, and whether the feature is available at all."""
    return {
        "configured": get_settings().replicate_configured,
        "aspect_ratios": rv.RATIOS,
        "durations": list(rv.DURATIONS),
        "resolutions": list(rv.RESOLUTIONS),
    }


def _credit_plan(duration: int, resolution: str) -> tuple[str, int]:
    """(credit feature key, multiplier): priced per 5 seconds, HD costs more."""
    return ("ai_video_hd" if resolution == "720p" else "ai_video"), duration // 5


async def _run(job_id: str, prompt: str, ratio: str, duration: int, resolution: str, image: Optional[bytes], settings) -> None:
    out_path = AI_VIDEO_DIR / job_id / "output.mp4"
    try:
        job_store.update(job_id, status="rendering", progress=15, message="Generating video (usually under a minute)...")
        await rv.generate_clip(settings, prompt, ratio, duration, resolution, out_path, image_bytes=image)
        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media-ai-video/{job_id}/output.mp4", duration_seconds=float(duration),
        )
    except rv.ReplicateVideoError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))  # refunds automatically
    except Exception:  # noqa: BLE001
        logger.exception("AI video job %s crashed", job_id)
        job_store.update(job_id, status="failed", message="Failed", error="Something went wrong. Please try again.")


@router.post("", response_model=JobResponse)
async def create_ai_video(
    prompt: str = Form(..., min_length=3, max_length=1500),
    aspect_ratio: str = Form("16:9"),
    duration: int = Form(5),
    resolution: str = Form("480p"),
    file: Optional[UploadFile] = File(None),
    image_id: Optional[str] = Form(None),
    user: dict = Depends(current_user_with_quota),
):
    settings = get_settings()
    if not settings.replicate_configured:
        raise HTTPException(400, "AI video isn't available right now. Please try again later.")
    if aspect_ratio not in rv.RATIOS:
        raise HTTPException(400, f"Unsupported shape. Choose one of: {', '.join(rv.RATIOS)}.")
    if duration not in rv.DURATIONS:
        raise HTTPException(400, "Length must be 5 or 10 seconds.")
    if resolution not in rv.RESOLUTIONS:
        raise HTTPException(400, "Quality must be 480p or 720p.")

    image: Optional[bytes] = None
    if file is not None:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
        image = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(image) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Image too large (max 20 MB).")
    elif image_id:
        record = job_store.get(image_id)
        if record is None or record.get("category") != "image" or record.get("status") != "completed":
            raise HTTPException(404, "image not found")
        ensure_owns(record, user)
        name = Path(record.get("output_url") or "").name
        path = (IMAGES_DIR / image_id / name).resolve()
        if not name or IMAGES_DIR.resolve() not in path.parents or not path.exists():
            raise HTTPException(404, "image file is missing")
        image = path.read_bytes()

    feature, multiplier = _credit_plan(duration, resolution)
    charged = check_and_deduct_credits(settings, user, feature, multiplier=multiplier)
    record = job_store.create(
        {
            "kind": "ai_video", "prompt": prompt[:200], "aspect_ratio": aspect_ratio,
            "duration": duration, "resolution": resolution, "from_image": image is not None,
        },
        category="ai_video", user_id=user["id"], credits_charged=charged,
    )
    asyncio.create_task(_run(record["id"], prompt, aspect_ratio, duration, resolution, image, settings))
    return record


@router.get("/{job_id}", response_model=JobResponse)
async def get_ai_video(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None or record.get("category") != "ai_video":
        raise HTTPException(404, "video not found")
    ensure_owns(record, user)
    return record
