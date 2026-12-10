"""
ffmpeg orchestration -- the actual video assembly engine.

Strategy (two-pass, chosen for reliability/debuggability over one giant
filter graph):
  Pass A: render every scene to its own silent clip at the target
          resolution/duration (Ken-Burns pan/zoom for images, crop+trim
          for stock video), each with a small in/out fade.
  Pass B: concat all clips (stream-copy, cheap -- they already share
          codec/resolution/fps), concat the matching padded voice tracks,
          then do ONE final encode that burns in captions and mixes music.
"""

from __future__ import annotations

import json
import logging
import random
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from ..models import AspectRatio, ASPECT_RATIO_DIMENSIONS
from .smart_crop import build_tracked_crop_exprs, compute_crop_offset, detect_primary_face_center, sample_face_track

logger = logging.getLogger("app.renderer")

FPS = 30
SCENE_FADE = 0.25  # seconds, in/out fade per scene clip
KEN_BURNS_ZOOM_RATE = 0.0012
KEN_BURNS_MAX_ZOOM = 1.5


class FFmpegError(RuntimeError):
    pass


def _run(args: list[str]) -> None:
    logger.debug("ffmpeg: %s", " ".join(args))
    # encoding="utf-8" is NOT optional here: without it, subprocess.run falls back to
    # locale.getpreferredencoding(False) to decode ffmpeg's stdout/stderr bytes, which on
    # Windows is commonly cp1252, not UTF-8. ffmpeg emits UTF-8 (e.g. echoing text read out
    # of our own UTF-8-written .ass caption files into a filter-graph error, or a non-ASCII
    # file path in a warning). Confirmed root cause of a real, intermittent mojibake bug:
    # cp1252-decoding those UTF-8 bytes turns a single character like U+2011 (NON-BREAKING
    # HYPHEN, encoded as bytes E2 80 91) into the 3-character garbage "â€‑" -- byte-identical
    # to a title that was seen corrupted downstream. errors="replace" keeps a genuinely
    # non-UTF-8 stray byte (should not happen, but ffmpeg can echo raw OS paths) from turning
    # into a hard crash instead of just a slightly-lossy error message.
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise FFmpegError(proc.stderr[-4000:] or proc.stdout[-4000:])


# Container types that are really "playlists": they tell ffmpeg to go and open other files or web addresses, which
# would let an uploaded file read things off this server or call internal addresses. Never legitimate for an upload.
_BLOCKED_CONTAINERS = {"hls", "applehttp", "concat", "sdp", "rtp", "rtsp", "dash", "lavfi", "tee"}


def _ffprobe_json(path: Path) -> dict:
    # file/pipe only: even while merely probing, a crafted file must not be able to fetch web addresses.
    args = ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise FFmpegError(proc.stderr)
    data = json.loads(proc.stdout)
    names = set(str(data.get("format", {}).get("format_name", "")).split(","))
    if names & _BLOCKED_CONTAINERS:
        raise FFmpegError("This isn't a normal video or audio file.")
    return data


def probe_dimensions(path: Path) -> tuple[int, int]:
    data = _ffprobe_json(path)
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            return int(stream["width"]), int(stream["height"])
    # image-only files (some tools report as video stream too, but just in case)
    raise FFmpegError(f"No video/image stream found in {path}")


def probe_duration(path: Path) -> float:
    data = _ffprobe_json(path)
    fmt = data.get("format", {})
    if "duration" in fmt:
        return float(fmt["duration"])
    for stream in data.get("streams", []):
        if "duration" in stream:
            return float(stream["duration"])
    return 0.0


def _escape_filter_path(path: Path) -> str:
    """Escapes a filesystem path for safe use inside an ffmpeg filter string
    (e.g. ass=..., subtitles=...) -- colons and backslashes need escaping,
    which matters especially for Windows drive-letter paths."""
    s = str(path).replace("\\", "/")
    s = s.replace(":", "\\:")
    return s


def _is_image(asset_type: str) -> bool:
    return asset_type in ("image", "generated", "reference")


def _extract_frame(video_path: Path, at_seconds: float, out_path: Path) -> Optional[Path]:
    """Grabs a single representative frame for face detection. Best-effort --
    returns None on any failure rather than raising, since smart-crop is a
    quality nicety, not something that should ever be able to break a render."""
    try:
        args = ["ffmpeg", "-y", "-ss", f"{max(0, at_seconds):.3f}", "-i", str(video_path), "-frames:v", "1", str(out_path)]
        _run(args)
        return out_path if out_path.exists() else None
    except FFmpegError:
        return None


def _smart_crop_xy(
    face_source_path: Optional[Path], source_w: int, source_h: int, scaled_w: int, scaled_h: int, target_w: int, target_h: int,
) -> tuple[int, int]:
    """Single-frame version: ties face detection + offset math together with a safe
    fallback to plain centering baked in at every failure point. Used for still images
    (nothing to track across a single frame) and as the last-resort fallback for video
    when full tracking (_smart_crop_track_exprs below) finds no face anywhere."""
    face_center = detect_primary_face_center(face_source_path) if face_source_path else None
    return compute_crop_offset(face_center, source_w, source_h, scaled_w, scaled_h, target_w, target_h)


