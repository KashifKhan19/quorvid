"""Upscale / remove-background for any image: a photo the user uploads, or one they generated."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..config import IMAGES_DIR, get_settings
from ..db import job_store
from ..deps import current_user_with_quota, ensure_owns
from ..models import JobResponse
from ..services import image_tools
from ..services.auth import check_and_deduct_credits

router = APIRouter(prefix="/api/images/tools", tags=["image-tools"])
logger = logging.getLogger("app.routers.image_tools")

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

# tool -> (credit feature key, label shown on the result card, service function)
_TOOLS = {
    "upscale": ("image_upscale", "Upscaled 4x", image_tools.upscale_4x),
    "remove-background": ("image_remove_bg", "Background removed", image_tools.remove_background),
}


async def _read_source(file: Optional[UploadFile], image_id: Optional[str], user: dict) -> tuple[bytes, str]:
    """(image bytes, short display name) from an upload or from one of the user's own images."""
    if file is not None:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Image too large (max 20 MB).")
        return data, Path(file.filename or "image").stem[:60]

    if image_id:
        record = job_store.get(image_id)
        if record is None or record.get("category") != "image" or record.get("status") != "completed":
            raise HTTPException(404, "image not found")
        ensure_owns(record, user)
        url = record.get("output_url") or ""
        name = Path(url).name
        path = (IMAGES_DIR / image_id / name).resolve()
        if not name or IMAGES_DIR.resolve() not in path.parents or not path.exists():
            raise HTTPException(404, "image file is missing")
        return path.read_bytes(), (record.get("request") or {}).get("prompt", "image")[:60]

    raise HTTPException(400, "Upload an image or choose one you generated.")


@router.post("/{tool}", response_model=JobResponse)
async def run_tool(
    tool: str,
    file: Optional[UploadFile] = File(None),
    image_id: Optional[str] = Form(None),
    user: dict = Depends(current_user_with_quota),
):
    if tool not in _TOOLS:
        raise HTTPException(404, "unknown tool")
    feature, label, fn = _TOOLS[tool]
    settings = get_settings()
    source, name = await _read_source(file, image_id, user)

    charged = check_and_deduct_credits(settings, user, feature)
    record = job_store.create(
        {"prompt": f"{label}: {name}", "kind": "image", "tool": tool, "aspect_ratio": "", "style": ""},
        category="image", user_id=user["id"], credits_charged=charged,
    )
    new_id = record["id"]
    try:
        # Fast enough (a few seconds) to do inline rather than as a polled background job.
        png, _size = await fn(settings, source)
        out_dir = IMAGES_DIR / new_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_name = "output.png"
        if tool == "upscale":
            # A 4x PNG is ~20 MB -- far too heavy to show in the Library or download casually.
            # Opaque photos re-encode to a high-quality JPEG at a tenth of the size.
            import io
            from PIL import Image
            out_name = "output.jpg"
            Image.open(io.BytesIO(png)).convert("RGB").save(out_dir / out_name, "JPEG", quality=95, optimize=True)
        else:
            (out_dir / out_name).write_bytes(png)
        return job_store.update(
            new_id, status="completed", progress=100, message="Done",
            output_url=f"/media-images/{new_id}/{out_name}", provider="tool",
        )
    except image_tools.ImageToolError as exc:
        job_store.update(new_id, status="failed", message="Failed", error=str(exc))  # refunds automatically
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("Image tool %s failed", tool)
        job_store.update(new_id, status="failed", message="Failed", error="Something went wrong.")
        raise HTTPException(500, "Something went wrong processing that image.") from exc
