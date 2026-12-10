from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..config import BRAND_KITS_DIR
from ..db import brand_kit_store
from ..deps import current_user, ensure_owns, owner_filter
from ..models import BrandKit, CreateBrandKitRequest, UpdateBrandKitRequest

router = APIRouter(prefix="/api/brand-kits", tags=["brand-kits"])

ALLOWED_LOGO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
MAX_LOGO_BYTES = 5 * 1024 * 1024  # 5 MB


@router.get("", response_model=list[BrandKit])
async def list_brand_kits(user: dict = Depends(current_user)):
    return [BrandKit(**k) for k in brand_kit_store.list(user_id=owner_filter(user))]


@router.post("", response_model=BrandKit)
async def create_brand_kit(req: CreateBrandKitRequest, user: dict = Depends(current_user)):
    record = brand_kit_store.create(req.model_dump(mode="json") | {"logo_url": None}, user_id=user["id"])
    return BrandKit(**record)


@router.get("/{kit_id}", response_model=BrandKit)
async def get_brand_kit(kit_id: str, user: dict = Depends(current_user)):
    record = brand_kit_store.get(kit_id)
    if record is None:
        raise HTTPException(404, "brand kit not found")
    ensure_owns(record, user)
    return BrandKit(**record)


@router.patch("/{kit_id}", response_model=BrandKit)
async def update_brand_kit(kit_id: str, req: UpdateBrandKitRequest, user: dict = Depends(current_user)):
    existing = brand_kit_store.get(kit_id)
    if existing is None:
        raise HTTPException(404, "brand kit not found")
    ensure_owns(existing, user)
    fields = {k: v for k, v in req.model_dump(mode="json").items() if v is not None}
    record = brand_kit_store.update(kit_id, **fields)
    return BrandKit(**record)


@router.delete("/{kit_id}")
async def delete_brand_kit(kit_id: str, user: dict = Depends(current_user)):
    existing = brand_kit_store.get(kit_id)
    if existing is None:
        raise HTTPException(404, "brand kit not found")
    ensure_owns(existing, user)
    shutil.rmtree(BRAND_KITS_DIR / kit_id, ignore_errors=True)
    brand_kit_store.delete(kit_id)
    return {"deleted": kit_id}


@router.post("/{kit_id}/logo", response_model=BrandKit)
async def upload_brand_kit_logo(kit_id: str, file: UploadFile = File(...), user: dict = Depends(current_user)):
    record = brand_kit_store.get(kit_id)
    if record is None:
        raise HTTPException(404, "brand kit not found")
    ensure_owns(record, user)

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_LOGO_EXTENSIONS:
        raise HTTPException(400, f"Unsupported logo file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_LOGO_EXTENSIONS))}")

    kit_dir = BRAND_KITS_DIR / kit_id
    kit_dir.mkdir(parents=True, exist_ok=True)
    for old in kit_dir.glob("logo.*"):
        old.unlink(missing_ok=True)
    dest = kit_dir / f"logo{ext}"

    size = 0
    with dest.open("wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_LOGO_BYTES:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, "Logo file too large (max 5 MB).")
            out.write(chunk)

    record = brand_kit_store.update(kit_id, logo_url=f"/media-brand-kits/{kit_id}/logo{ext}")
    return BrandKit(**record)
