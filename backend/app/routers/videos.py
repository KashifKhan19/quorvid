from __future__ import annotations

import re
import zipfile

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ..config import CACHE_DIR, JOBS_DIR, get_settings
from ..db import credit_store, job_store
from ..deps import current_user, current_user_with_quota, ensure_owns, owner_filter
from ..models import CreateBatchRequest, CreateVideoRequest, JobResponse
from ..services.pricing import charge_video
from ..services.media_cleanup import delete_job_files
from ..worker import enqueue

router = APIRouter(prefix="/api/videos", tags=["videos"])

_UNSAFE_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]+')


def _safe_filename(name: str, fallback: str) -> str:
    name = _UNSAFE_FILENAME_CHARS.sub(" ", (name or "").strip()).strip()
    name = re.sub(r"\s+", " ", name)[:80].strip()
    return name or fallback


def _to_response(record: dict) -> JobResponse:
    return JobResponse(**record)


@router.post("", response_model=JobResponse)
async def create_video(req: CreateVideoRequest, user: dict = Depends(current_user_with_quota)):
    if req.mode == "prompt" and not req.prompt:
        raise HTTPException(400, "prompt is required when mode='prompt'")
    if req.mode == "script" and not req.script:
        raise HTTPException(400, "script is required when mode='script'")

    charged, free_slot = charge_video(get_settings(), user, req.model_dump(mode="json"))
    record = job_store.create(req.model_dump(mode="json"), user_id=user["id"], credits_charged=charged)
    if free_slot is not None:
        credit_store.attach_free_pool(free_slot, record["id"])
    await enqueue(record["id"])
    return _to_response(record)


@router.post("/batch", response_model=list[JobResponse])
async def create_batch(req: CreateBatchRequest, user: dict = Depends(current_user_with_quota)):
    """Mass-produce: turn a list of prompts/scripts into a queue of videos
    (e.g. a batch of Shorts topics), all sharing a batch_id for tracking."""
    from ..db import new_id

    batch_id = new_id()
    records = []
    for item in req.items:
        if req.mode == "prompt" and not item.prompt:
            raise HTTPException(400, "each item needs a prompt when mode='prompt'")
        if req.mode == "script" and not item.script:
            raise HTTPException(400, "each item needs a script when mode='script'")

        single = CreateVideoRequest(
            mode=req.mode,
            prompt=item.prompt,
            script=item.script,
            title=item.title,
            video_type=req.video_type,
            aspect_ratio=req.aspect_ratio,
            target_duration_seconds=req.target_duration_seconds,
            voice=req.voice,
            visual_source=req.visual_source,
            captions=req.captions,
            music=req.music,
            music_style=req.music_style,
            caption_style=req.caption_style,
            template=req.template,
            brand_kit_id=req.brand_kit_id,
            generate_seo=req.generate_seo,
            export_subtitles=req.export_subtitles,
            narration_style=req.narration_style,
            narration_quality=req.narration_quality,
            visual_filter=req.visual_filter,
            blocked_visual_terms=req.blocked_visual_terms,
        )
        charged, free_slot = charge_video(get_settings(), user, single.model_dump(mode="json"), created=records)
        record = job_store.create(
            single.model_dump(mode="json"), batch_id=batch_id, user_id=user["id"], credits_charged=charged,
        )
        if free_slot is not None:
            credit_store.attach_free_pool(free_slot, record["id"])
        records.append(record)

    for record in records:
        await enqueue(record["id"])

    return [_to_response(r) for r in records]


@router.get("/batch/{batch_id}", response_model=list[JobResponse])
async def get_batch(batch_id: str, user: dict = Depends(current_user)):
    records = job_store.list(batch_id=batch_id, user_id=owner_filter(user))
    if not records:
        raise HTTPException(404, "batch not found")
    return [_to_response(r) for r in records]


@router.get("/batch/{batch_id}/zip")
async def download_batch_zip(batch_id: str, user: dict = Depends(current_user)):
    """Bundles every completed video in a Mass-Produce batch into one .zip -- built
    fresh on each request (rebuilt/overwritten at the same cache path, not accumulated)
    since a batch can still be mid-run the first time someone asks for it. Each video
    gets its own folder inside the zip (by title) carrying its .mp4 plus .srt/.vtt
    subtitles when those were generated, rather than flat same-named files colliding."""
    records = job_store.list(batch_id=batch_id, user_id=owner_filter(user))
    if not records:
        raise HTTPException(404, "batch not found")

    completed = [r for r in records if r.get("status") == "completed" and r.get("output_url")]
    if not completed:
        raise HTTPException(400, "No completed videos in this batch yet — try again once at least one has finished.")

    zip_path = CACHE_DIR / f"batch_{batch_id}.zip"
    used_names: set[str] = set()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, record in enumerate(completed):
            job_dir = JOBS_DIR / record["id"]
            video_path = job_dir / "output.mp4"
            if not video_path.exists():
                continue

            title = record.get("request", {}).get("title") or record.get("request", {}).get("prompt") or f"video {i + 1}"
            folder = _safe_filename(title, f"video_{i + 1}")
            candidate, n = folder, 1
            while candidate in used_names:
                n += 1
                candidate = f"{folder} ({n})"
            used_names.add(candidate)

            zf.write(video_path, arcname=f"{candidate}/output.mp4")
            for extra in ("captions.srt", "captions.vtt"):
                extra_path = job_dir / extra
                if extra_path.exists():
                    zf.write(extra_path, arcname=f"{candidate}/{extra}")

    return FileResponse(zip_path, media_type="application/zip", filename=f"batch_{batch_id}.zip")


@router.get("", response_model=list[JobResponse])
async def list_videos(limit: int = 50, user: dict = Depends(current_user)):
    return [_to_response(r) for r in job_store.list(limit=limit, user_id=owner_filter(user))]


_IN_PROGRESS = {"queued", "writing_script", "generating_voice", "sourcing_visuals", "analyzing", "translating", "rendering"}


@router.delete("/{job_id}")
async def delete_video(job_id: str, user: dict = Depends(current_user)):
    """A customer deleting something from their Library: removes the record AND the files on disk.
    (Works for every kind of item the Library lists -- videos, images, audio, clips.)"""
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    if record.get("status") in _IN_PROGRESS:
        raise HTTPException(409, "This is still being made. Wait until it finishes, then delete it.")
    delete_job_files(record)
    job_store.delete(job_id)
    return {"deleted": job_id}


@router.get("/{job_id}", response_model=JobResponse)
async def get_video(job_id: str, user: dict = Depends(current_user)):
    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    ensure_owns(record, user)
    return _to_response(record)
