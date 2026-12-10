"""
The owner's admin panel API (/api/admin/*) and the panel's own web files (/admin/*).

Everything here is owner-only and private-port-only -- see services/admin_auth.py for the layers that guarantee that.
Every endpoint except /login depends on require_admin, and every change is written to the audit log.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import InsufficientCreditsError, credit_store, user_store
from ..deps import require_admin
from ..models import AdminCreateCreditPackageRequest, AdminCreditCostUpdate, AdminCreditPackageUpdate, AdminSiteConfigUpdate
from ..services import admin_auth, admin_data

router = APIRouter(prefix="/api/admin", tags=["admin"])
ui_router = APIRouter(tags=["admin-ui"])

MAX_CREDIT_ADJUST = 100_000


class LoginRequest(BaseModel):
    password: str = Field(..., max_length=200)
    code: str = Field(..., max_length=12)


class SuspendRequest(BaseModel):
    suspended: bool
    reason: str = Field("", max_length=200)


class CreditsRequest(BaseModel):
    delta: int = Field(..., description="Positive adds credits, negative removes them.")
    reason: str = Field(..., min_length=3, max_length=200)


class EraseRequest(BaseModel):
    confirm_email: str = Field(..., max_length=320)


class FinanceSettings(BaseModel):
    fixed_monthly_cost_cents: int = Field(..., ge=0, le=100_000_000)


def _ip(request: Request) -> str:
    return admin_auth.client_ip(request)


# ---- sign-in ---------------------------------------------------------------------------------------------------------

@router.post("/login")
async def login(req: LoginRequest, request: Request):
    token = admin_auth.login(request, req.password, req.code)
    return {"token": token, "idle_minutes": admin_auth.IDLE_MINUTES}


@router.post("/logout")
async def logout(request: Request, _: dict = Depends(require_admin)):
    header = request.headers.get("authorization", "")
    admin_auth.logout(header.removeprefix("Bearer ").strip(), ip=_ip(request))
    return {"ok": True}


@router.get("/session")
async def session(_: dict = Depends(require_admin)):
    settings = get_settings()
    return {
        "ok": True, "idle_minutes": admin_auth.IDLE_MINUTES, "max_hours": admin_auth.MAX_SESSION_HOURS,
        "media_base": settings.FRONTEND_URL.rstrip("/"), "payments": settings.payment_provider,
        "paddle_environment": settings.PADDLE_ENVIRONMENT if settings.payment_provider == "paddle" else None,
    }


# ---- overview & analytics --------------------------------------------------------------------------------------------

@router.get("/overview")
async def overview(days: int = 30, _: dict = Depends(require_admin)):
    from ..services import paddle

    settings = get_settings()
    if settings.payment_provider == "paddle":
        try:
            await paddle.sync_pending_refunds(settings)  # make sure decided refunds are reflected in the numbers
        except Exception:  # noqa: BLE001 -- numbers still show; the provider may just be unreachable
            pass
    return {**admin_data.overview(days), "health": admin_data.system_health()}


@router.get("/finance/settings")
async def get_finance_settings(_: dict = Depends(require_admin)):
    return {"fixed_monthly_cost_cents": admin_data.fixed_monthly_cents()}


@router.put("/finance/settings")
async def set_finance_settings(req: FinanceSettings, request: Request, _: dict = Depends(require_admin)):
    credit_store.set_config("fixed_monthly_cost_cents", str(req.fixed_monthly_cost_cents))
    admin_auth.audit("finance_settings", detail=f"fixed monthly costs = {req.fixed_monthly_cost_cents} cents", ip=_ip(request))
    return {"fixed_monthly_cost_cents": req.fixed_monthly_cost_cents}


# ---- users -----------------------------------------------------------------------------------------------------------

@router.get("/users")
async def users(q: str = "", sort: str = "created", limit: int = 100, offset: int = 0, _: dict = Depends(require_admin)):
    return admin_data.list_users(q=q, sort=sort, limit=max(1, min(limit, 500)), offset=max(0, offset))


@router.get("/users/{user_id}")
async def user(user_id: str, _: dict = Depends(require_admin)):
    detail = admin_data.user_detail(user_id)
    if detail is None:
        raise HTTPException(404, "User not found.")
    return detail


@router.post("/users/{user_id}/suspend")
async def suspend(user_id: str, req: SuspendRequest, request: Request, _: dict = Depends(require_admin)):
    target = user_store.get(user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    user_store.update(user_id, disabled=req.suspended)
    admin_auth.audit("suspend" if req.suspended else "unsuspend", target=target["email"], detail=req.reason, ip=_ip(request))
    return {"user_id": user_id, "disabled": req.suspended}


@router.post("/users/{user_id}/credits")
async def adjust_credits(user_id: str, req: CreditsRequest, request: Request, _: dict = Depends(require_admin)):
    target = user_store.get(user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    if req.delta == 0 or abs(req.delta) > MAX_CREDIT_ADJUST:
        raise HTTPException(400, f"Enter a non-zero amount of at most {MAX_CREDIT_ADJUST:,} credits.")
    reference = f"admin:{req.reason}"
    try:
        if req.delta > 0:
            balance = credit_store.grant(user_id, req.delta, reason="admin_adjustment", reference=reference)
        else:
            balance = credit_store.deduct(user_id, -req.delta, reason="admin_adjustment", reference=reference)
    except InsufficientCreditsError as exc:
        raise HTTPException(400, f"Can't remove {-req.delta} credits - this account only has {exc.balance}.") from exc
    admin_auth.audit("credits", target=target["email"], detail=f"{req.delta:+d} credits: {req.reason}", ip=_ip(request))
    return {"user_id": user_id, "balance": balance}


@router.post("/users/{user_id}/erase")
async def erase(user_id: str, req: EraseRequest, request: Request, _: dict = Depends(require_admin)):
    target = user_store.get(user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    if req.confirm_email.strip().lower() != target["email"].strip().lower():
        raise HTTPException(400, "The email you typed doesn't match this account. Nothing was deleted.")
    result = admin_data.erase_user(user_id)
    admin_auth.audit(
        "erase_user", target=target["email"],
        detail=f"{result['jobs_removed']} videos/files removed, {result['brand_kits_removed']} brand kits", ip=_ip(request),
    )
    return {"erased": True, **result}


# ---- money -----------------------------------------------------------------------------------------------------------

@router.get("/purchases")
async def purchases(limit: int = 100, _: dict = Depends(require_admin)):
    emails = {u["id"]: u["email"] for u in user_store.list(limit=100000)}
    rows = credit_store.list_purchases(limit=max(1, min(limit, 500)))
    return [{**p, "email": emails.get(p["user_id"], "(deleted account)"), "est_fee_cents": admin_data.paddle_fee_cents(p["price_cents"])} for p in rows]


@router.post("/purchases/{purchase_id}/refund")
async def refund_purchase(purchase_id: str, request: Request, _: dict = Depends(require_admin)):
    """Full refund for a purchase + credit clawback, via whichever provider took the payment.
    (Paddle refunds are approved asynchronously -- calling this again on a pending refund re-checks it.)"""
    from ..services import billing, paddle

    settings = get_settings()
    if not settings.billing_configured:
        raise HTTPException(400, "Billing isn't configured.")
    purchase = credit_store.get_purchase(purchase_id)
    if purchase is None:
        raise HTTPException(404, "Purchase not found.")
    admin_auth.audit("refund", target=purchase_id, detail=f"{purchase['price_cents']} cents, {purchase['credits']} credits", ip=_ip(request))
    try:
        if purchase.get("provider") == "paddle":
            return await paddle.refund_purchase(settings, purchase)
        return billing.refund_purchase(settings, purchase_id)
    except billing.BillingError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 -- provider SDK errors; surfaced to the admin only
        raise HTTPException(502, f"The payment provider refused the refund: {exc}") from exc


# ---- pricing & config ------------------------------------------------------------------------------------------------

@router.get("/pricing/costs")
async def list_credit_costs(_: dict = Depends(require_admin)):
    return credit_store.get_costs()


@router.patch("/pricing/costs/{feature_key}")
async def update_credit_cost(feature_key: str, req: AdminCreditCostUpdate, request: Request, _: dict = Depends(require_admin)):
    try:
        result = credit_store.set_cost(feature_key, req.cost)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    admin_auth.audit("price_change", target=feature_key, detail=f"cost = {req.cost} credits", ip=_ip(request))
    return result


@router.get("/pricing/packages")
async def list_all_packages(_: dict = Depends(require_admin)):
    return credit_store.get_packages(active_only=False)


@router.post("/pricing/packages")
async def create_package(req: AdminCreateCreditPackageRequest, request: Request, _: dict = Depends(require_admin)):
    admin_auth.audit("package_create", target=req.name, detail=f"{req.credits} credits for {req.price_cents} cents", ip=_ip(request))
    return credit_store.create_package(req.name, req.credits, req.price_cents)


@router.patch("/pricing/packages/{package_id}")
async def update_package(package_id: str, req: AdminCreditPackageUpdate, request: Request, _: dict = Depends(require_admin)):
    fields = {k: getattr(req, k) for k in req.model_fields_set}
    updated = credit_store.update_package(package_id, **fields)
    if updated is None:
        raise HTTPException(404, "package not found")
    admin_auth.audit("package_update", target=package_id, detail=str(fields), ip=_ip(request))
    return updated


@router.get("/pricing/config")
async def get_site_config(_: dict = Depends(require_admin)):
    return credit_store.get_all_config()


@router.patch("/pricing/config")
async def update_site_config(req: AdminSiteConfigUpdate, request: Request, _: dict = Depends(require_admin)):
    changed = {}
    for key in req.model_fields_set:
        value = getattr(req, key)
        credit_store.set_config(key, str(value))
        changed[key] = value
    admin_auth.audit("config_change", detail=str(changed), ip=_ip(request))
    return credit_store.get_all_config()


# ---- content moderation ----------------------------------------------------------------------------------------------

@router.get("/jobs")
async def list_jobs(user_id: str = "", q: str = "", status: str = "", limit: int = 100, _: dict = Depends(require_admin)):
    return admin_data.list_jobs(user_id=user_id, q=q, status=status, limit=max(1, min(limit, 300)))


@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str, request: Request, reason: str = "", _: dict = Depends(require_admin)):
    from ..db import job_store
    from ..services.media_cleanup import delete_job_files

    record = job_store.get(job_id)
    if record is None:
        raise HTTPException(404, "job not found")
    delete_job_files(record)  # the files go too, not just the database row
    job_store.delete(job_id)
    owner = user_store.get(record.get("user_id") or "")
    admin_auth.audit("remove_content", target=job_id, detail=f"owner={owner['email'] if owner else '?'} reason={reason[:200]}", ip=_ip(request))
    return {"deleted": job_id}


# ---- audit log -------------------------------------------------------------------------------------------------------

@router.get("/audit")
async def audit_log(limit: int = 300, _: dict = Depends(require_admin)):
    return admin_auth.list_audit(limit=max(1, min(limit, 1000)))


# ---- the panel's own web files (served only on the private port) -------------------------------------------------------

UI_DIR = Path(__file__).resolve().parents[2] / "admin_ui"
_UI_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; media-src 'self' https:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Robots-Tag": "noindex, nofollow",
}


@ui_router.get("/admin", include_in_schema=False)
@ui_router.get("/admin/{path:path}", include_in_schema=False)
async def admin_ui(request: Request, path: str = ""):
    admin_auth.ensure_private_request(request)
    root = UI_DIR.resolve()
    target = (root / path).resolve() if path else root / "index.html"
    if not target.is_relative_to(root) or not target.is_file():
        target = root / "index.html"  # single-page app: unknown paths show the app
    if not target.is_file():
        raise HTTPException(404, "Not Found")
    media_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    return FileResponse(target, media_type=media_type, headers=_UI_HEADERS)
