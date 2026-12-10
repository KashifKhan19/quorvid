"""
Video translation/dubbing pipeline. Two entry points, sharing the same
core idea -- translate the narration, re-voice it, retime the visuals to
the new speech length rather than re-sourcing them, rebuild captions:

  - run_translation_job: source is one of THIS app's own completed videos.
    Reuses its exact per-scene narration text and per-scene clip files
    (kept on disk) -- no re-transcription needed, faster and more accurate.
  - run_translation_from_upload: source is any arbitrary uploaded video.
    Transcribed with faster-whisper first (the same engine the Shorts-
    repurposing feature uses); each transcribed segment is then treated
    the same way a scene is in the other path.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from ..config import JOBS_DIR, STORAGE_DIR, Settings
from ..db import job_store
from ..models import AspectRatio
from . import transcription
from .captions import GlobalWord, build_ass
from .renderer import (
    assemble_final,
    concat_audio_clips,
    concat_video_clips,
    cut_and_reframe,
    extract_thumbnail,
    generate_ambient_bed,
    pad_audio_to_duration,
    pick_music_track,
    resolve_music_style,
    retime_clip,
)
from .translation import TranslationError, pick_voice_for_language, translate_lines
from .tts import TTSEngine

logger = logging.getLogger("app.translation_pipeline")

SCENE_TAIL_PAD = 0.35
MUSIC_DIR = STORAGE_DIR / "assets" / "music"


async def run_translation_job(
    job_id: str, source_job_id: str, target_language_code: str, target_language_name: str,
    voice_pref: str, music_pref: bool, settings: Settings, music_style: str = "auto",
) -> None:
    job_store.update(job_id, status="translating", progress=5, message="Loading source video...")

    source = job_store.get(source_job_id)
    if source is None or source.get("status") != "completed":
        job_store.update(job_id, status="failed", message="Failed",
                          error="source_job_id does not refer to a completed video in this app.")
        return

    segments = source.get("segments") or []
    if not segments:
        job_store.update(job_id, status="failed", message="Failed",
                          error="Source video has no per-scene data to translate (too old, or never had any).")
        return

    source_work_dir = JOBS_DIR / source_job_id
    clip_paths = [source_work_dir / f"scene_{i:02d}_clip.mp4" for i in range(len(segments))]
    missing = [p.name for p in clip_paths if not p.exists()]
    if missing:
        job_store.update(job_id, status="failed", message="Failed",
                          error=f"Source scene files are missing on disk ({len(missing)}/{len(segments)}) -- can't translate.")
        return

    aspect_ratio = AspectRatio(source["request"]["aspect_ratio"])
    captions_enabled = source["request"].get("captions", True)

    try:
        job_store.update(job_id, progress=10, message=f"Translating {len(segments)} lines to {target_language_name}...")
        narrations = [s["narration"] for s in segments]
        translated_lines = await translate_lines(narrations, target_language_name, settings)

        job_store.update(job_id, progress=18, message="Selecting a voice...")
        voice = await pick_voice_for_language(target_language_code, voice_pref)
    except TranslationError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("Translation setup failed for job %s", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=f"Translation setup failed: {exc}")
        return

    work_dir = JOBS_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)
    tts = TTSEngine(settings)

    video_clips, audio_clips, global_words = [], [], []
    translated_narrations = []
    cumulative_time = 0.0
    n = len(segments)

    try:
        for i, (seg, text) in enumerate(zip(segments, translated_lines)):
            pct = 22 + int(58 * (i / max(1, n)))
            job_store.update(job_id, status="generating_voice", progress=pct,
                              message=f"Scene {i + 1}/{n}: synthesizing {target_language_name} voice...")

            raw_audio_path = work_dir / f"scene_{i:02d}_voice_raw.mp3"
            tts_result = await tts.synthesize(text, voice, raw_audio_path, explicit_voice=voice_pref not in ('', 'auto', 'standard'), force_free=voice_pref == 'standard')
            scene_duration = tts_result.duration + SCENE_TAIL_PAD

            job_store.update(job_id, status="rendering", progress=pct + 2,
                              message=f"Scene {i + 1}/{n}: retiming visuals to match...")
            retimed_clip_path = work_dir / f"scene_{i:02d}_clip.mp4"
            await asyncio.to_thread(retime_clip, clip_paths[i], scene_duration, retimed_clip_path)

            padded_audio_path = work_dir / f"scene_{i:02d}_voice.wav"
            await asyncio.to_thread(pad_audio_to_duration, tts_result.audio_path, scene_duration, padded_audio_path)

            for w in tts_result.words:
                global_words.append(GlobalWord(
                    word=w.word, start=cumulative_time + w.start, end=cumulative_time + w.end, scene_index=i,
                ))

            video_clips.append(retimed_clip_path)
            audio_clips.append(padded_audio_path)
            translated_narrations.append(text)
            cumulative_time += scene_duration

        job_store.update(
            job_id, progress=82, message="Assembling final video...",
            script="\n\n".join(translated_narrations),
            segments=[
                {"narration": t, "visual_query": seg.get("visual_query", ""), "visual_type": seg.get("visual_type", "")}
                for t, seg in zip(translated_narrations, segments)
            ],
        )

        visual_concat_path = work_dir / "visual_concat.mp4"
        voice_concat_path = work_dir / "voice_concat.wav"
        await asyncio.to_thread(concat_video_clips, video_clips, visual_concat_path, work_dir)
        await asyncio.to_thread(concat_audio_clips, audio_clips, voice_concat_path, work_dir)

        ass_path = None
        if captions_enabled:
            job_store.update(job_id, progress=88, message="Building synced captions...")
            ass_path = build_ass(global_words, aspect_ratio, work_dir / "captions.ass")

        music_path = None
        if music_pref:
            music_path = pick_music_track(MUSIC_DIR)
            if music_path is None:
                style = resolve_music_style(music_style, source["request"].get("video_type", ""))
                job_store.update(job_id, progress=90, message=f"Generating {style} background music...")
                music_path = await asyncio.to_thread(
                    generate_ambient_bed, cumulative_time, work_dir / "ambient_bed.wav", style,
                )

        job_store.update(job_id, status="rendering", progress=92, message="Final encode...")
        output_path = work_dir / "output.mp4"
        await asyncio.to_thread(
            assemble_final, visual_concat_path, voice_concat_path, cumulative_time, output_path,
            ass_path, music_path, settings.USE_GPU_ENCODING,
        )

        thumbnail_path = work_dir / "thumbnail.jpg"
        await asyncio.to_thread(extract_thumbnail, output_path, thumbnail_path, min(1.0, cumulative_time / 2))

        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media/{job_id}/output.mp4",
            thumbnail_url=f"/media/{job_id}/thumbnail.jpg",
            duration_seconds=round(cumulative_time, 2),
        )
        logger.info("Translation job %s completed: %s -> %s, %.1fs", job_id, source_job_id, target_language_code, cumulative_time)

    except Exception as exc:  # noqa: BLE001
        logger.exception("Translation job %s failed", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))


async def run_translation_from_upload(
    job_id: str, source_path: Path, target_language_code: str, target_language_name: str,
    voice_pref: str, aspect_ratio: AspectRatio, captions_enabled: bool, music_pref: bool, settings: Settings,
    music_style: str = "auto",
) -> None:
    job_store.update(job_id, status="translating", progress=5, message="Transcribing source video...")

    try:
        transcript = await asyncio.to_thread(transcription.transcribe, source_path)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Transcription failed for translation job %s", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=f"Transcription failed: {exc}")
        return

    segments = transcript.segments
    if not segments:
        job_store.update(job_id, status="failed", message="Failed",
                          error="No speech detected in the uploaded video -- nothing to translate.")
        return

    try:
        job_store.update(job_id, progress=20, message=f"Translating {len(segments)} lines to {target_language_name}...")
        translated_lines = await translate_lines([s.text for s in segments], target_language_name, settings)

        job_store.update(job_id, progress=26, message="Selecting a voice...")
        voice = await pick_voice_for_language(target_language_code, voice_pref)
    except TranslationError as exc:
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("Translation setup failed for job %s", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=f"Translation setup failed: {exc}")
        return

    work_dir = JOBS_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)
    tts = TTSEngine(settings)

    video_clips, audio_clips, global_words = [], [], []
    translated_narrations = []
    cumulative_time = 0.0
    n = len(segments)

    try:
        for i, (seg, text) in enumerate(zip(segments, translated_lines)):
            pct = 28 + int(52 * (i / max(1, n)))
            job_store.update(job_id, status="rendering", progress=pct,
                              message=f"Scene {i + 1}/{n}: cutting original footage for this line...")
            original_duration = max(0.3, seg.end - seg.start)
            raw_clip_path = work_dir / f"scene_{i:02d}_raw.mp4"
            await asyncio.to_thread(cut_and_reframe, source_path, seg.start, original_duration, aspect_ratio, raw_clip_path)

            job_store.update(job_id, status="generating_voice", progress=pct + 2,
                              message=f"Scene {i + 1}/{n}: synthesizing {target_language_name} voice...")
            raw_audio_path = work_dir / f"scene_{i:02d}_voice_raw.mp3"
            tts_result = await tts.synthesize(text, voice, raw_audio_path, explicit_voice=voice_pref not in ('', 'auto', 'standard'), force_free=voice_pref == 'standard')
            scene_duration = tts_result.duration + SCENE_TAIL_PAD

            retimed_clip_path = work_dir / f"scene_{i:02d}_clip.mp4"
            await asyncio.to_thread(retime_clip, raw_clip_path, scene_duration, retimed_clip_path)

            padded_audio_path = work_dir / f"scene_{i:02d}_voice.wav"
            await asyncio.to_thread(pad_audio_to_duration, tts_result.audio_path, scene_duration, padded_audio_path)

            for w in tts_result.words:
                global_words.append(GlobalWord(
                    word=w.word, start=cumulative_time + w.start, end=cumulative_time + w.end, scene_index=i,
                ))

            video_clips.append(retimed_clip_path)
            audio_clips.append(padded_audio_path)
            translated_narrations.append(text)
            cumulative_time += scene_duration

        job_store.update(
            job_id, progress=84, message="Assembling final video...",
            script="\n\n".join(translated_narrations),
            segments=[{"narration": t, "visual_query": "(source footage)", "visual_type": "source"} for t in translated_narrations],
        )

        visual_concat_path = work_dir / "visual_concat.mp4"
        voice_concat_path = work_dir / "voice_concat.wav"
        await asyncio.to_thread(concat_video_clips, video_clips, visual_concat_path, work_dir)
        await asyncio.to_thread(concat_audio_clips, audio_clips, voice_concat_path, work_dir)

        ass_path = None
        if captions_enabled:
            job_store.update(job_id, progress=89, message="Building synced captions...")
            ass_path = build_ass(global_words, aspect_ratio, work_dir / "captions.ass")

        music_path = None
        if music_pref:
            music_path = pick_music_track(MUSIC_DIR)
            if music_path is None:
                style = resolve_music_style(music_style, "")  # arbitrary upload has no video_type to match
                job_store.update(job_id, progress=91, message=f"Generating {style} background music...")
                music_path = await asyncio.to_thread(
                    generate_ambient_bed, cumulative_time, work_dir / "ambient_bed.wav", style,
                )

        job_store.update(job_id, status="rendering", progress=93, message="Final encode...")
        output_path = work_dir / "output.mp4"
        await asyncio.to_thread(
            assemble_final, visual_concat_path, voice_concat_path, cumulative_time, output_path,
            ass_path, music_path, settings.USE_GPU_ENCODING,
        )

        thumbnail_path = work_dir / "thumbnail.jpg"
        await asyncio.to_thread(extract_thumbnail, output_path, thumbnail_path, min(1.0, cumulative_time / 2))

        job_store.update(
            job_id, status="completed", progress=100, message="Done",
            output_url=f"/media/{job_id}/output.mp4",
            thumbnail_url=f"/media/{job_id}/thumbnail.jpg",
            duration_seconds=round(cumulative_time, 2),
        )
        logger.info("Upload translation job %s completed: %s, %.1fs", job_id, target_language_code, cumulative_time)

    except Exception as exc:  # noqa: BLE001
        logger.exception("Upload translation job %s failed", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