def _smart_crop_track_exprs(
    video_path: Path, offset: float, duration: float,
    source_w: int, source_h: int, scaled_w: int, scaled_h: int, target_w: int, target_h: int,
) -> tuple[str, str]:
    """Video version: samples several frames across the clip and, if a face is found in
    any of them, returns ffmpeg crop x/y expressions that pan smoothly to follow it over
    the clip's duration -- instead of one fixed window computed from a single sampled
    frame, which was correct for a static subject (an interview, a talking-head clip) but
    let someone who moves mid-clip drift out of a narrow vertical/square crop. Falls back
    to the original single-frame static crop if no face is detected in ANY sample (still
    face-aware, just not tracked) -- this must never be able to break a render."""
    n_samples = max(4, min(12, round(duration)))
    try:
        track = sample_face_track(video_path, offset, duration, n_samples)
        exprs = build_tracked_crop_exprs(track, source_w, source_h, scaled_w, scaled_h, target_w, target_h)
        if exprs:
            return exprs
    except Exception:
        logger.warning("Face tracking failed, falling back to single-frame crop", exc_info=True)

    sample_frame = _extract_frame(video_path, offset + min(0.5, duration / 4), video_path.with_suffix(".sample.jpg"))
    crop_x, crop_y = _smart_crop_xy(sample_frame, source_w, source_h, scaled_w, scaled_h, target_w, target_h)
    if sample_frame:
        sample_frame.unlink(missing_ok=True)
    return str(crop_x), str(crop_y)


def render_scene_clip(
    asset_path: Path,
    asset_type: str,
    duration: float,
    aspect_ratio: AspectRatio,
    out_path: Path,
    extra_tail: float = 0.0,
    bake_fades: bool = True,
    zoom_rate: float = KEN_BURNS_ZOOM_RATE,
    max_zoom: float = KEN_BURNS_MAX_ZOOM,
) -> Path:
    """extra_tail/bake_fades exist for the xfade-transition template path (see
    concat_video_clips_xfade): rendering `extra_tail` extra seconds of content past the
    scene's real duration gives an xfade transition "handle" footage to dissolve through
    without shortening the scene's own visible time in the final timeline (the overlap
    is consumed FROM the handle, not from the scene itself -- see that function's own
    docstring for the exact math), and bake_fades=False skips this clip's own fade-to-
    black so it doesn't visually fight with the xfade cross-dissolve sitting on top of it."""
    width, height = ASPECT_RATIO_DIMENSIONS[aspect_ratio]
    duration = max(0.5, duration)
    render_duration = duration + max(0.0, extra_tail)
    fade_out_start = max(0.0, duration - SCENE_FADE)
    fade_part = f",fade=t=in:st=0:d={SCENE_FADE},fade=t=out:st={fade_out_start}:d={SCENE_FADE}" if bake_fades else ""

    if _is_image(asset_type):
        pre_w, pre_h = int(width * 1.3) // 2 * 2, int(height * 1.3) // 2 * 2
        frames = max(1, round(render_duration * FPS))

        src_w, src_h = probe_dimensions(asset_path)
        scale = max(pre_w / src_w, pre_h / src_h)
        scaled_w, scaled_h = round(src_w * scale), round(src_h * scale)
        crop_x, crop_y = _smart_crop_xy(asset_path, src_w, src_h, scaled_w, scaled_h, pre_w, pre_h)

        vf = (
            f"scale={scaled_w}:{scaled_h},"
            f"crop={pre_w}:{pre_h}:{crop_x}:{crop_y},"
            f"zoompan=z='min(zoom+{zoom_rate},{max_zoom})':"
            f"d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={FPS}"
            f"{fade_part}"
        )
        args = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(asset_path),
            "-t", f"{render_duration:.3f}", "-vf", vf,
            "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast",
            "-an", str(out_path),
        ]
        _run(args)
        return out_path

    # video source
    source_duration = probe_duration(asset_path)
    input_args = ["-i", str(asset_path)]
    looped = source_duration < render_duration
    if looped:
        input_args = ["-stream_loop", "-1", "-i", str(asset_path)]
        offset = 0.0
    else:
        max_offset = max(0.0, source_duration - render_duration)
        offset = random.uniform(0, max_offset) if max_offset > 0 else 0.0

    src_w, src_h = probe_dimensions(asset_path)
    scale = max(width / src_w, height / src_h)
    scaled_w, scaled_h = round(src_w * scale), round(src_h * scale)

    if looped:
        # The source repeats every source_duration seconds within the rendered clip, so a
        # pan computed across the full (longer) requested duration wouldn't line up with
        # the actual repeating content -- stick with the original single-frame static crop
        # for this case rather than tracking across a duration the source doesn't span.
        sample_frame = _extract_frame(asset_path, min(0.5, render_duration / 4), out_path.with_suffix(".sample.jpg"))
        crop_x, crop_y = _smart_crop_xy(sample_frame, src_w, src_h, scaled_w, scaled_h, width, height)
        if sample_frame:
            sample_frame.unlink(missing_ok=True)
        crop_x_expr, crop_y_expr = str(crop_x), str(crop_y)
    else:
        crop_x_expr, crop_y_expr = _smart_crop_track_exprs(
            asset_path, offset, render_duration, src_w, src_h, scaled_w, scaled_h, width, height,
        )

    vf = (
        f"scale={scaled_w}:{scaled_h},"
        f"crop=w={width}:h={height}:x='{crop_x_expr}':y='{crop_y_expr}'"
        f"{fade_part}"
    )
    args = [
        "ffmpeg", "-y", "-ss", f"{offset:.3f}", *input_args,
        "-t", f"{render_duration:.3f}", "-vf", vf,
        "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast",
        "-an", str(out_path),
    ]
    _run(args)
    return out_path


