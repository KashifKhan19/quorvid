"""
AI video clips via Replicate (ByteDance Seedance 1 Lite): text-to-video, or image-to-video when a
start image is supplied. Seedance supports seven aspect ratios and 480p-1080p; clips are 5 or 10 s.

Why Replicate: it takes ordinary cards (Runway declined them) and hosts many video models behind
one API, so the model can be swapped by changing MODEL. Real money per second of generated video --
callers are expected to charge credits first and refund on failure (see routers/ai_video.py).
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
from pathlib import Path
from typing import Optional

import httpx
from PIL import Image

from ..config import Settings

logger = logging.getLogger("app.replicate_video")

MODEL = "bytedance/seedance-1-lite"
_API = "https://api.replicate.com/v1"

# Seedance 1 Lite's supported aspect ratios (queried from the model's schema).
RATIOS = ["16:9", "4:3", "1:1", "3:4", "9:16", "21:9", "9:21"]
DURATIONS = (5, 10)
RESOLUTIONS = ("480p", "720p")  # 1080p exists but is ~2x the price of 720p; not offered

_POLL_SECONDS = 4
_TIMEOUT_SECONDS = 600


class ReplicateVideoError(Exception):
    """Message is safe to show to the user (no keys, no provider internals)."""


def _fit_image(image_bytes: bytes, ratio: str) -> str:
    """Center-crop the start image to the requested ratio (Seedance ignores aspect_ratio when an
    image is given and just follows the image) and return it as a JPEG data URI."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
    except Exception as exc:  # noqa: BLE001
        raise ReplicateVideoError("That file doesn't look like a valid image.") from exc
    img = img.convert("RGB")
    w, h = (int(x) for x in ratio.split(":"))
    target = w / h
    cur = img.width / img.height
    if cur > target:
        new_w = round(img.height * target)
        left = (img.width - new_w) // 2
        img = img.crop((left, 0, left + new_w, img.height))
    elif cur < target:
        new_h = round(img.width / target)
        top = (img.height - new_h) // 2
        img = img.crop((0, top, img.width, top + new_h))
    if max(img.size) > 2048:
        scale = 2048 / max(img.size)
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


async def generate_clip(
    settings: Settings, prompt: str, aspect_ratio: str, duration: int, resolution: str,
    out_path: Path, image_bytes: Optional[bytes] = None,
) -> Path:
    if not settings.REPLICATE_API_KEY:
        raise ReplicateVideoError("AI video isn't available right now. Please try again later.")
    if aspect_ratio not in RATIOS:
        raise ReplicateVideoError(f"Unsupported shape '{aspect_ratio}'.")
    if duration not in DURATIONS or resolution not in RESOLUTIONS:
        raise ReplicateVideoError("Unsupported length or quality.")

    payload: dict = {
        "prompt": prompt, "duration": duration, "resolution": resolution,
        "aspect_ratio": aspect_ratio, "fps": 24, "camera_fixed": False,
    }
    if image_bytes:
        payload["image"] = _fit_image(image_bytes, aspect_ratio)

    headers = {"Authorization": f"Bearer {settings.REPLICATE_API_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=60, headers=headers) as client:
            resp = await client.post(f"{_API}/models/{MODEL}/predictions", json={"input": payload})
            if resp.status_code not in (200, 201):
                logger.error("Replicate create returned %s: %s", resp.status_code, resp.text[:400])
                if resp.status_code == 402:
                    raise ReplicateVideoError("AI video isn't available right now. Please try again later.")
                if resp.status_code == 422:
                    raise ReplicateVideoError("That request couldn't be processed. Try a different prompt or image.")
                raise ReplicateVideoError("AI video isn't available right now. Please try again later.")
            prediction = resp.json()
            get_url = prediction["urls"]["get"]

            waited = 0
            while prediction["status"] not in ("succeeded", "failed", "canceled"):
                if waited > _TIMEOUT_SECONDS:
                    raise ReplicateVideoError("That took too long. Please try again.")
                await asyncio.sleep(_POLL_SECONDS)
                waited += _POLL_SECONDS
                prediction = (await client.get(get_url)).json()

            if prediction["status"] != "succeeded":
                logger.error("Replicate prediction %s ended %s: %s", prediction.get("id"), prediction["status"], prediction.get("error"))
                # Content-filter rejections come back as a failed prediction with a readable reason.
                err = str(prediction.get("error") or "").lower()
                if "sensitive" in err or "flagged" in err or "safety" in err or "moderation" in err:
                    raise ReplicateVideoError("That prompt or image was blocked by the content filter. Try something different.")
                raise ReplicateVideoError("The video couldn't be generated. Please try again.")

            output = prediction["output"]
            url = output if isinstance(output, str) else output[0]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            await _download(client, url, out_path)
    except httpx.HTTPError as exc:
        logger.error("Replicate request failed: %s", exc)
        raise ReplicateVideoError("Couldn't reach the video service. Please try again in a moment.") from exc
    return out_path


async def _download(client: httpx.AsyncClient, url: str, out_path: Path, attempts: int = 4) -> None:
    """The delivery CDN occasionally accepts the connection and then stalls mid-file (seen live:
    a download frozen at 256 KB). A short per-read timeout turns a stall into a quick retry from
    scratch instead of minutes of hanging, and the partial file never survives as the result."""
    timeout = httpx.Timeout(connect=15, read=25, write=30, pool=15)
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            async with client.stream("GET", url, timeout=timeout) as dl:
                dl.raise_for_status()
                with out_path.open("wb") as fh:
                    async for chunk in dl.aiter_bytes(1 << 16):
                        fh.write(chunk)
            if out_path.stat().st_size > 10_000:
                return
            raise httpx.ReadError("download came back empty")
        except httpx.HTTPError as exc:
            last_exc = exc
            logger.warning("Replicate download attempt %d/%d failed: %s", attempt, attempts, exc)
            out_path.unlink(missing_ok=True)
            await asyncio.sleep(2 * attempt)
    raise last_exc  # type: ignore[misc]
