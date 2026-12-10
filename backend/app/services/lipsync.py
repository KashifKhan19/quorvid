"""
Local, free, no-API talking-head avatar generation via SadTalker
(https://github.com/OpenTalker/SadTalker) -- the offline alternative to the
D-ID Avatar feature.

Deliberately runs SadTalker's own `--enhancer` flag NEVER: that optional flag
pulls in GFPGAN's face-restoration step, which bundles NVIDIA's StyleGAN2
code under a non-commercial research license. Skipping it keeps this
feature's whole dependency chain genuinely commercial-clean: SadTalker's own
code is Apache 2.0, its core checkpoints (MappingNet + face-render) are
Apache 2.0, and the Deep3DFaceRecon 3DMM checkpoint it depends on is MIT --
confirmed directly from each project's LICENSE file before building this,
not assumed. Basic (non-enhanced) inference produces a real animated talking
video either way; --enhancer only sharpens/upscales the face afterward.

Runs in its own dedicated Python 3.10 venv (backend/sadtalker_env) with its
own SadTalker checkout (backend/sadtalker_repo) rather than the main app's
venv -- a real PyTorch ML pipeline is a categorically heavier and more
failure-prone dependency than anything else in this app (ffmpeg, edge-tts,
OpenCV), so it's isolated and entirely optional: lipsync_configured() lets
the rest of the app ask honestly whether it's set up before trying to use it.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from ..config import SADTALKER_CHECKPOINTS_DIR, SADTALKER_ENV_PYTHON, SADTALKER_REPO_DIR
from .renderer import transcode_to_h264

logger = logging.getLogger("app.lipsync")

# The checkpoint files SadTalker's core (non-enhanced) pipeline actually needs -- if any
# of these is missing, inference.py will fail deep inside a torch.load() with a much
# less friendly error, so this is checked upfront to give an honest, clear message instead.
_REQUIRED_CHECKPOINT_GLOBS = (
    "mapping_00229-model.pth.tar",
    "mapping_00109-model.pth.tar",
    "SadTalker_V0.0.2_256.safetensors",
)


class LipSyncError(RuntimeError):
    """Raised with a clean, plain-English message meant to be shown directly to the
    user (job.error goes straight to the UI, unedited) -- never the engine's own name
    or a raw traceback. The real diagnostic detail (which IS the engine's raw stderr,
    tracebacks included) always still goes to the server log via logger.error() first,
    so nothing is lost for actually debugging a real failure -- it just doesn't leak
    into the product's UI."""


def lipsync_configured() -> bool:
    if not SADTALKER_ENV_PYTHON.exists():
        return False
    if not (SADTALKER_REPO_DIR / "inference.py").exists():
        return False
    if not SADTALKER_CHECKPOINTS_DIR.exists():
        return False
    existing = {p.name for p in SADTALKER_CHECKPOINTS_DIR.glob("*")}
    return all(name in existing for name in _REQUIRED_CHECKPOINT_GLOBS)


# Maps a recognizable fragment of the engine's own raw error output to a short, plain-
# English explanation a non-technical user can actually act on. Checked in order;
# first match wins. Anything that doesn't match any of these falls back to one honest,
# generic message instead of ever showing raw engine output in the product.
_KNOWN_FAILURE_PATTERNS: list[tuple[str, str]] = [
    ("cv2.error", "Couldn't process this photo -- try a different, clearer, front-facing photo."),
    ("No face is detected", "No face was found in this photo -- try a clearer, front-facing photo."),
    ("out of memory", "Ran out of GPU memory -- try a shorter script."),
    ("CUDA", "A graphics-processing error occurred -- try again, or use a shorter script."),
    ("incomplete metadata", "One of the animation engine's files didn't download correctly -- see README setup and re-download it."),
]


def _friendly_engine_error(raw_output: str) -> str:
    for needle, message in _KNOWN_FAILURE_PATTERNS:
        if needle.lower() in raw_output.lower():
            return message
    return "Something went wrong while animating this photo. Try a different photo or a shorter script."


async def generate_lipsync_video(source_image_path: Path, audio_path: Path, out_dir: Path) -> Path:
    """Runs the local animation engine as a subprocess in its own dedicated env, then
    locates and returns the produced video. Never silently falls back (there's no
    fallback for this optional, no-API feature; if it's not set up right, the job
    should fail clearly, not fake success) -- but the LipSyncError it raises on failure
    is always a short, clean, plain-English message (see _friendly_engine_error), never
    the engine's own raw output. That raw output is still logged server-side first, so
    a real failure is still fully diagnosable, just not dumped into the UI."""
    if not lipsync_configured():
        raise LipSyncError("This feature needs a one-time setup on the server before it can be used -- see README.")

    out_dir.mkdir(parents=True, exist_ok=True)
    args = [
        str(SADTALKER_ENV_PYTHON), "inference.py",
        "--driven_audio", str(audio_path.resolve()),
        "--source_image", str(source_image_path.resolve()),
        "--result_dir", str(out_dir.resolve()),
        "--preprocess", "full",
    ]
    # Real bug found and fixed here: --still was passed originally to keep head motion
    # minimal, but confirmed live (A/B test, same photo + audio, frame-by-frame pixel
    # diff + direct visual comparison) that it also meaningfully dampens MOUTH motion in
    # this build, not just head pose -- the --still render's lips stayed in essentially
    # the same position across the whole clip, while the same input without --still
    # produced three clearly distinct mouth shapes across the same span. Dropping it
    # trades a bit more head movement for lip-sync that's actually visible, which is
    # the entire point of this feature.
    logger.info("Running local animation engine: %s", " ".join(args))

    proc = await asyncio.create_subprocess_exec(
        *args, cwd=str(SADTALKER_REPO_DIR),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raw = (stderr or stdout or b"").decode("utf-8", errors="replace")
        logger.error("Local animation engine failed (exit %d):\n%s", proc.returncode, raw[-4000:])
        raise LipSyncError(_friendly_engine_error(raw))

    produced = sorted(out_dir.glob("**/*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not produced:
        raw = (stdout or b"").decode("utf-8", errors="replace")
        logger.error("Local animation engine reported success but produced no .mp4:\n%s", raw[-2000:])
        raise LipSyncError("Something went wrong while animating this photo. Try a different photo or a shorter script.")

    final_path = out_dir / "output.mp4"
    transcode_to_h264(produced[0], final_path)
    if produced[0] != final_path:
        produced[0].unlink(missing_ok=True)
    return final_path
