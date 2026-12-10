"""
Standalone prompt -> image generation. No video involved -- runs as a
background job like everything else in this app (AI generation can take
10-30s) rather than a synchronous request the frontend sits and waits on.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from ..config import IMAGES_DIR, get_settings
from ..db import job_store, new_id
from ..deps import current_user, current_user_with_quota, ensure_owns, owner_filter
from ..models import CreateImageBatchRequest, ImageGenRequest, JobResponse
from ..services.auth import check_and_deduct_credits, check_and_deduct_credits_for_batch
from ..services.media_sourcing import generate_standalone_image

router = APIRouter(prefix="/api/images", tags=["images"])


def _preview(text: str, max_len: int = 120) -> str:
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


async def _run_image_job(image_id: str, prompt: str, style: str, aspect_ratio: str, settings) -> None:
    out_dir = IMAGES_DIR / image_id
    try:
        job_store.update(image_id, status="rendering", progress=40, message="Generating image...")
        path, provider = await generate_standalone_image(settings, prompt, style, aspect_ratio, out_dir)
        job_store.update(
            image_id, status="completed", progress=100,
            message="Done" if provider == "ai" else (
                "Done (stock photo -- add an image-generation key for real AI generation)"
                if provider == "stock" else
                "Done (placeholder -- add an image-generation or stock-media key for a real image)"
            ),
            output_url=f"/media-images/{image_id}/{path.name}",
            provider=provider,
        )
    except Exception as exc:  # noqa: BLE001
        job_store.update(image_id, status="failed", message="Failed", error=str(exc))


@router.post("", response_model=JobResponse)
async def create_image(req: ImageGenRequest, user: dict = Depends(current_user_with_quota)):
    settings = get_settings()
    charged = check_and_deduct_credits(settings, user, "image")
    record = job_store.create(
        {
            "prompt": _preview(req.prompt), "style": req.style.value,
            "aspect_ratio": req.aspect_ratio.value, "kind": "image",
        },
        category="image", user_id=user["id"], credits_charged=charged,
    )
    image_id = record["id"]
    asyncio.create_task(_run_image_job(image_id, req.prompt, req.style.value, req.aspect_ratio.value, settings))
    return record


@router.post("/batch", response_model=list[JobResponse])
async def create_image_batch(req: CreateImageBatchRequest, user: dict = Depends(current_user_with_quota)):
    """Mass-produce images: turn a list of prompts into a queue of images, all sharing a
    batch_id for tracking -- mirrors /api/videos/batch."""
    settings = get_settings()
    batch_id = new_id()
    records = []
    for item in req.items:
        charged = check_and_deduct_credits_for_batch(settings, user, "image", records)
        record = job_store.create(
            {
                "prompt": _preview(item.prompt), "style": req.style.value,
                "aspect_ratio": req.aspect_ratio.value, "kind": "image",
            },
            batch_id=batch_id, category="image", user_id=user["id"], credits_charged=charged,
        )
        records.append(record)

    for item, record in zip(req.items, records):
        asyncio.create_task(
            _run_image_job(record["id"], item.prompt, req.style.value, req.aspect_ratio.value, settings)
        )
    return records


@router.get("/batch/{batch_id}", response_model=list[JobResponse])
async def get_image_batch(batch_id: str, user: dict = Depends(current_user)):
    records = job_store.list(batch_id=batch_id, user_id=owner_filter(user))
    if not records:
        raise HTTPException(404, "batch not found")
    return records


@router.get("/{image_id}", response_model=JobResponse)
async def get_image_job(image_id: str, user: dict = Depends(current_user)):
    record = job_store.get(image_id)
    if record is None:
        raise HTTPException(404, "image job not found")
    ensure_owns(record, user)
    return record
