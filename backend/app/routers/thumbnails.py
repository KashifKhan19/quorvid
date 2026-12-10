"""YouTube-style thumbnails for a finished video -- see services/thumbnail.py."""

from __future__ import annotations

import asyncio
import io
import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image
from pydantic import BaseModel, Field

from ..config import JOBS_DIR, get_settings
from ..db import credit_store, job_store
from ..deps import current_user, ensure_owns
from ..services.auth import check_and_deduct_credits
from ..services import thumbnail as thumb

router = APIRouter(prefix="/api/videos", tags=["thumbnails"])
logger = logging.getLogger("app.routers.thumbnails")


class ThumbnailRequest(BaseModel):
    text: Optional[str] = Field(None, max_length=60, description="Hook text to burn in (default: written for you).")
    source: Literal["ai", "frame"] = Field(
        "ai", description="'ai' = AI-generated background (uses credits); 'frame' = the video's own best frame (free).",
    )
    aspect_ratio: Optional[Literal["16:9", "9:16", "1:1"]] = None


@router.post("/{job_id}/thumbnail")
async def make_thumbnail(job_id: str, req: ThumbnailRequest, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    job_dir = JOBS_DIR / job_id
    if record.get("status") != "completed" or not (job_dir / "output.mp4").exists():
        raise HTTPException(400, "Thumbnails can be made once the video has finished rendering.")

    settings = get_settings()
    request = record.get("request") or {}
    aspect = req.aspect_ratio or request.get("aspect_ratio") or "16:9"
    title = request.get("title") or (record.get("seo") or {}).get("titles", [""])[0] or "Untitled"
    hook, image_prompt = await thumb.plan_thumbnail(settings, title, record.get("script") or "")
    text = (req.text or hook).strip().upper()

    source, charged, note = "frame", 0, None
    background: Image.Image | None = None
    if req.source == "ai":
        if not settings.STABILITY_API_KEY:
            note = "AI images aren't available right now, so your video's best frame was used instead."
        else:
            charged = check_and_deduct_credits(settings, user, "thumbnail")
            try:
                png = await thumb.stability_background(settings, image_prompt, aspect)
                background = Image.open(io.BytesIO(png))
                source = "ai"
            except Exception:
                logger.exception("AI thumbnail background failed for job %s", job_id)
                if charged:
                    credit_store.grant(user["id"], charged, reason="refund", reference=f"thumbnail:{job_id}")
                    charged = 0
                note = "The AI image couldn't be generated (you weren't charged), so your video's best frame was used."
    if background is None:
        try:
            background = await asyncio.to_thread(thumb.best_frame, job_dir)
        except thumb.ThumbnailError as exc:
            raise HTTPException(400, str(exc)) from exc

    n = len(list(job_dir.glob("thumb_*.jpg"))) + 1
    out_path = job_dir / f"thumb_{n}.jpg"
    await asyncio.to_thread(thumb.compose, background, text, aspect, out_path)
    return {"url": f"/media/{job_id}/{out_path.name}", "text": text, "source": source, "charged": charged, "note": note}
