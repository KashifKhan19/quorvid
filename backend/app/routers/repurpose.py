from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..config import UPLOADS_DIR, get_settings
from ..db import credit_store, job_store, new_id
from ..deps import current_user, current_user_with_quota, ensure_owns, owner_filter
from ..models import JobResponse, RepurposeRequest, UploadResponse
from ..services.pricing import charge, repurpose_quote
from ..services.renderer import probe_duration, trim_silence
from ..services.repurpose_pipeline import run_repurpose_batch

router = APIRouter(prefix="/api/repurpose", tags=["repurpose"])

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
MAX_UPLOAD_BYTES = 1024 * 1024 * 1024  # 1 GB


@router.post("/upload", response_model=UploadResponse)
async def upload_source_video(
    file: UploadFile = File(...), trim_silence_gaps: bool = Form(False), user: dict = Depends(current_user),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    upload_id = new_id()
    upload_dir = UPLOADS_DIR / upload_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / f"source{ext}"

    size = 0
    with dest.open("wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                out.close()
                shutil.rmtree(upload_dir, ignore_errors=True)
                raise HTTPException(413, "File too large (max 1 GB).")
            out.write(chunk)

    try:
        duration = probe_duration(dest)
    except Exception as exc:  # noqa: BLE001
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise HTTPException(400, f"Could not read this video file: {exc}") from exc

    if duration < 20:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise HTTPException(400, "Video is too short to repurpose (need at least ~20s of content).")

    original_duration = None
    if trim_silence_gaps:
        # Opt-in (default off) -- this rewrites the stored source file in place, and both
        # Shorts-repurposing and Translate-from-upload consume whatever's on disk here, so
        # trimming once at upload time benefits either path without redoing the work.
        trimmed_path = upload_dir / f"trimmed{ext}"
        _, before, after = await asyncio.to_thread(trim_silence, dest, trimmed_path)
        if after < before - 0.5:  # only swap in the trimmed file if it actually removed something meaningful
            trimmed_path.replace(dest)
            original_duration = round(before, 2)
            duration = after
        else:
            trimmed_path.unlink(missing_ok=True)

    return UploadResponse(
        upload_id=upload_id, filename=file.filename or dest.name, duration_seconds=round(duration, 2),
        original_duration_seconds=original_duration,
    )


def _resolve_source_path(req: RepurposeRequest, user: dict) -> tuple[Path, bool]:
    """Returns (path, source_already_has_burned_in_captions)."""
    if req.source_job_id:
        job = job_store.get(req.source_job_id)
        if job is None or job.get("status") != "completed" or not job.get("output_url"):
            raise HTTPException(404, "source_job_id does not refer to a completed video in this app.")
        ensure_owns(job, user)
        from ..config import JOBS_DIR
        path = JOBS_DIR / req.source_job_id / "output.mp4"
        if not path.exists():
            raise HTTPException(404, "Source video file is missing on disk.")
        # A video this app generated may already have captions burned into its pixels --
        # burning a second set on top produces overlapping, unreadable double captions.
        already_captioned = bool(job.get("request", {}).get("captions"))
        return path, already_captioned

    if req.source_upload_id:
        upload_dir = UPLOADS_DIR / req.source_upload_id
        matches = list(upload_dir.glob("source.*")) if upload_dir.exists() else []
        if not matches:
            raise HTTPException(404, "source_upload_id not found. Upload the video first via /api/repurpose/upload.")
        return matches[0], False  # unknown for arbitrary uploads -- assume no burned-in captions

    raise HTTPException(400, "Provide either source_job_id or source_upload_id.")


@router.post("", response_model=list[JobResponse])
async def create_repurpose_batch(req: RepurposeRequest, user: dict = Depends(current_user_with_quota)):
    source_path, source_already_captioned = _resolve_source_path(req, user)
    settings = get_settings()

    batch_id = new_id()
    request_payload = req.model_dump(mode="json")
    if source_already_captioned and request_payload.get("captions"):
        # avoid double-burned, overlapping captions -- the source already has its own
        request_payload["captions"] = False

    # Shorts cut from a video this app made inherit its category (a history video's shorts are
    # still "history" for library filtering); shorts from an arbitrary upload get their own bucket.
    category = "shorts"
    if req.source_job_id:
        source_job = job_store.get(req.source_job_id)
        if source_job and source_job.get("category"):
            category = source_job["category"]

    records = []
    one_short = repurpose_quote(1)
    for i in range(req.num_shorts):
        charged, free_slot = charge(settings, user, "repurpose", one_short.credits, one_short.free_eligible, created=records)
        record = job_store.create(
            {**request_payload, "kind": "repurpose", "title": f"Short {i + 1}"},
            batch_id=batch_id, category=category, user_id=user["id"], credits_charged=charged,
        )
        if free_slot is not None:
            credit_store.attach_free_pool(free_slot, record["id"])
        records.append(record)

    job_ids = [r["id"] for r in records]
    asyncio.create_task(run_repurpose_batch(job_ids, source_path, request_payload, settings))

    return [JobResponse(**r) for r in records]


@router.get("/batch/{batch_id}", response_model=list[JobResponse])
async def get_repurpose_batch(batch_id: str, user: dict = Depends(current_user)):
    records = job_store.list(batch_id=batch_id, user_id=owner_filter(user))
    if not records:
        raise HTTPException(404, "batch not found")
    return [JobResponse(**r) for r in records]