def cut_and_reframe(source_path: Path, start: float, duration: float, aspect_ratio: AspectRatio, out_path: Path) -> Path:
    """Trims a window out of a long source video and crops/scales it to fill the target
    aspect ratio, panning the crop to follow the primary detected face across the whole
    clip (e.g. an interview subject who moves) instead of a single fixed window."""
    width, height = ASPECT_RATIO_DIMENSIONS[aspect_ratio]
    fade_out_start = max(0.0, duration - SCENE_FADE)

    src_w, src_h = probe_dimensions(source_path)
    scale = max(width / src_w, height / src_h)
    scaled_w, scaled_h = round(src_w * scale), round(src_h * scale)
    crop_x_expr, crop_y_expr = _smart_crop_track_exprs(
        source_path, start, duration, src_w, src_h, scaled_w, scaled_h, width, height,
    )

    vf = (
        f"scale={scaled_w}:{scaled_h},"
        f"crop=w={width}:h={height}:x='{crop_x_expr}':y='{crop_y_expr}',"
        f"fade=t=in:st=0:d={SCENE_FADE},fade=t=out:st={fade_out_start}:d={SCENE_FADE}"
    )
    args = [
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(source_path),
        "-t", f"{duration:.3f}", "-vf", vf,
        "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast",
        "-an", str(out_path),
    ]
    _run(args)
    return out_path


def cut_audio(source_path: Path, start: float, duration: float, out_path: Path) -> Path:
    args = [
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(source_path),
        "-t", f"{duration:.3f}", "-vn", "-ar", "44100", "-ac", "2", str(out_path),
    ]
    _run(args)
    return out_path


_SILENCE_START_RE = re.compile(r"silence_start:\s*([\d.]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([\d.]+)")


def detect_silence(path: Path, noise_db: float = -30.0, min_duration: float = 0.6) -> list[tuple[float, float]]:
    """Returns [(start, end), ...] silence intervals via ffmpeg's own silencedetect filter
    (no external dependency) -- a stream analysis pass, no output file written."""
    args = ["ffmpeg", "-i", str(path), "-af", f"silencedetect=noise={noise_db}dB:d={min_duration}", "-f", "null", "-"]
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    starts = [float(m) for m in _SILENCE_START_RE.findall(proc.stderr)]
    ends = [float(m) for m in _SILENCE_END_RE.findall(proc.stderr)]
    if len(ends) < len(starts):
        # The source ends while still silent -- silencedetect never prints a matching
        # silence_end for that last stretch, only silence_start. Close it out at the
        # file's own duration rather than dropping that trailing silent range.
        ends.append(probe_duration(path))
    return list(zip(starts, ends))


def trim_silence(
    source_path: Path, out_path: Path,
    noise_db: float = -30.0, min_silence_duration: float = 0.6, padding: float = 0.15, max_segments: int = 60,
) -> tuple[Path, float, float]:
    """Cuts dead air out of an uploaded video -- detects silence gaps, keeps everything
    else (with a little padding kept around each cut so it doesn't feel abrupt), and
    concatenates the remaining segments into one continuous, tighter video. Returns
    (out_path, original_duration, trimmed_duration) so a caller can report how much was
    actually removed. Always safe: any failure, or a source with no meaningful silence to
    cut, copies the file through unchanged rather than risking a broken/garbled output."""
    duration = probe_duration(source_path)
    try:
        silences = [(s, e) for s, e in detect_silence(source_path, noise_db, min_silence_duration) if e > s]
    except Exception:  # noqa: BLE001
        logger.warning("trim_silence: silence detection failed for %s, leaving untrimmed", source_path, exc_info=True)
        silences = []

    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for s, e in silences:
        seg_end = min(duration, s + padding)
        if seg_end - cursor > 0.1:
            keep.append((cursor, seg_end))
        cursor = max(cursor, e - padding)
    if duration - cursor > 0.1:
        keep.append((cursor, duration))

    # Nothing worth cutting (no silence found, or the "trim" would be the whole file
    # anyway) -- or too many segments for one filter_complex to be a sane idea.
    if len(keep) <= 1 or len(keep) > max_segments:
        shutil.copyfile(source_path, out_path)
        return out_path, duration, duration

    filter_parts = []
    concat_inputs = []
    for i, (s, e) in enumerate(keep):
        filter_parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        filter_parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{i}]")
        concat_inputs.append(f"[v{i}][a{i}]")
    filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(keep)}:v=1:a=1[vout][aout]")

    args = [
        "ffmpeg", "-y", "-i", str(source_path),
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]", "-map", "[aout]",
        "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        str(out_path),
    ]
    try:
        _run(args)
    except FFmpegError:
        logger.warning("trim_silence: concat filter failed for %s, leaving untrimmed", source_path, exc_info=True)
        shutil.copyfile(source_path, out_path)
        return out_path, duration, duration

    trimmed_duration = sum(e - s for s, e in keep)
    return out_path, duration, trimmed_duration


def retime_clip(clip_path: Path, new_duration: float, out_path: Path) -> Path:
    """Stretches/compresses an already-rendered silent scene clip to a new duration --
    used for dubbing, where the translated narration is rarely the exact same length as
    the original. Speed change is clamped to a natural range (0.5x-2x); anything the
    clamped speed change can't cover is made up by freezing the last frame rather than
    an unnaturally fast/slow playback."""
    old_duration = probe_duration(clip_path)
    if old_duration <= 0:
        old_duration = new_duration

    factor = max(0.5, min(2.0, new_duration / old_duration))
    stretched_duration = old_duration * factor
    freeze_pad = max(0.0, new_duration - stretched_duration)

    vf = f"setpts={factor:.4f}*PTS"
    if freeze_pad > 0.05:
        vf += f",tpad=stop_mode=clone:stop_duration={freeze_pad:.3f}"

    args = [
        "ffmpeg", "-y", "-i", str(clip_path), "-vf", vf,
        "-t", f"{new_duration:.3f}", "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-an", str(out_path),
    ]
    _run(args)
    return out_path


