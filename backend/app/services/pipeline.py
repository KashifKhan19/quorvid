"""
The end-to-end orchestrator: script -> per-scene voice + visuals -> render
each scene -> concat -> captions + music -> final encode.

This is called by the background worker (worker.py), one job at a time (or
up to MAX_CONCURRENT_JOBS in parallel). Progress is written to the job
store after each major step so the frontend can poll and show a live
progress bar with a human-readable status message.
"""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Optional

from ..config import BRAND_KITS_DIR, JOBS_DIR, STORAGE_DIR, Settings
from ..db import brand_kit_store, job_store
from ..models import AspectRatio, ScriptMode
from .captions import GlobalWord, TitleCard, build_ass, build_srt, build_vtt
from .media_sourcing import MediaSourcer, blocked_terms_for
from .renderer import (
    assemble_final,
    concat_audio_clips,
    concat_video_clips,
    concat_video_clips_xfade,
    generate_ambient_bed,
    generate_smart_thumbnail,
    normalize_loudness,
    overlay_watermark,
    pad_audio_to_duration,
    pick_music_track,
    render_scene_clip,
    resolve_edit_template,
    resolve_music_style,
)
from .script_writer import ScriptWriter
from .seo import generate_seo_pack
from .ai_music import AI_MUSIC_STYLE, compose_music
from .tts import STANDARD_VOICE, TTSEngine, align_caption_words, resolve_voice

logger = logging.getLogger("app.pipeline")

SCENE_TAIL_PAD = 0.35
MUSIC_DIR = STORAGE_DIR / "assets" / "music"


class PipelineError(RuntimeError):
    pass


async def _finish_output(
    visual_path: Path, voice_path: Path, total_duration: float, ass_path: Optional[Path],
    music_path: Optional[Path], use_gpu: bool, logo_path: Optional[Path], work_dir: Path, name: str,
) -> Path:
    """assemble_final -> loudness-normalize -> (optional) brand-kit watermark, landing
    at work_dir/{name}.mp4. Shared between the primary render and every extra_aspect_ratios
    variant so both get the same polish pass."""
    mixed_path = work_dir / f"{name}_mixed.mp4"
    await asyncio.to_thread(assemble_final, visual_path, voice_path, total_duration, mixed_path, ass_path, music_path, use_gpu)

    normalized_path = work_dir / f"{name}_normalized.mp4"
    await asyncio.to_thread(normalize_loudness, mixed_path, normalized_path)

    final_path = work_dir / f"{name}.mp4"
    if logo_path is not None:
        await asyncio.to_thread(overlay_watermark, normalized_path, logo_path, final_path)
    else:
        normalized_path.replace(final_path)
    return final_path


