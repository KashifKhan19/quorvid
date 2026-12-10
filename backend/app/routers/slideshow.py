from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from ..config import get_settings
from ..db import credit_store, job_store
from ..deps import current_user, current_user_with_quota, ensure_owns
from ..models import JobResponse, SlideshowRequest
from ..services.pricing import charge, slideshow_quote
from ..services.slideshow_pipeline import run_slideshow_job

router = APIRouter(prefix="/api/slideshow", tags=["slideshow"])


def _to_response(record: dict) -> JobResponse:
    return JobResponse(**record)


@router.post("", response_model=JobResponse)
async def create_slideshow(req: SlideshowRequest, user: dict = Depends(current_user_with_quota)):
    # Runs as its own task rather than through the shared render queue, same pattern as
    # translate.py/repurpose.py -- keeps slideshow jobs (comparatively quick: no
    # script-writing or TTS calls) from queuing behind a long narrated-video render.
    quote = slideshow_quote()
    charged, free_slot = charge(get_settings(), user, "slideshow", quote.credits, quote.free_eligible)
    record = job_store.create(
        req.model_dump(mode="json") | {"kind": "slideshow"}, category="slideshow", user_id=user["id"],
        credits_charged=charged,
    )
    if free_slot is not None:
        credit_store.attach_free_pool(free_slot, record["id"])
    asyncio.create_task(run_slideshow_job(record["id"], get_settings()))
    return _to_response(record)


@router.get("/{job_id}", response_model=JobResponse)
async def get_slideshow(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    return _to_response(record)
