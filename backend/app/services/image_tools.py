"""
Image enhancement tools backed by Stability AI: 4x upscale and background removal.
Both take image bytes and return PNG bytes. Errors are turned into short, customer-safe
messages (never the provider's raw error body or anything about keys/credits).
"""

from __future__ import annotations

import io
import logging

import httpx
from PIL import Image

from ..config import Settings

logger = logging.getLogger("app.image_tools")

_BASE = "https://api.stability.ai/v2beta/stable-image"
# Stability's fast upscaler (4x) accepts inputs of 32-1536px per side and at most ~1 megapixel.
_UPSCALE_MAX_PIXELS = 1_048_576
_UPSCALE_MAX_SIDE = 1536
_MIN_SIDE = 64
_MAX_UPLOAD_BYTES = 9 * 1024 * 1024  # provider limit is 10 MB; leave headroom
# Background removal accepts at most 4,194,304 pixels (confirmed against the live API: 9 MP -> 400).
_REMOVE_BG_MAX_PIXELS = 4_000_000


class ImageToolError(Exception):
    """Safe to show to the user as-is."""


def _prepare(image_bytes: bytes, max_pixels: int | None = None, max_side: int | None = None) -> tuple[bytes, tuple[int, int]]:
    """Validate the upload is a real image, flatten odd modes, and shrink it if the provider's
    input limit requires. Returns (png_bytes, (w, h) as sent)."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
    except Exception as exc:  # noqa: BLE001
        raise ImageToolError("That file doesn't look like a valid image.") from exc
    if min(img.size) < _MIN_SIDE:
        raise ImageToolError("That image is too small to process (minimum 64 pixels on each side).")
    img = img.convert("RGBA" if "A" in img.getbands() else "RGB")

    scale = 1.0
    if max_side and max(img.size) > max_side:
        scale = min(scale, max_side / max(img.size))
    if max_pixels and img.width * img.height > max_pixels:
        scale = min(scale, (max_pixels / (img.width * img.height)) ** 0.5)
    if scale < 1.0:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, "PNG")
    if buf.tell() > _MAX_UPLOAD_BYTES and img.mode == "RGB":
        # Stability rejects uploads over 10 MB; a big photographic PNG can exceed that, a
        # high-quality JPEG of the same pixels does not.
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=93)
    return buf.getvalue(), img.size


def _file_part(data: bytes) -> tuple[str, bytes, str]:
    """Multipart file tuple with the right type: `_prepare` may have fallen back to JPEG."""
    if data[:2] == bytes([0xFF, 0xD8]):
        return ("image.jpg", data, "image/jpeg")
    return ("image.png", data, "image/png")


async def _post(settings: Settings, endpoint: str, image_png: bytes, extra: dict | None = None) -> bytes:
    if not settings.STABILITY_API_KEY:
        raise ImageToolError("This tool isn't available right now. Please try again later.")
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                f"{_BASE}/{endpoint}",
                headers={"Authorization": f"Bearer {settings.STABILITY_API_KEY}", "Accept": "image/*"},
                files={"image": _file_part(image_png)},
                data={"output_format": "png", **(extra or {})},
            )
    except httpx.HTTPError as exc:
        logger.error("Stability %s request failed: %s", endpoint, exc)
        raise ImageToolError("Couldn't reach the image service. Please try again in a moment.") from exc
    if resp.status_code != 200:
        logger.error("Stability %s returned %s: %s", endpoint, resp.status_code, resp.text[:300])
        if resp.status_code == 400 or resp.status_code == 422:
            raise ImageToolError("This image couldn't be processed. Try a different image.")
        raise ImageToolError("This tool isn't available right now. Please try again later.")
    return resp.content


async def upscale_4x(settings: Settings, image_bytes: bytes) -> tuple[bytes, tuple[int, int]]:
    """4x upscale. Large inputs are shrunk to the provider limit first, so the result is at most
    ~4 megapixels. Returns (png_bytes, (w, h) of the result)."""
    prepared, _ = _prepare(image_bytes, _UPSCALE_MAX_PIXELS, _UPSCALE_MAX_SIDE)
    out = await _post(settings, "upscale/fast", prepared)
    return out, Image.open(io.BytesIO(out)).size


async def remove_background(settings: Settings, image_bytes: bytes) -> tuple[bytes, tuple[int, int]]:
    """Subject cut-out as a transparent PNG."""
    prepared, _ = _prepare(image_bytes, max_pixels=_REMOVE_BG_MAX_PIXELS)
    out = await _post(settings, "edit/remove-background", prepared)
    return out, Image.open(io.BytesIO(out)).size
