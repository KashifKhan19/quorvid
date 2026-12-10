"""
The CapCut-style "template" feature: your own photos dropped straight into a
template's transitions/timing/music -- no AI script, no narration, pure
editing. Deliberately mirrors run_job's shape (same job_store status/progress
protocol, same JobTracker UI works unmodified) but skips script writing, TTS,
and stock/AI visual sourcing entirely -- every clip comes from an uploaded
reference image.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from ..config import BRAND_KITS_DIR, JOBS_DIR, STORAGE_DIR, Settings
from ..db import brand_kit_store, job_store
from ..models import AspectRatio
from .captions import TitleCard, build_ass
from .media_sourcing import MediaSourcer
from .pipeline import _finish_output
from .renderer import (
    concat_audio_clips,
    concat_video_clips,
    concat_video_clips_xfade,
    generate_ambient_bed,
    generate_silence,
    generate_smart_thumbnail,
    pick_music_track,
    render_scene_clip,
    resolve_edit_template,
    resolve_music_style,
)

logger = logging.getLogger("app.slideshow_pipeline")

MUSIC_DIR = STORAGE_DIR / "assets" / "music"


async def run_slideshow_job(job_id: str, settings: Settings) -> None:
    job = job_store.get(job_id)
    if job is None:
        logger.error("run_slideshow_job called for unknown job %s", job_id)
        return

    req = job["request"]
    work_dir = JOBS_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        aspect_ratio = AspectRatio(req["aspect_ratio"])
        items = req["items"]
        n = len(items)

        brand_kit = None
        brand_kit_id = req.get("brand_kit_id")
        if brand_kit_id:
            brand_kit = brand_kit_store.get(brand_kit_id)
            if brand_kit is None:
                logger.warning("Slideshow job %s referenced unknown brand_kit_id %s -- proceeding unbranded", job_id, brand_kit_id)

        music_style_pref = req.get("music_style", "auto")
        caption_style = req.get("caption_style") or "bold"
        if brand_kit:
            if music_style_pref == "auto" and brand_kit.get("default_music_style"):
                music_style_pref = brand_kit["default_music_style"]
            if caption_style == "bold" and brand_kit.get("default_caption_style"):
                caption_style = brand_kit["default_caption_style"]
        logo_path = None
        if brand_kit:
            kit_dir = BRAND_KITS_DIR / brand_kit["id"]
            matches = list(kit_dir.glob("logo.*")) if kit_dir.exists() else []
            logo_path = matches[0] if matches else None

        edit_template = resolve_edit_template(req.get("template", "smooth"))
        using_transitions = edit_template["transition"] is not None
        slide_duration = edit_template.get("slide_duration", 2.5)
        t = edit_template["transition_duration"] if using_transitions else 0.0

        job_store.update(job_id, status="sourcing_visuals", progress=8, message=f"Loading {n} photo(s)...")
        sourcer = MediaSourcer(settings)

        video_clips: list[Path] = []
        scene_durations: list[float] = []
        title_cards: list[TitleCard] = []
        cumulative_time = 0.0

        for i, item in enumerate(items):
            pct = 10 + int(70 * (i / max(1, n)))
            job_store.update(job_id, status="rendering", progress=pct, message=f"Slide {i + 1}/{n}: rendering...")

            asset = sourcer.resolve_reference_image(item["asset_id"])
            if asset is None:
                raise RuntimeError(f"Slide {i + 1}: uploaded image not found (asset_id={item['asset_id']!r}) -- it may have been deleted.")

            clip_path = work_dir / f"slide_{i:02d}_clip.mp4"
            await asyncio.to_thread(
                render_scene_clip, asset.path, asset.type, slide_duration, aspect_ratio, clip_path,
                t, not using_transitions, edit_template["zoom_rate"], edit_template["max_zoom"],
            )
            video_clips.append(clip_path)
            scene_durations.append(slide_duration)

            caption_text = (item.get("caption") or "").strip()
            if caption_text:
                title_cards.append(TitleCard(text=caption_text, start=cumulative_time, end=cumulative_time + slide_duration))
            cumulative_time += slide_duration

        job_store.update(job_id, progress=80, message="Assembling slideshow...")
        visual_concat_path = work_dir / "visual_concat.mp4"
        if using_transitions:
            await asyncio.to_thread(
                concat_video_clips_xfade, video_clips, scene_durations,
                edit_template["transition"], t, visual_concat_path,
            )
        else:
            await asyncio.to_thread(concat_video_clips, video_clips, visual_concat_path, work_dir)

        # No narration -- a silent track stands in for assemble_final's required voice input.
        silence_path = work_dir / "silence.wav"
        await asyncio.to_thread(generate_silence, cumulative_time, silence_path)

        ass_path = None
        if req.get("captions", True) and title_cards:
            ass_path = build_ass([], aspect_ratio, work_dir / "captions.ass", title_cards, caption_style)

        music_path = None
        if req.get("music", True):
            music_path = pick_music_track(MUSIC_DIR)
            if music_path is None:
                style = resolve_music_style(music_style_pref, "")  # no video_type for a photo slideshow
                job_store.update(job_id, progress=85, message=f"Generating {style} background music...")
                music_path = await asyncio.to_thread(generate_ambient_bed, cumulative_time, work_dir / "ambient_bed.wav", style)

        job_store.update(job_id, status="rendering", progress=88, message="Final encode...")
        output_path = await _finish_output(
            visual_concat_path, silence_path, cumulative_time, ass_path, music_path,
            settings.USE_GPU_ENCODING, logo_path, work_dir, "output",
        )

        thumbnail_path = work_dir / "thumbnail.jpg"
        # No headline overlay here, unlike the narrated pipeline: a slideshow's own
        # per-slide captions already use the TOP-anchored Title ASS style (build_ass was
        # called with only title_cards, no karaoke words, so every caption on screen is
        # that style) -- overlaying a second headline in the same top area produced a
        # genuinely broken-looking collision on a real render (confirmed visually: the
        # SEO/title headline and a slide's own caption text overlapping into an
        # unreadable mess, the same class of bug the narrated pipeline's thumbnail hit
        # with bottom-anchored captions, just the other edge of the frame here).
        await asyncio.to_thread(generate_smart_thumbnail, output_path, cumulative_time, thumbnail_path, work_dir, None)

        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media/{job_id}/output.mp4",
            thumbnail_url=f"/media/{job_id}/thumbnail.jpg",
            duration_seconds=round(cumulative_time, 2),
            segments=[{"narration": (it.get("caption") or ""), "visual_query": "(your photo)", "visual_type": "reference", "duration": round(slide_duration, 2)} for it in items],
        )
        logger.info("Slideshow job %s completed: %.1fs, %d slides", job_id, cumulative_time, n)

    except Exception as exc:  # noqa: BLE001
        logger.exception("Slideshow job %s failed", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