def pad_audio_to_duration(audio_path: Path, duration: float, out_path: Path) -> Path:
    args = [
        "ffmpeg", "-y", "-i", str(audio_path),
        "-af", "apad", "-t", f"{duration:.3f}",
        "-ar", "44100", "-ac", "2", str(out_path),
    ]
    _run(args)
    return out_path


def transcode_to_h264(in_path: Path, out_path: Path) -> Path:
    """Re-encodes to standard H.264/AAC -- used for SadTalker's raw output, which
    ffmpeg's own VideoWriter produces as MPEG-4 Part 2 (the 'MP4V' fourcc). Real bug
    found and fixed here: that codec's browser <video> support is unreliable (Chrome in
    particular has no native decoder for it), and confirmed live that serving it as-is
    produced a real user-visible symptom -- looked like it was "playing too fast" in the
    browser -- even though the raw file's own container metadata (fps, frame count,
    duration) was fully self-consistent and correct. Every other video this app produces
    already goes through libx264; this just closes the one gap where a file skipped it."""
    args = [
        "ffmpeg", "-y", "-i", str(in_path),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ]
    _run(args)
    return out_path


def convert_audio_to_wav(in_path: Path, out_path: Path) -> Path:
    """Plain container/codec conversion to a standard 16-bit PCM WAV -- used before
    handing narration audio to SadTalker's own loader (librosa), which can read mp3 via
    an ffmpeg-backed fallback decoder but a real WAV sidesteps that dependency chain
    entirely rather than trusting it works in every environment."""
    args = ["ffmpeg", "-y", "-i", str(in_path), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_path)]
    _run(args)
    return out_path


def generate_silence(duration: float, out_path: Path) -> Path:
    """A silent WAV of the given duration -- assemble_final always mixes a "voice" track
    at [1:a], so a narration-free render (the slideshow feature) still needs a track to
    stand in for it rather than every other piece of assemble_final needing a
    voice-is-optional code path."""
    args = [
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=44100",
        "-t", f"{max(0.1, duration):.3f}", str(out_path),
    ]
    _run(args)
    return out_path


def _write_concat_list(paths: list[Path], list_file: Path) -> None:
    lines = [f"file '{str(p).replace(chr(92), '/')}'" for p in paths]
    list_file.write_text("\n".join(lines), encoding="utf-8")


def concat_video_clips(clip_paths: list[Path], out_path: Path, work_dir: Path) -> Path:
    list_file = work_dir / "video_concat_list.txt"
    _write_concat_list(clip_paths, list_file)
    args = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out_path)]
    _run(args)
    return out_path


# Selectable "video templates" (the CapCut-style feature): each controls the transition
# between scenes and the Ken Burns pan/zoom intensity. "classic" reproduces the app's
# original behavior EXACTLY (independent per-clip fade-to-black, cheap stream-copy
# concat) and stays the default -- every other template opts into the more expensive
# xfade cross-dissolve concat path (see concat_video_clips_xfade).
EDIT_TEMPLATES = {
    # slide_duration is only consulted by the Slideshow feature (no narration to derive a
    # duration from) -- ignored by the narrated Create/Batch pipeline, where each scene's
    # length is always the actual voice length.
    "classic": {
        "label": "Classic", "description": "Simple fade-to-black between scenes, gentle Ken Burns pan. The original look.",
        "transition": None, "transition_duration": 0.0, "zoom_rate": KEN_BURNS_ZOOM_RATE, "max_zoom": KEN_BURNS_MAX_ZOOM,
        "slide_duration": 2.5,
    },
    "smooth": {
        "label": "Smooth", "description": "Scenes cross-dissolve into each other instead of dipping to black — calm, professional.",
        "transition": "fade", "transition_duration": 0.5, "zoom_rate": KEN_BURNS_ZOOM_RATE, "max_zoom": KEN_BURNS_MAX_ZOOM,
        "slide_duration": 2.5,
    },
    "fast_cuts": {
        "label": "Fast Cuts", "description": "Snappy hard cuts, minimal zoom — high-energy, listicle/motivational pacing.",
        "transition": "fade", "transition_duration": 0.12, "zoom_rate": KEN_BURNS_ZOOM_RATE * 0.5, "max_zoom": 1.15,
        "slide_duration": 1.3,
    },
    "dynamic": {
        "label": "Dynamic", "description": "A different wipe/slide transition each cut, energetic zoom — trending short-form look.",
        "transition": "cycle", "transition_duration": 0.4, "zoom_rate": KEN_BURNS_ZOOM_RATE * 1.6, "max_zoom": 1.7,
        "slide_duration": 1.8,
    },
    "cinematic": {
        "label": "Cinematic", "description": "Slow, deliberate cross-dissolves and a slower zoom — documentary/history mood.",
        "transition": "fade", "transition_duration": 0.9, "zoom_rate": KEN_BURNS_ZOOM_RATE * 0.6, "max_zoom": 1.3,
        "slide_duration": 3.2,
    },
}
DEFAULT_EDIT_TEMPLATE = "classic"
# Cycled through in order for "dynamic"'s per-cut transition variety (xfade's own named
# transitions -- https://ffmpeg.org/ffmpeg-filters.html#xfade).
_DYNAMIC_TRANSITIONS = ["wipeleft", "slideup", "circleopen", "wiperight", "slideleft", "smoothleft"]


