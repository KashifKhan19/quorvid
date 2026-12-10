from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends

from ..db import job_store
from ..deps import current_user, owner_filter

router = APIRouter(prefix="/api/stats", tags=["stats"])

AUDIO_CATEGORIES = {"audio", "sound_effect", "noise_removal", "voice_changer"}
IMAGE_CATEGORIES = {"image"}

# A commonly-cited rule of thumb for manual video editing (sourcing footage, cutting,
# captioning, mixing audio) -- used only for the dashboard's "time saved" estimate, always
# labeled as an estimate rather than presented as a precise measurement.
EDIT_MINUTES_PER_OUTPUT_MINUTE = 12.0


def _kind_of(category: str) -> str:
    if category in AUDIO_CATEGORIES:
        return "audio"
    if category in IMAGE_CATEGORIES:
        return "image"
    return "video"


@router.get("")
async def get_stats(user: dict = Depends(current_user)):
    # effectively "all" for admins/local, "just mine" for everyone else -- this is a
    # small local SQLite table either way.
    jobs = job_store.list(limit=100000, user_id=owner_filter(user))

    total = len(jobs)
    completed = [j for j in jobs if j.get("status") == "completed"]
    failed = [j for j in jobs if j.get("status") == "failed"]
    in_progress = total - len(completed) - len(failed)

    by_kind = Counter(_kind_of(j.get("category") or "other") for j in jobs)
    by_category = Counter(j.get("category") or "other" for j in jobs)

    total_output_seconds = sum(j.get("duration_seconds") or 0 for j in completed)

    # Recent activity: jobs created per day, last 14 days (UTC, matching created_at's own tz).
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=i)) for i in range(13, -1, -1)]
    per_day = defaultdict(int)
    for j in jobs:
        raw = j.get("created_at")
        if not raw:
            continue
        try:
            d = datetime.fromisoformat(raw).date()
        except ValueError:
            continue
        per_day[d] += 1
    activity = [{"date": d.isoformat(), "count": per_day.get(d, 0)} for d in days]

    success_rate = round(100 * len(completed) / total, 1) if total else None

    return {
        "total": total,
        "completed": len(completed),
        "failed": len(failed),
        "in_progress": in_progress,
        "success_rate": success_rate,
        "by_kind": {"video": by_kind.get("video", 0), "image": by_kind.get("image", 0), "audio": by_kind.get("audio", 0)},
        "by_category": [{"category": c, "count": n} for c, n in by_category.most_common(10)],
        "total_output_seconds": round(total_output_seconds, 1),
        "estimated_editing_minutes_saved": round((total_output_seconds / 60.0) * EDIT_MINUTES_PER_OUTPUT_MINUTE, 1),
        "activity_last_14_days": activity,
    }
