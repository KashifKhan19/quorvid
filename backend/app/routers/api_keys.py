"""
Personal API keys: what lets an AI assistant (Claude via MCP, or any script) use Quorvid on your behalf.

A key acts as its owner, spends the owner's credits and free daily credits, can only do the actions listed in
services/auth._API_KEY_RULES, and stops at its own daily spending limit. Managing keys needs a real browser
sign-in (`session_user`), so a leaked key can never be used to create more keys or change its own limit.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..db import api_key_store
from ..deps import session_user

router = APIRouter(prefix="/api/keys", tags=["api-keys"])

DEFAULT_DAILY_LIMIT = 50
MAX_DAILY_LIMIT = 10_000


class CreateKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    daily_limit: int = Field(DEFAULT_DAILY_LIMIT, ge=1, le=MAX_DAILY_LIMIT, description="Most credits this key may spend per UTC day.")


class UpdateKeyRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    daily_limit: Optional[int] = Field(None, ge=1, le=MAX_DAILY_LIMIT)


@router.get("")
async def list_keys(user: dict = Depends(session_user)):
    return {"keys": [k for k in api_key_store.list_for_user(user["id"]) if not k["revoked_at"]],
            "default_daily_limit": DEFAULT_DAILY_LIMIT, "max_active": api_key_store.MAX_ACTIVE_PER_USER}


@router.post("")
async def create_key(req: CreateKeyRequest, user: dict = Depends(session_user)):
    """The full key is in this response and nowhere else, ever -- only its hash is stored."""
    try:
        record, plain = api_key_store.create(user["id"], req.name.strip(), req.daily_limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return record | {"key": plain, "spent_today": 0}


@router.patch("/{key_id}")
async def update_key(key_id: str, req: UpdateKeyRequest, user: dict = Depends(session_user)):
    record = api_key_store.update(key_id, user["id"], name=req.name.strip() if req.name else None, daily_limit=req.daily_limit)
    if record is None:
        raise HTTPException(404, "Key not found.")
    return record


@router.delete("/{key_id}")
async def revoke_key(key_id: str, user: dict = Depends(session_user)):
    if not api_key_store.revoke(key_id, user["id"]):
        raise HTTPException(404, "Key not found.")
    return {"revoked": True}