def resolve_edit_template(requested: str) -> dict:
    return EDIT_TEMPLATES.get(requested, EDIT_TEMPLATES[DEFAULT_EDIT_TEMPLATE])


def concat_video_clips_xfade(
    clip_paths: list[Path], scene_durations: list[float], transition: str, transition_duration: float, out_path: Path,
) -> Path:
    """Chains clips with a real xfade cross-dissolve/wipe/slide between each pair instead
    of concat_video_clips' plain back-to-back stream copy. Requires each clip in
    clip_paths to have been rendered with render_scene_clip(..., extra_tail=transition_duration,
    bake_fades=False) -- the extra tail is the "handle" footage the transition dissolves
    through (professional editors call this exact thing "handles": you can't crossfade
    the very last frame of a cut against the very first frame of the next with nothing to
    spare, so each clip is rendered transition_duration seconds longer than its real
    scene duration).

    Duration math (why the final output still lines up with the original scene
    boundaries, so captions/audio built against those boundaries stay in sync): for N
    clips each rendered at (scene_duration_i + t), chaining them with xfade(duration=t) at
    offset_i = cumulative_sum(scene_duration_0..i) reproduces each cut EXACTLY at the
    original boundary (the transition straddles it symmetrically), and the total output
    duration comes out to sum(scene_durations) + t -- ONE extra `t`, not one per
    transition, because each xfade's overlap is drawn from the handle footage, not
    subtracted from either scene's own allotted time. assemble_final's final `-t` already
    trims the output to the exact intended total duration, so that one harmless trailing
    `t` of extra tail (on the last clip, which has nothing after it to transition into)
    is silently dropped."""
    if len(clip_paths) <= 1:
        return concat_video_clips(clip_paths, out_path, out_path.parent)

    if transition == "cycle":
        transitions = [_DYNAMIC_TRANSITIONS[i % len(_DYNAMIC_TRANSITIONS)] for i in range(len(clip_paths) - 1)]
    else:
        transitions = [transition] * (len(clip_paths) - 1)

    inputs = []
    for p in clip_paths:
        inputs += ["-i", str(p)]

    filter_parts = []
    cumulative = 0.0
    prev_label = "0:v"
    for i in range(len(clip_paths) - 1):
        cumulative += scene_durations[i]
        # offset is always the running sum of REAL (non-extended) scene durations through
        # clip i -- worked through by hand in the docstring above: the "handle" tail each
        # clip carries is exactly what lets this be the same clean formula for every
        # transition, first one included, with no special-casing.
        offset = max(0.0, cumulative)
        next_label = f"v{i}"
        filter_parts.append(
            f"[{prev_label}][{i + 1}:v]xfade=transition={transitions[i]}:duration={transition_duration:.3f}:"
            f"offset={offset:.3f}[{next_label}]"
        )
        prev_label = next_label

    args = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", f"[{prev_label}]",
        "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast",
        "-an", str(out_path),
    ]
    _run(args)
    return out_path


def concat_audio_clips(audio_paths: list[Path], out_path: Path, work_dir: Path) -> Path:
    list_file = work_dir / "audio_concat_list.txt"
    _write_concat_list(audio_paths, list_file)
    args = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-ar", "44100", "-ac", "2", str(out_path)]
    _run(args)
    return out_path


# Each style is a genuinely different-sounding procedural composition -- not the same
# chords with a filter tweaked, but a different register, tempo, and progression, so
# picking a style actually changes what plays, not just how "processed" it sounds.
# chords: 4x (root, fifth, octave) triads, one per bar of the loop.
# chord_dur: seconds per chord (tempo -- shorter = faster/livelier).
# tremolo_rate: speed of the rhythmic pulse under each chord (the sense of a "beat").
# lowpass: brightness -- lower cutoff = darker/warmer, higher = brighter/crisper.
# echo: (in_gain, out_gain, delay_ms, decay) -- amount of spaciousness/reverb-like wash.
# volume: final gain going into the mix-in stage (kept in a similar ballpark across
#   styles so the voice/music balance stays consistent regardless of which is picked).
MUSIC_STYLES = {
    "calm": {
        "label": "Calm", "mood": "Soft and unobtrusive -- explainers, history, story",
        "chords": [(110.00, 164.81, 220.00), (98.00, 146.83, 196.00), (130.81, 196.00, 261.63), (87.31, 130.81, 174.61)],
        "chord_dur": 4.5, "tremolo_rate": 1.2, "lowpass": 2000, "echo": (0.6, 0.5, 450, 0.28), "volume": 0.8,
    },
    "upbeat": {
        "label": "Upbeat", "mood": "Bright and energetic -- motivational, listicles",
        "chords": [(130.81, 196.00, 261.63), (196.00, 293.66, 392.00), (110.00, 164.81, 220.00), (174.61, 261.63, 349.23)],
        "chord_dur": 2.0, "tremolo_rate": 2.2, "lowpass": 3000, "echo": (0.4, 0.3, 250, 0.15), "volume": 0.85,
    },
    "dramatic": {
        "label": "Dramatic", "mood": "Dark and tense -- movie/game lore, news, history",
        "chords": [(73.42, 110.00, 146.83), (110.00, 164.81, 220.00), (116.54, 174.61, 233.08), (130.81, 196.00, 261.63)],
        "chord_dur": 5.5, "tremolo_rate": 0.8, "lowpass": 1600, "echo": (0.7, 0.6, 550, 0.35), "volume": 0.75,
    },
    "corporate": {
        "label": "Corporate", "mood": "Clean and neutral -- explainers, news, generic",
        "chords": [(130.81, 196.00, 261.63), (110.00, 164.81, 220.00), (87.31, 130.81, 174.61), (98.00, 146.83, 196.00)],
        "chord_dur": 3.0, "tremolo_rate": 1.8, "lowpass": 2600, "echo": (0.3, 0.2, 200, 0.10), "volume": 0.8,
    },
    "playful": {
        "label": "Playful", "mood": "Bouncy and bright -- cartoons, kids' content",
        "chords": [(196.00, 293.66, 392.00), (293.66, 440.00, 587.33), (164.81, 246.94, 329.63), (261.63, 392.00, 523.25)],
        "chord_dur": 1.75, "tremolo_rate": 3.0, "lowpass": 3800, "echo": (0.3, 0.2, 150, 0.10), "volume": 0.85,
    },
}

