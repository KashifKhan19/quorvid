"""
Removing a job's files from disk. Used when a customer deletes something from their Library (so the
Privacy Policy's promise -- "delete it and it's gone" -- is actually true) and by admin moderation.

Each feature writes its output under its own storage folder, keyed by the job id; uploads a job used are
removed too unless another job still references them.
"""

from __future__ import annotations

import glob
import logging
import shutil
from pathlib import Path

from ..config import (
    AI_VIDEO_DIR, AUDIO_DIR, AUDIO_TOOLS_DIR, AVATAR_DIR, IMAGE_UPLOADS_DIR, IMAGES_DIR, JOBS_DIR, LIPSYNC_DIR,
    UPLOADS_DIR,
)
from ..db import job_store

logger = logging.getLogger("app.media_cleanup")

_OUTPUT_DIRS = (JOBS_DIR, IMAGES_DIR, AUDIO_DIR, AVATAR_DIR, AI_VIDEO_DIR, AUDIO_TOOLS_DIR, LIPSYNC_DIR)


def _remove_child(base: Path, name: str) -> bool:
    """rmtree base/name, but only if it really is a direct child of base (the id comes from the database,
    yet a path-escape here would be catastrophic, so it is checked anyway)."""
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        return False
    target = (base / name).resolve()
    if target.parent != base.resolve() or not target.is_dir():
        return False
    shutil.rmtree(target, ignore_errors=True)
    return True


def _still_referenced(key: str, value: str, ignore_job_id: str) -> bool:
    for other in job_store.list(limit=100000):
        if other["id"] == ignore_job_id:
            continue
        req = other.get("request") or {}
        if key == "source_upload_id" and req.get("source_upload_id") == value:
            return True
        if key == "asset_id" and any(r.get("asset_id") == value for r in (req.get("reference_images") or [])):
            return True
    return False


def delete_job_files(job: dict) -> int:
    """Deletes the job's output folder(s) and any uploads only this job used. Returns folders removed."""
    removed = sum(1 for base in _OUTPUT_DIRS if _remove_child(base, job["id"]))
    req = job.get("request") or {}
    upload_id = req.get("source_upload_id")
    if upload_id and not _still_referenced("source_upload_id", upload_id, job["id"]):
        removed += int(_remove_child(UPLOADS_DIR, upload_id))
    for ref in req.get("reference_images") or []:
        asset_id = ref.get("asset_id")
        if asset_id and asset_id.isalnum() and not _still_referenced("asset_id", asset_id, job["id"]):
            # reference images are single files named <asset_id>.<ext>, not folders
            for f in IMAGE_UPLOADS_DIR.glob(f"{glob.escape(asset_id)}.*"):
                if f.resolve().parent == IMAGE_UPLOADS_DIR.resolve():
                    f.unlink(missing_ok=True)
                    removed += 1
    logger.info("Deleted %d folder(s) for job %s", removed, job["id"])
    return removed
