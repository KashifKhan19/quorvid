from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from ..config import UPLOADS_DIR, get_settings
from ..db import credit_store, job_store, new_id
from ..deps import current_user_with_quota, ensure_owns
from ..models import JobResponse, TranslateRequest
from ..services.pricing import charge, translation_quote
from ..services.renderer import probe_duration
from ..services.translation_pipeline import run_translation_from_upload, run_translation_job

router = APIRouter(prefix="/api/translate", tags=["translate"])


@router.post("", response_model=JobResponse)
async def translate_video(req: TranslateRequest, user: dict = Depends(current_user_with_quota)):
    settings = get_settings()

    if req.source_job_id:
        source = job_store.get(req.source_job_id)
        if source is None or source.get("status") != "completed":
            raise HTTPException(400, "source_job_id must refer to a completed video in this app.")
        ensure_owns(source, user)
        if not source.get("segments"):
            raise HTTPException(400, "Source video has no per-scene data to translate (too old, or never had any).")

        category = source.get("category") or "translated"
        request_payload = {
            "kind": "translation", "source_job_id": req.source_job_id,
            "target_language_code": req.target_language_code, "target_language_name": req.target_language_name,
            "voice": req.voice, "music": req.music, "music_style": req.music_style,
            "aspect_ratio": source["request"]["aspect_ratio"],
            "title": f"{source['request'].get('title') or source['request'].get('prompt') or 'Untitled'} ({req.target_language_name})",
        }
        quote = translation_quote(settings, source.get("duration_seconds") or 60, req.voice)
        charged, free_slot = charge(settings, user, "translation", quote.credits, quote.free_eligible)
        record = job_store.create(request_payload, category=category, user_id=user["id"], credits_charged=charged)
        if free_slot is not None:
            credit_store.attach_free_pool(free_slot, record["id"])
        asyncio.create_task(run_translation_job(
            record["id"], req.source_job_id, req.target_language_code, req.target_language_name,
            req.voice, req.music, settings, music_style=req.music_style,
        ))
        return JobResponse(**record)

    if req.source_upload_id:
        upload_dir = UPLOADS_DIR / req.source_upload_id
        matches = list(upload_dir.glob("source.*")) if upload_dir.exists() else []
        if not matches:
            raise HTTPException(404, "source_upload_id not found. Upload the video first via /api/repurpose/upload.")
        if not req.aspect_ratio:
            raise HTTPException(400, "aspect_ratio is required when translating an uploaded video.")

        source_path: Path = matches[0]
        request_payload = {
            "kind": "translation", "source_upload_id": req.source_upload_id,
            "target_language_code": req.target_language_code, "target_language_name": req.target_language_name,
            "voice": req.voice, "music": req.music, "music_style": req.music_style, "captions": req.captions,
            "aspect_ratio": req.aspect_ratio.value,
            "title": f"{source_path.stem} ({req.target_language_name})",
        }
        try:
            source_seconds = probe_duration(source_path)
        except Exception:  # noqa: BLE001 -- can't measure it: charge as a one-minute video rather than refuse
            source_seconds = 60
        quote = translation_quote(settings, source_seconds, req.voice)
        charged, free_slot = charge(settings, user, "translation", quote.credits, quote.free_eligible)
        record = job_store.create(request_payload, category="translated", user_id=user["id"], credits_charged=charged)
        if free_slot is not None:
            credit_store.attach_free_pool(free_slot, record["id"])
        asyncio.create_task(run_translation_from_upload(
            record["id"], source_path, req.target_language_code, req.target_language_name,
            req.voice, req.aspect_ratio, req.captions, req.music, settings, music_style=req.music_style,
        ))
        return JobResponse(**record)

    raise HTTPException(400, "Provide either source_job_id or source_upload_id.")
