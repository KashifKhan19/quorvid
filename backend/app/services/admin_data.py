"""
Numbers and user operations for the owner's admin panel: who spends how many credits, what that costs us, and what is
left over as profit -- plus finding a user, and erasing one completely.

MONEY HONESTY: revenue is real (recorded purchases). What providers charge US per feature is not known to the app, so
the cost side is an ESTIMATE from the unit prices in PRICING-PLAN.md (EST_COST_CENTS_PER_CREDIT below). Replace those
numbers with real ones from the provider bills when you have them. Taxes are handled by Paddle (merchant of record);
the Paddle fee is estimated at 5% + 50 cents per sale.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from typing import Optional

from ..config import BRAND_KITS_DIR, JOBS_DIR
from ..db import _connect, _lock, brand_kit_store, credit_store, job_store, recipe_store, user_store

PADDLE_FEE_PERCENT = 5.0
PADDLE_FEE_FIXED_CENTS = 50

# What each credit spent on a feature costs us in provider fees, in cents. From PRICING-PLAN.md unit prices.
# ESTIMATES -- free-for-us work (stock footage + free voice) is ~0.
EST_COST_CENTS_PER_CREDIT = {
    "video": 0.8, "slideshow": 0.0, "audio": 1.4, "translation": 1.4, "translation_basic": 0.0,
    "image": 1.0, "thumbnail": 0.8, "image_upscale": 1.0, "image_remove_bg": 1.25,
    "ai_video": 0.75, "ai_video_hd": 0.75, "sound_effect": 1.0, "noise_removal": 1.0, "voice_changer": 1.0,
    "repurpose": 0.3, "avatar": 0.5, "lip_sync": 0.0, "voice_clone": 1.0,
}
DEFAULT_COST_CENTS_PER_CREDIT = 1.0
DEFAULT_FIXED_MONTHLY_CENTS = 3500  # server + ElevenLabs plan + small stuff; editable in the panel (site_config)


def _cost_per_credit(feature: str) -> float:
    return EST_COST_CENTS_PER_CREDIT.get(feature, DEFAULT_COST_CENTS_PER_CREDIT)


def fixed_monthly_cents() -> int:
    return credit_store.get_config_int("fixed_monthly_cost_cents", DEFAULT_FIXED_MONTHLY_CENTS)


def paddle_fee_cents(price_cents: int) -> int:
    return round(price_cents * PADDLE_FEE_PERCENT / 100) + PADDLE_FEE_FIXED_CENTS


def _since(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


# ---- per-user stats ---------------------------------------------------------------------------------------------------

def _spend_by_user_feature(conn, since: Optional[str] = None) -> dict[str, dict[str, int]]:
    sql = "SELECT user_id, COALESCE(reference, '') AS feature, -SUM(delta) AS credits FROM credit_transactions WHERE reason = 'spend'"
    args: tuple = ()
    if since:
        sql += " AND created_at >= ?"
        args = (since,)
    sql += " GROUP BY user_id, feature"
    out: dict[str, dict[str, int]] = {}
    for r in conn.execute(sql, args):
        out.setdefault(r["user_id"], {})[r["feature"]] = r["credits"]
    return out


def _est_cost_cents(by_feature: dict[str, int], refunded_credits: int = 0) -> float:
    spent = sum(by_feature.values())
    cost = sum(c * _cost_per_credit(f) for f, c in by_feature.items())
    if refunded_credits and spent:  # failed jobs give credits back, and their provider cost was (mostly) not incurred
        cost -= refunded_credits * (cost / spent)
    return max(cost, 0.0)


def list_users(q: str = "", sort: str = "created", limit: int = 100, offset: int = 0) -> dict:
    with _connect() as conn:
        like = f"%{q.strip().lower()}%"
        where = "WHERE (LOWER(u.email) LIKE ? OR LOWER(u.name) LIKE ? OR u.id LIKE ?)" if q.strip() else ""
        args: tuple = (like, like, like) if q.strip() else ()
        rows = conn.execute(
            f"""
            SELECT u.id, u.email, u.name, u.created_at, u.disabled, u.credit_balance,
              (SELECT COALESCE(SUM(delta), 0) FROM credit_transactions t WHERE t.user_id = u.id AND t.reason = 'purchase') AS bought,
              (SELECT COALESCE(-SUM(delta), 0) FROM credit_transactions t WHERE t.user_id = u.id AND t.reason = 'spend') AS spent,
              (SELECT COALESCE(SUM(delta), 0) FROM credit_transactions t WHERE t.user_id = u.id AND t.reason = 'refund') AS refunded,
              (SELECT COUNT(*) FROM jobs j WHERE j.user_id = u.id) AS jobs,
              (SELECT MAX(created_at) FROM credit_transactions t WHERE t.user_id = u.id) AS last_activity,
              (SELECT COALESCE(SUM(price_cents), 0) FROM purchases p WHERE p.user_id = u.id AND p.status = 'completed') AS paid_cents,
              (SELECT COUNT(*) FROM purchases p WHERE p.user_id = u.id AND p.status = 'completed') AS purchases
            FROM users u {where}
            """,
            args,
        ).fetchall()
        spend = _spend_by_user_feature(conn)
        total = conn.execute(f"SELECT COUNT(*) AS n FROM users u {where}", args).fetchone()["n"]

    users = []
    for r in rows:
        d = dict(r)
        d["disabled"] = bool(d["disabled"])
        d["est_cost_cents"] = round(_est_cost_cents(spend.get(d["id"], {}), d["refunded"]), 1)
        fees = PADDLE_FEE_FIXED_CENTS * d["purchases"] + round(d["paid_cents"] * PADDLE_FEE_PERCENT / 100)
        d["est_profit_cents"] = round(d["paid_cents"] - fees - d["est_cost_cents"], 1)
        users.append(d)
    keys = {
        "created": lambda u: u["created_at"], "spent": lambda u: u["spent"], "paid": lambda u: u["paid_cents"],
        "profit": lambda u: u["est_profit_cents"], "balance": lambda u: u["credit_balance"], "jobs": lambda u: u["jobs"],
        "active": lambda u: u["last_activity"] or "",
    }
    users.sort(key=keys.get(sort, keys["created"]), reverse=True)
    return {"total": total, "users": users[offset:offset + limit]}


def user_detail(user_id: str) -> Optional[dict]:
    user = user_store.get(user_id)
    if user is None:
        return None
    with _connect() as conn:
        spend = _spend_by_user_feature(conn).get(user_id, {})
        refunded = conn.execute(
            "SELECT COALESCE(SUM(delta), 0) AS n FROM credit_transactions WHERE user_id = ? AND reason = 'refund'", (user_id,)
        ).fetchone()["n"]
        grants = {
            r["reason"]: r["n"]
            for r in conn.execute(
                "SELECT reason, SUM(delta) AS n FROM credit_transactions WHERE user_id = ? AND delta > 0 GROUP BY reason", (user_id,)
            )
        }
        keys = [dict(r) for r in conn.execute(
            "SELECT id, name, prefix, daily_limit, created_at, last_used_at, revoked_at FROM api_keys WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        )]
        voices = conn.execute("SELECT COUNT(*) AS n FROM cloned_voices WHERE user_id = ?", (user_id,)).fetchone()["n"]
        job_count = conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE user_id = ?", (user_id,)).fetchone()["n"]
    purchases = credit_store.list_purchases(user_id, limit=200)
    paid = sum(p["price_cents"] for p in purchases if p["status"] == "completed")
    fees = sum(paddle_fee_cents(p["price_cents"]) for p in purchases if p["status"] == "completed")
    est_cost = round(_est_cost_cents(spend, refunded), 1)
    jobs = job_store.list(limit=60, user_id=user_id)
    return {
        "user": {k: user[k] for k in ("id", "email", "name", "picture", "created_at", "updated_at", "disabled", "credit_balance", "referral_code", "referred_by", "daily_quota")},
        "stats": {
            "credits_spent": sum(spend.values()), "credits_refunded": refunded, "paid_cents": paid, "est_fees_cents": fees,
            "est_cost_cents": est_cost, "est_profit_cents": round(paid - fees - est_cost, 1), "job_count": job_count,
            "free_credits_received": sum(v for k, v in grants.items() if k in ("signup_bonus", "referral_bonus")),
        },
        "spend_by_feature": sorted(
            ({"feature": f, "credits": c, "est_cost_cents": round(c * _cost_per_credit(f), 1)} for f, c in spend.items()),
            key=lambda x: -x["credits"],
        ),
        "grants_by_reason": grants,
        "transactions": credit_store.list_transactions(user_id, limit=100),
        "purchases": purchases,
        "jobs": [job_summary(j) for j in jobs],
        "api_keys": keys,
        "cloned_voices": voices,
    }


def job_summary(job: dict, email_by_id: Optional[dict] = None) -> dict:
    req = job.get("request") or {}
    snippet = req.get("title") or req.get("topic") or req.get("prompt") or req.get("script") or ""
    return {
        "id": job["id"], "user_id": job.get("user_id"), "email": (email_by_id or {}).get(job.get("user_id"), ""),
        "category": job.get("category"), "kind": req.get("kind"), "status": job.get("status"),
        "created_at": job.get("created_at"), "credits_charged": job.get("credits_charged", 0),
        "title": str(snippet)[:160], "text": str(req.get("script") or req.get("topic") or req.get("prompt") or "")[:600],
        "output_url": job.get("output_url"), "thumbnail_url": job.get("thumbnail_url"),
        "duration_seconds": job.get("duration_seconds"), "error": job.get("error"),
    }


def list_jobs(user_id: str = "", q: str = "", status: str = "", limit: int = 100) -> list[dict]:
    jobs = job_store.list(limit=2000 if (q or status) else limit, user_id=user_id or None)
    emails = {u["id"]: u["email"] for u in user_store.list(limit=100000)}
    out = []
    needle = q.strip().lower()
    for j in jobs:
        s = job_summary(j, emails)
        if status and s["status"] != status:
            continue
        if needle and needle not in (s["title"] + " " + s["text"] + " " + s["email"]).lower():
            continue
        out.append(s)
        if len(out) >= limit:
            break
    return out


# ---- overview -------------------------------------------------------------------------------------------------------

def _day_range(days: int) -> list[str]:
    today = datetime.now(timezone.utc).date()
    return [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]


def overview(days: int = 30) -> dict:
    days = max(7, min(days, 365))
    since = _since(days)
    with _connect() as conn:
        def one(sql, args=()):
            return conn.execute(sql, args).fetchone()[0] or 0

        def series(sql, args=()):
            return {r[0]: r[1] for r in conn.execute(sql, args)}

        sales = conn.execute(
            "SELECT price_cents FROM purchases WHERE status = 'completed' AND created_at >= ?", (since,)
        ).fetchall()
        gross = sum(r["price_cents"] for r in sales)
        fees = sum(paddle_fee_cents(r["price_cents"]) for r in sales)
        refunds = conn.execute(
            "SELECT COALESCE(SUM(price_cents), 0), COUNT(*) FROM purchases WHERE status = 'refunded' AND created_at >= ?", (since,)
        ).fetchone()
        spend = _spend_by_user_feature(conn, since)
        refunded_credits = one("SELECT SUM(delta) FROM credit_transactions WHERE reason = 'refund' AND created_at >= ?", (since,))
        free_granted = one("SELECT SUM(delta) FROM credit_transactions WHERE reason IN ('signup_bonus','referral_bonus') AND created_at >= ?", (since,))

        by_feature: dict[str, int] = {}
        for per_user in spend.values():
            for f, c in per_user.items():
                by_feature[f] = by_feature.get(f, 0) + c
        est_variable = round(_est_cost_cents(by_feature, refunded_credits), 1)
        fixed = round(fixed_monthly_cents() * days / 30)
        net = gross - fees
        job_status = {r[0]: r[1] for r in conn.execute(
            "SELECT json_extract(data, '$.status'), COUNT(*) FROM jobs WHERE created_at >= ? GROUP BY 1", (since,))}
        day = lambda col: f"substr({col}, 1, 10)"  # noqa: E731
        rev_s = series(f"SELECT {day('created_at')}, SUM(price_cents) FROM purchases WHERE status = 'completed' AND created_at >= ? GROUP BY 1", (since,))
        spent_s = series(f"SELECT {day('created_at')}, -SUM(delta) FROM credit_transactions WHERE reason = 'spend' AND created_at >= ? GROUP BY 1", (since,))
        users_s = series(f"SELECT {day('created_at')}, COUNT(*) FROM users WHERE created_at >= ? GROUP BY 1", (since,))
        jobs_s = series(f"SELECT {day('created_at')}, COUNT(*) FROM jobs WHERE created_at >= ? GROUP BY 1", (since,))
        active = one("SELECT COUNT(DISTINCT user_id) FROM credit_transactions WHERE reason = 'spend' AND created_at >= ?", (_since(7),))
        total_users = one("SELECT COUNT(*) FROM users")
        paying = one("SELECT COUNT(DISTINCT user_id) FROM purchases WHERE status = 'completed'")
        balances = one("SELECT SUM(credit_balance) FROM users")
        all_gross = one("SELECT SUM(price_cents) FROM purchases WHERE status = 'completed'")
        top = list_users_top(conn, since)

    labels = _day_range(days)
    return {
        "period_days": days,
        "money": {
            "gross_cents": gross, "paddle_fees_cents": fees, "net_cents": net, "refunded_cents": refunds[0], "refund_count": refunds[1],
            "est_provider_cost_cents": est_variable, "fixed_costs_cents": fixed,
            "est_profit_cents": round(net - est_variable - fixed, 1), "sales_count": len(sales),
            "all_time_gross_cents": all_gross,
        },
        "users": {"total": total_users, "paying": paying, "active_7d": active, "new_in_period": sum(users_s.values()), "credits_outstanding": balances},
        "credits": {"spent": sum(by_feature.values()), "refunded": refunded_credits, "free_granted": free_granted},
        "by_feature": sorted(
            ({"feature": f, "credits": c, "est_cost_cents": round(c * _cost_per_credit(f), 1)} for f, c in by_feature.items()),
            key=lambda x: -x["credits"],
        ),
        "jobs": {"by_status": job_status, "total": sum(job_status.values())},
        "series": {
            "days": labels,
            "revenue_cents": [rev_s.get(d, 0) for d in labels], "credits_spent": [spent_s.get(d, 0) for d in labels],
            "new_users": [users_s.get(d, 0) for d in labels], "jobs": [jobs_s.get(d, 0) for d in labels],
        },
        "top_users": top,
        "fixed_monthly_cost_cents": fixed_monthly_cents(),
        "assumptions": "Revenue is real. Provider costs are estimates from unit prices; edit them with real bills when you have them.",
    }


def list_users_top(conn, since: str, n: int = 8) -> list[dict]:
    spend = _spend_by_user_feature(conn, since)
    paid = {r["user_id"]: r["c"] for r in conn.execute(
        "SELECT user_id, SUM(price_cents) AS c FROM purchases WHERE status = 'completed' AND created_at >= ? GROUP BY user_id", (since,))}
    emails = {r["id"]: r["email"] for r in conn.execute("SELECT id, email FROM users")}
    rows = []
    for uid, feats in spend.items():
        if uid not in emails:
            continue
        credits = sum(feats.values())
        cost = round(_est_cost_cents(feats), 1)
        rows.append({"user_id": uid, "email": emails[uid], "credits_spent": credits, "paid_cents": paid.get(uid, 0), "est_cost_cents": cost,
                     "est_profit_cents": round(paid.get(uid, 0) - cost, 1)})
    rows.sort(key=lambda r: -r["credits_spent"])
    return rows[:n]


def system_health() -> dict:
    total, used, free = shutil.disk_usage(str(JOBS_DIR))
    return {"disk_total_gb": round(total / 1e9, 1), "disk_used_gb": round(used / 1e9, 1), "disk_free_gb": round(free / 1e9, 1)}


# ---- erase a user completely ------------------------------------------------------------------------------------------

def erase_user(user_id: str) -> dict:
    """Deletes the account and everything it made (videos and their files, brand kits, keys, recipes, saved voices).
    Kept on purpose: the payment records and the credit ledger -- they hold only the random account id (no name, email
    or content) and the privacy policy says payment records are kept for legal/accounting reasons."""
    from .media_cleanup import delete_job_files

    user = user_store.get(user_id)
    if user is None:
        raise ValueError("user not found")
    removed_jobs = 0
    for job in job_store.list(limit=1_000_000, user_id=user_id):
        delete_job_files(job)
        job_store.delete(job["id"])
        removed_jobs += 1
    kits = 0
    for kit in brand_kit_store.list(limit=100000, user_id=user_id):
        if kit["id"].isalnum():
            shutil.rmtree(BRAND_KITS_DIR / kit["id"], ignore_errors=True)
        brand_kit_store.delete(kit["id"])
        kits += 1
    for recipe in recipe_store.list(limit=100000, user_id=user_id):
        recipe_store.delete(recipe["id"])
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM api_keys WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM free_pool_uses WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM cloned_voices WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE users SET referred_by = NULL WHERE referred_by = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return {"jobs_removed": removed_jobs, "brand_kits_removed": kits}