# "auto" style pick per video_type -- same spirit as the app's other auto-selections
# (voice, visual angle): a sensible default matching the content's mood, still fully
# overridable by the user.
_AUTO_STYLE_BY_TYPE = {
    "history": "dramatic", "story": "calm", "explainer": "corporate", "motivational": "upbeat",
    "listicle": "upbeat", "news": "corporate", "cartoon": "playful", "movie_explainer": "dramatic",
    "game_lore": "dramatic", "custom": "calm",
}


def resolve_music_style(requested: str, video_type: str) -> str:
    if requested and requested != "auto" and requested in MUSIC_STYLES:
        return requested
    return _AUTO_STYLE_BY_TYPE.get(video_type, "calm")


def _generate_chord_segment(
    root: float, fifth: float, octave: float, duration: float, tremolo_rate: float, out_path: Path,
) -> None:
    """One chord of the progression: a soft detuned triad plus a subtle rhythmic pulse on
    the root an octave down (a slow tremolo, not a drum hit) -- gives the loop a sense of
    tempo/movement rather than reading as a single held drone."""
    d = f"{duration:.3f}"
    args = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency={root}:duration={d}",
        "-f", "lavfi", "-i", f"sine=frequency={fifth}:duration={d}",
        "-f", "lavfi", "-i", f"sine=frequency={octave}:duration={d}",
        "-f", "lavfi", "-i", f"sine=frequency={root / 2}:duration={d}",
        "-filter_complex",
        "[0:a]vibrato=f=0.15:d=0.4[a0];"
        "[1:a]vibrato=f=0.12:d=0.3[a1];"
        "[2:a]vibrato=f=0.18:d=0.25[a2];"
        f"[3:a]tremolo=f={tremolo_rate}:d=0.7,volume=0.5[pulse];"
        "[a0][a1][a2][pulse]amix=inputs=4:duration=longest:weights=1 0.6 0.4 0.5[out]",
        "-map", "[out]", "-ar", "44100", "-ac", "2", str(out_path),
    ]
    _run(args)


def generate_ambient_bed(duration: float, out_path: Path, style: str = "calm") -> Path:
    """Procedural, royalty-free-by-construction background music -- used only when no music
    files are available in storage/assets/music/. Genuinely copyright-free by construction
    (every waveform is synthesized, not sourced from anywhere), which is what makes a
    SELECTABLE library of these safe to offer at all without downloading and license-
    checking external audio files one by one.
    Real bug fixed here, separate from the voice/music MIX-LEVEL bug fixed earlier: an
    earlier version held a single chord as a static pad for the ENTIRE video -- even once
    correctly mixed at an audible level, one sustained drone with no harmonic movement or
    rhythm doesn't read as "music" to a listener. Now cycles through a short progression
    (4 chords with a gentle rhythmic pulse under each, distinct per style -- see
    MUSIC_STYLES) generated once as a loop, then repeated/trimmed to the requested duration
    -- scales to any video length without generating a chord segment per second of video."""
    cfg = MUSIC_STYLES.get(style, MUSIC_STYLES["calm"])
    chord_dur = cfg["chord_dur"]
    cycle_path = out_path.with_suffix(".cycle.wav")
    segment_paths = [out_path.with_suffix(f".seg{i}.wav") for i in range(len(cfg["chords"]))]
    for (root, fifth, octave), seg_path in zip(cfg["chords"], segment_paths):
        _generate_chord_segment(root, fifth, octave, chord_dur, cfg["tremolo_rate"], seg_path)

    list_file = out_path.with_suffix(".conclist.txt")
    _write_concat_list(segment_paths, list_file)
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-ar", "44100", "-ac", "2", str(cycle_path)])
    for p in segment_paths:
        p.unlink(missing_ok=True)
    list_file.unlink(missing_ok=True)

    fade_out_at = max(0.0, duration - 3)
    echo_in, echo_out, echo_delay, echo_decay = cfg["echo"]
    args = [
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(cycle_path),
        "-t", f"{duration:.3f}",
        "-af",
        f"lowpass=f={cfg['lowpass']},aecho={echo_in}:{echo_out}:{echo_delay}:{echo_decay},"
        f"afade=t=in:st=0:d=3,afade=t=out:st={fade_out_at:.3f}:d=3,volume={cfg['volume']}",
        "-ar", "44100", "-ac", "2", str(out_path),
    ]
    _run(args)
    cycle_path.unlink(missing_ok=True)
    return out_path