async def run_job(job_id: str, settings: Settings) -> None:
    job = job_store.get(job_id)
    if job is None:
        logger.error("run_job called for unknown job %s", job_id)
        return

    req = job["request"]
    work_dir = JOBS_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        aspect_ratio = AspectRatio(req["aspect_ratio"])
        video_type = req["video_type"]

        # ---- 0. Brand Kit (optional) -- fills in any field still left at its default
        # ("auto"/"bold") with this kit's own default, and its logo gets watermarked
        # onto every rendered file (primary + any extra_aspect_ratios variant) further
        # down. Never fails the job if the kit id is stale/missing -- just proceeds
        # unbranded, same fail-open philosophy as every other optional integration here.
        brand_kit = None
        brand_kit_id = req.get("brand_kit_id")
        if brand_kit_id:
            brand_kit = brand_kit_store.get(brand_kit_id)
            if brand_kit is None:
                logger.warning("Job %s referenced unknown brand_kit_id %s -- proceeding unbranded", job_id, brand_kit_id)

        voice_pref = req.get("voice", "auto")
        music_style_pref = req.get("music_style", "auto")
        caption_style = req.get("caption_style") or "bold"
        if brand_kit:
            if voice_pref == "auto" and brand_kit.get("default_voice"):
                voice_pref = brand_kit["default_voice"]
            if music_style_pref == "auto" and brand_kit.get("default_music_style"):
                music_style_pref = brand_kit["default_music_style"]
            if caption_style == "bold" and brand_kit.get("default_caption_style"):
                caption_style = brand_kit["default_caption_style"]

        logo_path = None
        if brand_kit:
            matches = list((BRAND_KITS_DIR / brand_kit["id"]).glob("logo.*")) if (BRAND_KITS_DIR / brand_kit["id"]).exists() else []
            logo_path = matches[0] if matches else None

        extra_aspect_ratios = [
            AspectRatio(v) for v in req.get("extra_aspect_ratios", []) if v != req["aspect_ratio"]
        ]

        edit_template = resolve_edit_template(req.get("template", "classic"))
        using_transitions = edit_template["transition"] is not None

        # ---- 1. Script -------------------------------------------------------
        job_store.update(job_id, status="writing_script", progress=5, message="Writing script...")
        writer = ScriptWriter(settings)
        reference_images = req.get("reference_images", [])
        images_only = req.get("images_only", False)
        if req["mode"] == ScriptMode.SCRIPT.value:
            script = await writer.script_from_user_text(req["script"], reference_images, images_only)
        else:
            script = await writer.write_from_prompt(
                req["prompt"], video_type, req["target_duration_seconds"], reference_images, images_only,
            )

        # Optional spoken version of the script (same scenes, different writing) -- the voice
        # reads it, captions keep the original. Must line up scene-for-scene.
        spoken_texts = [sc.narration for sc in script.scenes]
        if req.get("tts_script"):
            spoken_texts = [p.strip() for p in re.split(r"\n\s*\n", req["tts_script"].strip()) if p.strip()]
            if len(spoken_texts) != len(script.scenes):
                raise ValueError(
                    f"tts_script has {len(spoken_texts)} paragraphs but the script has "
                    f"{len(script.scenes)} scenes -- they must match one-to-one"
                )

        title = req.get("title") or script.title
        job_store.update(
            job_id, script=script.full_text, progress=12,
            message=f"Script ready ({len(script.scenes)} scenes). Generating voice + visuals...",
        )

        # ---- 2. Per-scene voice + visuals + render ----------------------------
        tts = TTSEngine(settings)
        sourcer = MediaSourcer(
            settings,
            blocked_terms=blocked_terms_for(req.get("visual_filter", "none"), req.get("blocked_visual_terms") or []),
        )
        voice = resolve_voice(voice_pref, video_type)
        explicit_voice = voice_pref not in ("", "auto", STANDARD_VOICE)
        narration_style = req.get("narration_style") or "balanced"
        narration_quality = req.get("narration_quality") or "best"

        video_clips: list[Path] = []
        audio_clips: list[Path] = []
        global_words: list[GlobalWord] = []
        title_cards: list[TitleCard] = []
        scene_assets: list[tuple[Path, str]] = []  # (asset.path, asset.type) per scene, reused for extra_aspect_ratios
        scene_durations: list[float] = []
        cumulative_time = 0.0
        scene_summaries = []

        n_scenes = len(script.scenes)
        for i, scene in enumerate(script.scenes):
            pct = 15 + int(55 * (i / max(1, n_scenes)))
            job_store.update(job_id, status="generating_voice", progress=pct,
                              message=f"Scene {i + 1}/{n_scenes}: synthesizing voice...")

            raw_audio_path = work_dir / f"scene_{i:02d}_voice_raw.mp3"
            tts_result = await tts.synthesize(
                spoken_texts[i], voice, raw_audio_path, explicit_voice=explicit_voice, force_free=voice_pref == STANDARD_VOICE,
                narration_style=narration_style, narration_quality=narration_quality,
                previous_text=spoken_texts[i - 1] if i > 0 else None,
                next_text=spoken_texts[i + 1] if i + 1 < n_scenes else None,
            )
            if spoken_texts[i] != scene.narration:
                tts_result.words = align_caption_words(tts_result.words, scene.narration)
            scene_duration = tts_result.duration + SCENE_TAIL_PAD

            job_store.update(job_id, status="sourcing_visuals", progress=pct + 2,
                              message=f"Scene {i + 1}/{n_scenes}: finding visuals for '{scene.visual_query}'...")
            asset = sourcer.resolve_reference_image(scene.reference_image_id) if scene.reference_image_id else None
            if asset is None:
                asset = await sourcer.get_visual_for_scene(
                    scene.visual_query, aspect_ratio.value, req["visual_source"], video_type,
                    illustration_prompt=scene.illustration_prompt,
                )

            job_store.update(job_id, status="rendering", progress=pct + 4,
                              message=f"Scene {i + 1}/{n_scenes}: rendering clip...")
            clip_path = work_dir / f"scene_{i:02d}_clip.mp4"
            await asyncio.to_thread(
                render_scene_clip, asset.path, asset.type, scene_duration, aspect_ratio, clip_path,
                edit_template["transition_duration"] if using_transitions else 0.0, not using_transitions,
                edit_template["zoom_rate"], edit_template["max_zoom"],
            )

            padded_audio_path = work_dir / f"scene_{i:02d}_voice.wav"
            await asyncio.to_thread(pad_audio_to_duration, tts_result.audio_path, scene_duration, padded_audio_path)

            for w in tts_result.words:
                global_words.append(GlobalWord(
                    word=w.word, start=cumulative_time + w.start, end=cumulative_time + w.end, scene_index=i,
                ))
            if scene.on_screen_text:
                title_cards.append(TitleCard(text=scene.on_screen_text, start=cumulative_time, end=cumulative_time + min(2.5, scene_duration)))

            video_clips.append(clip_path)
            audio_clips.append(padded_audio_path)
            scene_assets.append((asset.path, asset.type))
            scene_durations.append(scene_duration)
            scene_summaries.append({
                "narration": scene.narration,
                "visual_query": scene.visual_query,
                "visual_type": asset.type,
                "duration": round(scene_duration, 2),
            })
            cumulative_time += scene_duration

        job_store.update(job_id, segments=scene_summaries, progress=72, message="Assembling final video...")

        # ---- 3. Concat -------------------------------------------------------
        visual_concat_path = work_dir / "visual_concat.mp4"
        voice_concat_path = work_dir / "voice_concat.wav"
        if using_transitions:
            await asyncio.to_thread(
                concat_video_clips_xfade, video_clips, scene_durations,
                edit_template["transition"], edit_template["transition_duration"], visual_concat_path,
            )
        else:
            await asyncio.to_thread(concat_video_clips, video_clips, visual_concat_path, work_dir)
        await asyncio.to_thread(concat_audio_clips, audio_clips, voice_concat_path, work_dir)

        # Brand Kit outro: a closing title card over the last couple seconds rather
        # than a whole separate rendered scene -- reuses the exact same Title ASS
        # style the script's own on-screen-text cards already use.
        if brand_kit and brand_kit.get("outro_text"):
            outro_start = max(0.0, cumulative_time - min(2.5, cumulative_time))
            title_cards.append(TitleCard(text=brand_kit["outro_text"], start=outro_start, end=cumulative_time))

        # ---- 4. Captions -------------------------------------------------------
        ass_path = None
        if req.get("captions", True):
            job_store.update(job_id, progress=78, message="Building synced captions...")
            ass_path = build_ass(global_words, aspect_ratio, work_dir / "captions.ass", title_cards, caption_style)

        subtitle_srt_url = subtitle_vtt_url = None
        if req.get("export_subtitles", True) and global_words:
            await asyncio.to_thread(build_srt, global_words, work_dir / "captions.srt")
            await asyncio.to_thread(build_vtt, global_words, work_dir / "captions.vtt")
            subtitle_srt_url = f"/media/{job_id}/captions.srt"
            subtitle_vtt_url = f"/media/{job_id}/captions.vtt"

        # ---- 5. Music -------------------------------------------------------
        music_path = None
        if req.get("music", True):
            music_path = pick_music_track(MUSIC_DIR)
            if music_path is None and music_style_pref == AI_MUSIC_STYLE:
                job_store.update(job_id, progress=81, message="Composing custom background music...")
                music_path = await compose_music(settings, video_type, cumulative_time, work_dir / "ai_music.mp3")
            if music_path is None:
                style = resolve_music_style(music_style_pref, video_type)
                job_store.update(job_id, progress=81, message=f"Generating {style} background music...")
                music_path = await asyncio.to_thread(
                    generate_ambient_bed, cumulative_time, work_dir / "ambient_bed.wav", style,
                )

        # ---- 6. Final encode (+ loudness normalize + brand-kit watermark) ------------
        job_store.update(job_id, status="rendering", progress=85, message="Final encode...")
        output_path = await _finish_output(
            visual_concat_path, voice_concat_path, cumulative_time, ass_path, music_path,
            settings.USE_GPU_ENCODING, logo_path, work_dir, "output",
        )

        # ---- 7. Extra aspect-ratio variants (same script/voice/music, re-cropped) ----
        variants: dict[str, str] = {}
        if extra_aspect_ratios:
            for extra_ar in extra_aspect_ratios:
                ar_tag = extra_ar.value.replace(":", "x")
                job_store.update(job_id, progress=90, message=f"Rendering {extra_ar.value} variant...")
                variant_clips = []
                for i, (asset_path, asset_type) in enumerate(scene_assets):
                    variant_clip_path = work_dir / f"scene_{i:02d}_clip_{ar_tag}.mp4"
                    await asyncio.to_thread(
                        render_scene_clip, asset_path, asset_type, scene_durations[i], extra_ar, variant_clip_path,
                        edit_template["transition_duration"] if using_transitions else 0.0, not using_transitions,
                        edit_template["zoom_rate"], edit_template["max_zoom"],
                    )
                    variant_clips.append(variant_clip_path)
                variant_visual_path = work_dir / f"visual_concat_{ar_tag}.mp4"
                if using_transitions:
                    await asyncio.to_thread(
                        concat_video_clips_xfade, variant_clips, scene_durations,
                        edit_template["transition"], edit_template["transition_duration"], variant_visual_path,
                    )
                else:
                    await asyncio.to_thread(concat_video_clips, variant_clips, variant_visual_path, work_dir)

                variant_ass_path = None
                if req.get("captions", True):
                    variant_ass_path = build_ass(global_words, extra_ar, work_dir / f"captions_{ar_tag}.ass", title_cards, caption_style)

                variant_output_path = await _finish_output(
                    variant_visual_path, voice_concat_path, cumulative_time, variant_ass_path, music_path,
                    settings.USE_GPU_ENCODING, logo_path, work_dir, f"output_{ar_tag}",
                )
                variants[extra_ar.value] = f"/media/{job_id}/{variant_output_path.name}"

        thumbnail_path = work_dir / "thumbnail.jpg"

        # ---- 8. SEO pack (title/description/hashtags) -------------------------------
        seo = None
        if req.get("generate_seo", True):
            job_store.update(job_id, progress=96, message="Writing title/description/hashtags...")
            seo = await generate_seo_pack(script.full_text, title, video_type, settings)

        await asyncio.to_thread(
            generate_smart_thumbnail, output_path, cumulative_time, thumbnail_path, work_dir,
            seo["titles"][0] if seo and seo.get("titles") else None,
        )

        job_store.update(
            job_id, status="completed", progress=100,
            message="Done", title=title,
            output_url=f"/media/{job_id}/output.mp4",
            thumbnail_url=f"/media/{job_id}/thumbnail.jpg",
            duration_seconds=round(cumulative_time, 2),
            variants=variants or None,
            seo=seo,
            subtitle_srt_url=subtitle_srt_url,
            subtitle_vtt_url=subtitle_vtt_url,
        )
        logger.info("Job %s completed: %.1fs, %d scenes, %d variant(s)", job_id, cumulative_time, n_scenes, len(variants))

    except Exception as exc:  # noqa: BLE001
        logger.exception("Job %s failed", job_id)
        job_store.update(job_id, status="failed", message="Failed", error=str(exc))
