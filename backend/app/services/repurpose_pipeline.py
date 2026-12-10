"""
Long-video -> Shorts repurposing pipeline.

One source video is transcribed ONCE (the expensive step), engaging
moments are scored/selected, and each selection is rendered as its own
independent job (so the existing job-store + JobTracker UI just works,
unmodified, for repurposed shorts too).
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from ..config import JOBS_DIR, Settings
from ..db import job_store
from ..models import AspectRatio
from . import transcription
from .captions import GlobalWord, build_ass
from .engagement_scoring import ShortCandidate, select_shorts
from .renderer import (
    assemble_final,
    cut_and_reframe,
    cut_audio,
    extract_thumbnail,
    generate_ambient_bed,
    pick_music_track,
    resolve_music_style,
)

logger = logging.getLogger("app.repurpose_pipeline")


class RepurposeError(RuntimeError):
    pass


async def run_repurpose_batch(job_ids: list[str], source_path: Path, req: dict, settings: Settings) -> None:
    for jid in job_ids:
        job_store.update(jid, status="analyzing", progress=3, message="Waiting for source analysis...")

    try:
        for jid in job_ids:
            job_store.update(jid, progress=8, message="Transcribing source video (first run downloads the speech model)...")
        transcript = await asyncio.to_thread(transcription.transcribe, source_path)

        for jid in job_ids:
            job_store.update(jid, progress=35, message="Scanning transcript for the most engaging moments...")
        candidates = await select_shorts(
            transcript, source_path,
            num_shorts=len(job_ids),
            min_duration=req["min_duration"],
            max_duration=req["max_duration"],
            settings=settings,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Repurpose analysis failed for source %s", source_path)
        for jid in job_ids:
            job_store.update(jid, status="failed", message="Failed", error=f"Analysis failed: {exc}")
        return

    if len(candidates) < len(job_ids):
        short_by = len(job_ids) - len(candidates)
        for jid in job_ids[-short_by:]:
            job_store.update(
                jid, status="failed", progress=0, message="Failed",
                error="Source video is too short (or too uniform) to extract this many distinct clips. "
                      "Try fewer shorts or a lower minimum duration.",
            )
        job_ids = job_ids[: len(candidates)]

    for jid, candidate in zip(job_ids, candidates):
        try:
            await _render_short(jid, source_path, candidate, req, settings)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Rendering repurposed short %s failed", jid)
            job_store.update(jid, status="failed", message="Failed", error=str(exc))


async def _render_short(job_id: str, source_path: Path, candidate: ShortCandidate, req: dict, settings: Settings) -> None:
    work_dir = JOBS_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)
    aspect_ratio = AspectRatio(req["aspect_ratio"])
    duration = candidate.duration

    job_store.update(
        job_id, status="rendering", progress=55, message="Cutting and reframing clip...",
        script=candidate.text, duration_seconds=round(duration, 2),
        segments=[{"narration": candidate.text, "visual_query": "(source footage)", "visual_type": "source", "duration": round(duration, 2)}],
    )

    visual_path = work_dir / "clip_visual.mp4"
    await asyncio.to_thread(cut_and_reframe, source_path, candidate.start, duration, aspect_ratio, visual_path)

    voice_path = work_dir / "clip_voice.wav"
    await asyncio.to_thread(cut_audio, source_path, candidate.start, duration, voice_path)

    ass_path = None
    if req.get("captions", True):
        job_store.update(job_id, progress=72, message="Building synced captions...")
        words: list[GlobalWord] = []
        # Re-transcribing just this window is unnecessary -- we already have its words from
        # the full transcript -- but re-slicing the original candidate's source segments
        # across a job boundary is more plumbing than it's worth, so we transcribe the
        # (short) trimmed clip directly: fast, and guarantees perfectly local timing.
        clip_transcript = await asyncio.to_thread(transcription.transcribe, voice_path)
        for scene_idx, seg in enumerate(clip_transcript.segments):
            for w in seg.words:
                words.append(GlobalWord(word=w.word, start=w.start, end=w.end, scene_index=scene_idx))
        if words:
            ass_path = build_ass(words, aspect_ratio, work_dir / "captions.ass")

    music_path = None
    if req.get("music", False):
        from ..config import STORAGE_DIR
        music_path = pick_music_track(STORAGE_DIR / "assets" / "music")
        if music_path is None:
            style = resolve_music_style(req.get("music_style", "auto"), "")  # no video_type for a cut short
            music_path = await asyncio.to_thread(generate_ambient_bed, duration, work_dir / "ambient_bed.wav", style)

    job_store.update(job_id, progress=88, message="Final encode...")
    output_path = work_dir / "output.mp4"
    await asyncio.to_thread(
        assemble_final, visual_path, voice_path, duration, output_path,
        ass_path, music_path, settings.USE_GPU_ENCODING,
    )

    thumbnail_path = work_dir / "thumbnail.jpg"
    await asyncio.to_thread(extract_thumbnail, output_path, thumbnail_path, min(1.0, duration / 2))

    job_store.update(
        job_id, status="completed", progress=100, message="Done",
        output_url=f"/media/{job_id}/output.mp4",
        thumbnail_url=f"/media/{job_id}/thumbnail.jpg",
    )