def pick_music_track(assets_music_dir: Path) -> Optional[Path]:
    if not assets_music_dir.exists():
        return None
    tracks = [p for p in assets_music_dir.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    return random.choice(tracks) if tracks else None


def assemble_final(
    visual_path: Path,
    voice_path: Path,
    total_duration: float,
    out_path: Path,
    ass_path: Optional[Path] = None,
    music_path: Optional[Path] = None,
    use_gpu: bool = False,
) -> Path:
    filters_v = []
    if ass_path is not None:
        filters_v.append(f"ass='{_escape_filter_path(ass_path)}'")
    vf = ",".join(filters_v) if filters_v else None

    inputs = ["-i", str(visual_path), "-i", str(voice_path)]
    if music_path is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music_path)]
        # Real bug here, not just a "make it louder" tweak: amix's `normalize` option
        # defaults to TRUE, which silently rescales every input (including voice) to
        # avoid clipping. Combined with the already-quiet volume=0.10 on the music, this
        # compounded to push music well below the threshold of being audible under
        # narration -- confirmed by measuring a voice-silent gap in a real rendered video:
        # the music-only signal there measured -30.9dB mean while narration elsewhere
        # measured around -21 LUFS integrated, roughly a 10dB bigger gap than intended.
        # (loudnorm was tried as a fix here first, but its single-pass "dynamic" mode
        # measurably misbehaved on this short looped source -- one test came back LOUDER
        # than the voice. Reverted to a plain, verified gain multiplier instead.)
        # Fixed by disabling amix's implicit auto-normalize (normalize=0) so voice stays
        # at its natural level, and re-tuning the music gain (measured empirically across
        # 0.12/0.18/0.25) to land clearly audible under narration (~-23dB mean during
        # gaps vs. voice peaks around -7 to -12dB) without ever overtaking it. alimiter
        # guards against clipping now that amix isn't auto-protecting against it.
        audio_filter = (
            f"[1:a]volume=1.0[voice];"
            f"[2:a]volume=0.15,atrim=0:{total_duration:.3f}[music];"
            f"[voice][music]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"alimiter=limit=0.97[aout]"
        )
    else:
        audio_filter = "[1:a]volume=1.0[aout]"

    filter_complex_parts = [audio_filter]
    map_video = ["-map", "0:v"]
    if vf:
        filter_complex_parts.append(f"[0:v]{vf}[vout]")
        map_video = ["-map", "[vout]"]

    video_codec = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20"] if use_gpu else \
                  ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]

    args = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filter_complex_parts),
        *map_video, "-map", "[aout]",
        *video_codec, "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-t", f"{total_duration:.3f}",
        str(out_path),
    ]
    _run(args)
    return out_path


def extract_thumbnail(video_path: Path, out_path: Path, at_seconds: float = 0.5) -> Path:
    args = ["ffmpeg", "-y", "-ss", f"{at_seconds:.2f}", "-i", str(video_path), "-frames:v", "1", str(out_path)]
    _run(args)
    return out_path


