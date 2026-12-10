"""Self-service account deletion (the privacy policy promises it): the signed-in customer can erase their own account
and everything it made. Browser sign-in only -- an API key (e.g. an AI assistant) can never do this."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..db import job_store, user_store
from ..deps import session_user
from ..services import admin_auth, admin_data
from ..services.auth import LOCAL_USER, SESSION_COOKIE

router = APIRouter(prefix="/api/account", tags=["account"])

_DONE = {"completed", "failed"}  # anything else is still being made


class DeleteAccountRequest(BaseModel):
    confirm_email: str = Field(..., max_length=320)


def _busy_jobs(user_id: str) -> int:
    return sum(1 for j in job_store.list(limit=100000, user_id=user_id) if j.get("status") not in _DONE)


@router.get("/summary")
async def summary(user: dict = Depends(session_user)):
    jobs = job_store.list(limit=100000, user_id=user["id"])
    return {
        "email": user["email"], "videos_and_files": len(jobs), "credit_balance": user["credit_balance"],
        "running_jobs": sum(1 for j in jobs if j.get("status") not in _DONE),
    }


@router.post("/delete")
async def delete_account(req: DeleteAccountRequest, response: Response, user: dict = Depends(session_user)):
    if user["id"] == LOCAL_USER["id"]:
        raise HTTPException(400, "This account can't be deleted.")
    if req.confirm_email.strip().lower() != user["email"].strip().lower():
        raise HTTPException(400, "The email you typed doesn't match your account. Nothing was deleted.")
    if _busy_jobs(user["id"]):
        raise HTTPException(409, "You still have videos being made. Wait for them to finish (or fail), then try again.")
    result = admin_data.erase_user(user["id"])
    # Only the random account id is kept in the log -- never the email.
    admin_auth.audit("self_delete", target=user["id"], detail=f"{result['jobs_removed']} items removed", ip="customer")
    response.delete_cookie(SESSION_COOKIE)
    return {"deleted": True, **result}
