from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ..config import IMAGE_UPLOADS_DIR
from ..db import new_id
from ..deps import current_user
from ..models import ImageUploadResponse

router = APIRouter(prefix="/api/assets", tags=["assets"])

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024  # 20 MB


@router.post("/upload-image", response_model=ImageUploadResponse)
async def upload_image(file: UploadFile = File(...), user: dict = Depends(current_user)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}")

    asset_id = new_id()
    dest = IMAGE_UPLOADS_DIR / f"{asset_id}{ext}"

    size = 0
    with dest.open("wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_IMAGE_BYTES:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, "Image too large (max 20 MB).")
            out.write(chunk)

    # The extension alone proves nothing: make sure it really is a picture before keeping (and publicly serving) it.
    try:
        with Image.open(dest) as img:
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "That doesn't look like a valid image.")

    return ImageUploadResponse(asset_id=asset_id, filename=file.filename or dest.name, url=f"/media-uploads/images/{dest.name}")