def _frame_sharpness(frame_path: Path) -> float:
    """Laplacian variance -- a cheap, standard 'is this frame in focus / does it have
    real detail' heuristic. A fixed-timestamp thumbnail grab can land on a cross-fade,
    blink, or otherwise flat/blurry frame; scoring several candidates and keeping the
    sharpest is a much better proxy for 'looks good as a thumbnail'."""
    import cv2
    img = cv2.imread(str(frame_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return -1.0
    return float(cv2.Laplacian(img, cv2.CV_64F).var())


def pick_thumbnail_frame(video_path: Path, duration: float, work_dir: Path, sample_count: int = 6) -> Optional[Path]:
    """Samples several frames spread across the middle 80% of the video (skipping the
    very start/end, where an intro/outro fade often sits) and returns the sharpest."""
    if duration <= 0:
        return _extract_frame(video_path, 0.1, work_dir / "_thumb_candidate_0.jpg")
    lo, hi = duration * 0.1, duration * 0.9
    n = max(1, sample_count)
    times = [lo] if n == 1 else [lo + (hi - lo) * i / (n - 1) for i in range(n)]
    best_path, best_score = None, -1.0
    for i, t in enumerate(times):
        frame_path = work_dir / f"_thumb_candidate_{i}.jpg"
        got = _extract_frame(video_path, t, frame_path)
        if got is None:
            continue
        score = _frame_sharpness(got)
        if score > best_score:
            best_score, best_path = score, got
    return best_path


_THUMBNAIL_FONT_CANDIDATES = [
    "C:/Windows/Fonts/impact.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _load_thumbnail_font(size: int):
    from PIL import ImageFont
    for path in _THUMBNAIL_FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except Exception:  # noqa: BLE001
            continue
    return ImageFont.load_default()


#  A handful of "smart"/typographic punctuation variants normalized to a plain ASCII
#  equivalent before rendering. Defensive fix for a real, confirmed-but-intermittent
#  bug: an LLM-generated title occasionally comes back containing a rarer Unicode
#  punctuation mark (e.g. U+2011 NON-BREAKING HYPHEN) that -- somewhere upstream in
#  the LLM response chain, not yet pinned down -- can arrive mojibake'd (verified on
#  a real render: a title containing U+2011 came out as the 3-character sequence
#  â€‘, the textbook signature of UTF-8 bytes misread as CP1252 one byte at a time).
#  Whatever the upstream cause, Impact/Arial Bold also has no glyph for several of
#  these anyway and silently draws a blank box -- normalizing first fixes both.
_TEXT_NORMALIZE = str.maketrans({
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
    "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...",
})


def _sanitize_display_text(text: str) -> str:
    text = text.translate(_TEXT_NORMALIZE)
    # Anything still outside printable ASCII (an un-translated mojibake fragment, an
    # unsupported script the thumbnail font has no glyphs for) is dropped rather than
    # drawn as a blank box -- a thumbnail missing one odd character reads fine, a
    # thumbnail with a literal "tofu" box in the middle of a word does not.
    return "".join(c for c in text if 32 <= ord(c) < 127)


def _overlay_thumbnail_text(frame_path: Path, out_path: Path, text: str) -> Path:
    """Burns a bold, word-wrapped, stroked headline onto a thumbnail frame -- the
    classic 'big white text, black outline, bottom third' YouTube/Shorts thumbnail
    look. Pure PIL, no new dependency (Pillow is already a requirement)."""
    from PIL import Image, ImageDraw

    img = Image.open(frame_path).convert("RGB")
    w, h = img.size
    draw = ImageDraw.Draw(img)
    font_size = max(18, int(h * 0.075))
    font = _load_thumbnail_font(font_size)

    text = _sanitize_display_text(text.strip()) or text.strip()
    words = text.strip().upper().split()
    lines: list[str] = []
    current = ""
    max_width = w * 0.88
    for word in words:
        trial = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), trial, font=font)
        if current and (bbox[2] - bbox[0]) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    lines = lines[:2]  # keep it thumbnail-sized, not a paragraph

    line_height = font_size * 1.18
    # Real bug found and fixed here: the thumbnail is grabbed from the FINAL rendered
    # (already-captioned) video, so a bottom-third headline collided visually with the
    # burned-in captions sitting in that same lower area -- confirmed on a real
    # thumbnail (headline and caption text overlapping, both unreadable). Captions are
    # always bottom-anchored (ASS Alignment=2), so anchoring the headline to the TOP
    # instead avoids the collision entirely rather than trying to compute an exact
    # caption-style-dependent exclusion zone.
    y = h * 0.06
    stroke_w = max(2, font_size // 11)
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        x = (w - tw) / 2
        draw.text((x, y), line, font=font, fill=(255, 255, 255), stroke_width=stroke_w, stroke_fill=(0, 0, 0))
        y += line_height

    img.save(out_path, quality=92)
    return out_path


def generate_smart_thumbnail(video_path: Path, duration: float, out_path: Path, work_dir: Path, headline: Optional[str] = None) -> Path:
    """Picks the sharpest of several sampled frames and optionally overlays a bold
    headline (e.g. the first SEO title). Falls back to a fixed-time grab if frame
    sampling somehow finds nothing (corrupt file, all extractions failed)."""
    best = pick_thumbnail_frame(video_path, duration, work_dir)
    if best is None:
        best = _extract_frame(video_path, min(1.0, duration / 2), work_dir / "_thumb_fallback.jpg")
    if best is None:
        # Total extraction failure -- let extract_thumbnail's own ffmpeg call raise a
        # clear error rather than silently producing nothing.
        return extract_thumbnail(video_path, out_path, min(1.0, duration / 2))
    if headline:
        return _overlay_thumbnail_text(best, out_path, headline)
    shutil.copyfile(best, out_path)
    return out_path


def overlay_watermark(video_path: Path, logo_path: Path, out_path: Path) -> Path:
    """Composites a Brand Kit logo onto the bottom-right corner, semi-transparent so
    it reads as a brand mark rather than an intrusive sticker. Scaled to ~12% of the
    VIDEO's width, keeping the logo's own aspect ratio.

    Real bug found and fixed here: the first version used `scale=iw*0.12` inside the
    logo's own filter chain, where `iw` refers to the LOGO's input width, not the
    video's -- on a 1080px-wide video with a 300px logo that scaled it to ~36px,
    an almost-invisible speck instead of a readable watermark (confirmed visually on
    a real rendered thumbnail). Fixed by probing the video's actual width first and
    passing an explicit target pixel width computed from THAT, not a relative
    self-reference inside the logo's own filter chain."""
    video_w, _ = probe_dimensions(video_path)
    target_w = max(24, int(video_w * 0.12))
    args = [
        "ffmpeg", "-y", "-i", str(video_path), "-i", str(logo_path),
        "-filter_complex",
        f"[1:v]format=rgba,colorchannelmixer=aa=0.85,scale={target_w}:-1[wm];"
        "[0:v][wm]overlay=W-w-24:H-h-24:format=auto",
        "-c:a", "copy", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-movflags", "+faststart",
        str(out_path),
    ]
    _run(args)
    return out_path


def _parse_loudnorm_stats(stderr: str) -> Optional[dict]:
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def normalize_loudness(in_path: Path, out_path: Path, target_lufs: float = -14.0) -> Path:
    """Two-pass loudness normalization to a platform-standard target (-14 LUFS is
    YouTube/Spotify's own reference level) applied to the ALREADY-MIXED final output,
    as a separate post-process step -- deliberately not folded into assemble_final's
    inline mix filter. An earlier attempt to use loudnorm's single-pass 'dynamic' mode
    there (see assemble_final's own comment) measurably misbehaved on the short looped
    music track -- one test came back louder than the voice. Two-pass linear mode is a
    different, safer code path: pass 1 only MEASURES the real input loudness (null
    output, no encoding), pass 2 applies one fixed linear gain computed from that
    measurement -- a single overall scale, not independent per-frequency/per-moment
    adaptation, so it can't change the voice-vs-music balance that was already tuned,
    only the whole mix's overall level."""
    measure_args = [
        "ffmpeg", "-i", str(in_path),
        "-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11:print_format=json",
        "-f", "null", "-",
    ]
    proc = subprocess.run(measure_args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    stats = _parse_loudnorm_stats(proc.stderr)
    if stats is None:
        logger.warning("normalize_loudness: could not measure %s, shipping un-normalized", in_path)
        shutil.copyfile(in_path, out_path)
        return out_path

    apply_args = [
        "ffmpeg", "-y", "-i", str(in_path),
        "-af", (
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            "linear=true:print_format=summary"
        ),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ]
    _run(apply_args)
    return out_path
