"""
Face-aware cropping: when a landscape source (stock video, a repurposed
long-form clip, a wide photo) has to be cropped down to a narrower target
aspect ratio (e.g. 16:9 -> 9:16), a blind center-crop routinely cuts off
the actual subject -- most visibly on talking-head/interview footage. This
detects the primary face on a representative frame and biases the crop
window toward it instead.

Uses OpenCV's YuNet (a small, fast ONNX face detector -- OpenCV 5.x dropped
the old bundled Haar cascades, so the model file is fetched once and stored
in app/models_data/). Falls back to plain center-crop (return None) when no
face is found or detection fails for any reason -- this must never be able
to break a render.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger("app.smart_crop")

_MODEL_PATH = Path(__file__).resolve().parent.parent / "models_data" / "face_detection_yunet.onnx"
_detector = None
_detector_load_failed = False


def _get_detector():
    global _detector, _detector_load_failed
    if _detector is None and not _detector_load_failed:
        try:
            import cv2
            if not _MODEL_PATH.exists():
                raise FileNotFoundError(f"face detection model not found at {_MODEL_PATH}")
            _detector = cv2.FaceDetectorYN_create(str(_MODEL_PATH), "", (320, 320))
        except Exception:
            logger.warning("Face detector unavailable, smart-crop will fall back to center-crop", exc_info=True)
            _detector_load_failed = True
    return _detector


def detect_primary_face_center(image_path: Path) -> Optional[tuple[float, float]]:
    """Returns the (x, y) pixel center of the largest detected face in the
    image, or None if no face was found / detection isn't available."""
    detector = _get_detector()
    if detector is None:
        return None

    try:
        import cv2
        img = cv2.imread(str(image_path))
        if img is None:
            return None
        h, w = img.shape[:2]
        detector.setInputSize((w, h))
        _, faces = detector.detect(img)
        if faces is None or len(faces) == 0:
            return None

        # Largest bounding box = the most prominent subject (closest to camera / main speaker).
        largest = max(faces, key=lambda f: f[2] * f[3])
        fx, fy, fw, fh = largest[:4]
        return (float(fx + fw / 2), float(fy + fh / 2))
    except Exception:
        logger.warning("Face detection failed on %s, falling back to center-crop", image_path, exc_info=True)
        return None


def sample_face_track(
    video_path: Path, offset: float, duration: float, n_samples: int,
) -> list[tuple[float, Optional[tuple[float, float]]]]:
    """Samples n_samples evenly-spaced frames across [offset, offset+duration) of a video
    and runs face detection on each -- the basis for tracking a moving subject across a
    whole clip instead of biasing the crop toward wherever they happened to be in a single
    sampled frame (the previous behavior: correct for a static subject, but a subject who
    walks or turns mid-clip would drift out of a narrow vertical/square crop). Returns
    (t, face_center_or_None) pairs, t relative to `offset` (0 at the first sample) so
    build_tracked_crop_exprs can turn them directly into an ffmpeg time-based expression."""
    # Deferred import: renderer.py imports THIS module at load time, so importing it back
    # at smart_crop's own module level would be circular. By the time this function is
    # actually called, both modules are already fully loaded, so a local import is safe.
    from .renderer import _extract_frame

    if n_samples <= 1:
        n_samples = 1
    track: list[tuple[float, Optional[tuple[float, float]]]] = []
    for i in range(n_samples):
        t = duration * i / max(1, n_samples - 1)
        tmp = video_path.with_suffix(f".track{i}.jpg")
        frame = _extract_frame(video_path, offset + t, tmp)
        center = detect_primary_face_center(frame) if frame else None
        if frame:
            frame.unlink(missing_ok=True)
        track.append((t, center))
    return track


def build_tracked_crop_exprs(
    track: list[tuple[float, Optional[tuple[float, float]]]],
    source_w: int, source_h: int, scaled_w: int, scaled_h: int, target_w: int, target_h: int,
) -> Optional[tuple[str, str]]:
    """Turns a face-position sample track into ffmpeg x/y crop filter expressions (in
    terms of `t`, the filter's per-frame timestamp) that pan smoothly to follow the
    subject across the clip, instead of a single fixed crop window for the whole clip.
    A sample where no face was found (a head turn, motion blur, a brief false negative)
    holds the last known position rather than snapping back to center -- a momentary
    detection miss should never cause a visible jump. Returns None (caller falls back to
    the original single-frame static crop) if NO sample in the whole track found a face."""
    scale_x = scaled_w / source_w
    scale_y = scaled_h / source_h

    positions: list[Optional[tuple[float, float]]] = [c for _, c in track]
    last: Optional[tuple[float, float]] = None
    for i, c in enumerate(positions):
        if c is not None:
            last = c
        elif last is not None:
            positions[i] = last
    last = None
    for i in range(len(positions) - 1, -1, -1):
        if positions[i] is not None:
            last = positions[i]
        elif last is not None:
            positions[i] = last

    if all(p is None for p in positions):
        return None

    x_keyframes, y_keyframes = [], []
    for (t, _), pos in zip(track, positions):
        fx_scaled, fy_scaled = pos[0] * scale_x, pos[1] * scale_y
        x = max(0.0, min(fx_scaled - target_w / 2, scaled_w - target_w))
        y = max(0.0, min(fy_scaled - target_h / 2, scaled_h - target_h))
        x_keyframes.append((t, x))
        y_keyframes.append((t, y))

    return _interp_expr(x_keyframes), _interp_expr(y_keyframes)


def _interp_expr(keyframes: list[tuple[float, float]]) -> str:
    """Builds an ffmpeg eval expression (in `t`) that linearly interpolates between
    consecutive (time, value) keyframes, holding the last value beyond the final
    keyframe -- a piecewise-linear pan path evaluated fresh per output frame."""
    if len(keyframes) == 1:
        return f"{keyframes[0][1]:.1f}"
    expr = f"{keyframes[-1][1]:.1f}"
    for i in range(len(keyframes) - 2, -1, -1):
        t0, v0 = keyframes[i]
        t1, v1 = keyframes[i + 1]
        if t1 <= t0:
            continue  # degenerate (duplicate timestamps) -- skip, keep the outer segment
        seg = f"({v0:.1f}+({v1:.1f}-{v0:.1f})*(t-{t0:.3f})/{(t1 - t0):.3f})"
        expr = f"if(lt(t,{t1:.3f}),{seg},{expr})"
    return expr


def compute_crop_offset(
    face_center: Optional[tuple[float, float]],
    source_w: int,
    source_h: int,
    scaled_w: int,
    scaled_h: int,
    target_w: int,
    target_h: int,
) -> tuple[int, int]:
    """Maps a face center detected on the (source_w x source_h) frame into
    an (x, y) crop offset on the (scaled_w x scaled_h) "cover"-scaled image,
    clamped so the target_w x target_h crop window stays in-bounds. Falls
    back to standard centering when face_center is None."""
    if face_center is None:
        return (scaled_w - target_w) // 2, (scaled_h - target_h) // 2

    scale_x = scaled_w / source_w
    scale_y = scaled_h / source_h
    fx_scaled = face_center[0] * scale_x
    fy_scaled = face_center[1] * scale_y

    x = int(fx_scaled - target_w / 2)
    y = int(fy_scaled - target_h / 2)
    x = max(0, min(x, scaled_w - target_w))
    y = max(0, min(y, scaled_h - target_h))
    return x, y
