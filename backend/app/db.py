"""
Lightweight SQLite-backed job store.

Jobs are stored as a JSON blob keyed by id -- the schema is intentionally
loose (dict) rather than a rigid SQL table, since job records evolve a lot
during the pipeline (script, segments, output path, error, ...). This is
swappable for a real queue (Celery/Redis + Postgres) later without changing
the calling code -- `JobStore` is the only thing that would need to change.
"""

from __future__ import annotations

import hashlib
import secrets
import json
import logging
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Iterator, Optional

from .api_context import current_api_key
from .config import DB_PATH

logger = logging.getLogger("app.db")

_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex  # 128 random bits: media links are the only thing guarding a file, so they must be unguessable


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                batch_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                data TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_batch ON jobs(batch_id)")
        # user_id as its own real column (not just buried in the JSON blob) so quota
        # checks and Library filtering can query it directly instead of loading and
        # JSON-parsing every row -- added via ALTER TABLE rather than in the CREATE
        # above so an existing install's jobs table (predating accounts) upgrades in
        # place instead of needing a fresh database.
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN user_id TEXT")
        except sqlite3.OperationalError:
            pass  # already has the column -- a fresh DB, or already migrated once
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_user ON jobs(user_id, created_at)")

        for table in ("brand_kits", "recipes"):
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {table} (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    data TEXT NOT NULL
                )
                """
            )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                google_sub TEXT UNIQUE NOT NULL,
                email TEXT NOT NULL,
                name TEXT NOT NULL,
                picture TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                disabled INTEGER NOT NULL DEFAULT 0,
                daily_quota INTEGER
            )
            """
        )
        # Credits/referrals columns -- ALTER TABLE (not in the CREATE above) so an
        # existing install's users table upgrades in place, same pattern as jobs.user_id.
        for column, ddl in (
            ("credit_balance", "ALTER TABLE users ADD COLUMN credit_balance INTEGER NOT NULL DEFAULT 0"),
            ("referral_code", "ALTER TABLE users ADD COLUMN referral_code TEXT"),
            ("referred_by", "ALTER TABLE users ADD COLUMN referred_by TEXT"),
            ("referral_reward_granted", "ALTER TABLE users ADD COLUMN referral_reward_granted INTEGER NOT NULL DEFAULT 0"),
            ("stripe_customer_id", "ALTER TABLE users ADD COLUMN stripe_customer_id TEXT"),
            ("paddle_customer_id", "ALTER TABLE users ADD COLUMN paddle_customer_id TEXT"),
        ):
            try:
                conn.execute(ddl)
            except sqlite3.OperationalError:
                pass  # column already exists
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_referral_code ON users(referral_code)")

        # Append-only ledger -- every credit grant/spend/refund is a row here, never an
        # in-place balance edit alone, so a user's balance is always reconstructable/
        # auditable (important once real money is involved) and admin/revenue views
        # can just SUM/filter this table instead of trusting a mutable counter.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS credit_transactions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                delta INTEGER NOT NULL,
                balance_after INTEGER NOT NULL,
                reason TEXT NOT NULL,
                reference TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_credit_tx_user ON credit_transactions(user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_credit_tx_reason ON credit_transactions(reason, created_at)")

        # How many credits each feature costs -- a real table (not hardcoded) so the
        # admin panel can retune pricing without a redeploy. Seeded with defaults on
        # first boot only (INSERT OR IGNORE), never overwritten on restart.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS credit_costs (
                feature_key TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                cost INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # Personal API keys (for AI assistants such as Claude connecting to a user's account). Only a SHA-256
        # hash of the key is stored -- the key itself is shown once, at creation, and can't be recovered.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS api_keys (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                prefix TEXT NOT NULL,
                key_hash TEXT NOT NULL UNIQUE,
                daily_limit INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                last_used_at TEXT,
                revoked_at TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys(user_id)")

        # Daily free credits: one row per job that was (partly) covered by the account's free daily
        # pool, so what is left today is plain arithmetic. job_id is filled in once the job exists (the
        # credits are reserved first so two quick requests can't both spend the same ones) and the row
        # is removed if the job fails, which gives those credits back.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS free_pool_uses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                day TEXT NOT NULL,
                credits INTEGER NOT NULL,
                job_id TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_free_pool_user_day ON free_pool_uses(user_id, day)")

        # Purchasable credit packs -- also admin-editable, also seeded once.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS credit_packages (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                credits INTEGER NOT NULL,
                price_cents INTEGER NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # Real-money purchase records -- kept separate from credit_transactions (which
        # tracks CREDITS in/out, including non-purchase grants like signup/referral
        # bonuses) so revenue analytics can sum actual cents paid without having to
        # guess which ledger rows represent real money.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS purchases (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                package_id TEXT,
                credits INTEGER NOT NULL,
                price_cents INTEGER NOT NULL,
                discount_percent INTEGER NOT NULL DEFAULT 0,
                stripe_session_id TEXT UNIQUE,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        for ddl in (
            "ALTER TABLE purchases ADD COLUMN stripe_payment_intent TEXT",
            "ALTER TABLE purchases ADD COLUMN refunded_at TEXT",
            "ALTER TABLE purchases ADD COLUMN provider TEXT NOT NULL DEFAULT 'stripe'",
            "ALTER TABLE purchases ADD COLUMN refund_source TEXT",
            "ALTER TABLE purchases ADD COLUMN credits_held INTEGER NOT NULL DEFAULT 0",
        ):
            try:
                conn.execute(ddl)
            except sqlite3.OperationalError:
                pass  # column already exists
        conn.execute("CREATE INDEX IF NOT EXISTS idx_purchases_user ON purchases(user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_purchases_created ON purchases(created_at)")

        # Fulfilled Stripe events, by event id -- Stripe's own webhook delivery is
        # at-least-once (it WILL redeliver the same event after a slow/failed response),
        # so without this a retried "payment succeeded" event would credit the same
        # purchase twice. Checked before crediting anything, written after.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stripe_events (
                event_id TEXT PRIMARY KEY,
                processed_at TEXT NOT NULL
            )
            """
        )

        # Small tunable business numbers (signup bonus, referral percentages) that the
        # admin panel can edit live -- a generic key/value table rather than one column
        # per number, so adding a new tunable later doesn't need another migration.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS site_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # Local ownership record for ElevenLabs cloned voices -- ElevenLabs itself has no
        # concept of "which of our app's users made this clone" (one shared ElevenLabs
        # account serves every user of this app), so without this table any signed-in
        # user could list/delete any OTHER user's cloned voice. voice_id is the
        # ElevenLabs-assigned id, not ours.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cloned_voices (
                voice_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cloned_voices_user ON cloned_voices(user_id)")

        # Owner-only admin (services/admin_auth.py): who is signed in to the admin panel, a permanent record of every
        # admin action, and a few small counters (failed-login lockout, last accepted authenticator code).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_sessions (
                token_hash TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                ip TEXT,
                revoked INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                at TEXT NOT NULL,
                action TEXT NOT NULL,
                target TEXT,
                detail TEXT,
                ip TEXT
            )
            """
        )
        conn.execute("CREATE TABLE IF NOT EXISTS admin_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        # There is exactly one admin and it is not an account on the public app: nobody who signs in with Google is an
        # admin any more, whatever an older version of this app may have marked.
        conn.execute("UPDATE users SET is_admin = 0 WHERE is_admin != 0")

        _seed_credit_defaults(conn)


# Defaults seeded once on first boot (INSERT OR IGNORE -- never overwrites a value an
# admin has already changed via the panel). Credit costs are a flat amount per feature
# rather than trying to price each request's actual provider usage: the app doesn't know
# which underlying provider a request will end up using until mid-render (free template
# script vs LLM, free edge-tts vs ElevenLabs, stock photo vs AI image, ...), and credits
# must be checked/deducted upfront before a job is allowed to start at all. Amounts below
# are a starting estimate (roughly: real provider cost x3-5 margin, in cents-ish units
# where 1 credit ~= $0.01 of value to the user) -- expected to be retuned once real usage
# data exists, which is exactly why this is a table and not a constant in code.
_DEFAULT_CREDIT_COSTS = [
    # Videos are priced from what they actually cost us: a small base, plus a per-minute charge
    # when a paid ElevenLabs voice narrates, plus a charge per AI-generated scene image. Free
    # voices + stock footage cost us ~nothing, which is also what the free daily Basic videos
    # use. See services/pricing.py for how a quote is put together.
    ("video", "Video: base price (free voice + stock footage)", 2),
    ("narration_fast", "Premium voice (Fast), per minute of narration", 6),
    ("narration_best", "Premium voice (Best), per minute of narration", 12),
    ("video_ai_image", "Each AI-generated scene image in a video", 2),
    ("music_ai", "AI-composed background music, per minute of video", 12),
    ("image", "Generate an image", 3),
    ("thumbnail", "AI thumbnail", 4),
    ("ai_video", "AI video clip (per 5 seconds, standard quality)", 12),
    ("ai_video_hd", "AI video clip (per 5 seconds, HD)", 24),
    ("image_upscale", "Upscale an image (4x)", 2),
    ("image_remove_bg", "Remove an image background", 4),
    ("avatar", "Avatar (talking-head) video", 40),  # priciest paid provider in the app (D-ID)
    ("lip_sync", "Lip Sync video", 5),  # no API cost (local), still real GPU/CPU compute
    ("slideshow", "Slideshow video", 2),
    ("audio", "Script to Audio with a free voice, per minute", 1),
    ("sound_effect", "Sound effect", 4),
    ("noise_removal", "Noise removal, per minute of audio", 12),
    ("voice_changer", "Voice changer, per minute of audio", 12),
    ("translation", "Translate/dub with a premium voice, per minute of video", 12),
    ("translation_basic", "Translate/dub with a free voice, per minute of video", 4),
    ("repurpose", "Shorts from video (per short)", 5),
    ("voice_clone", "Clone a voice (one-time)", 20),
]

# Prices changed 25 Oct 2026 (see PRICING-PLAN.md). Seeding is INSERT OR IGNORE, so an existing
# database keeps its old numbers; this moves a row to the new price ONLY if it still holds the
# old default -- a value an admin deliberately changed is left alone.
_PRICE_MIGRATIONS = {  # key: (old defaults it may still hold, new price)
    "video": ((10,), 2), "image": ((5,), 3), "thumbnail": ((5,), 4), "ai_video": ((30,), 12), "ai_video_hd": ((60,), 24),
    "image_upscale": ((3,), 2), "image_remove_bg": ((5,), 4), "slideshow": ((5,), 2), "audio": ((3,), 1),
    "sound_effect": ((3,), 4), "noise_removal": ((3, 2), 12), "voice_changer": ((5, 6), 12), "translation": ((10,), 12),
    "repurpose": ((8,), 5),
}

_DEFAULT_CREDIT_PACKAGES = [
    ("starter", "Starter", 100, 499),
    ("popular", "Popular", 550, 1999),
    ("pro", "Pro", 1500, 4999),
]

_DEFAULT_SITE_CONFIG = {
    # Free credits a brand-new account starts with -- enough to actually try the
    # product (roughly 2-3 basic videos) before hitting a paywall.
    "signup_bonus_credits": "15",
    # % of a referred user's first purchase (in credits) granted to the referrer,
    # once that purchase completes -- e.g. referee buys 550 credits -> referrer gets 110.
    "referral_reward_percent": "20",
    # % off a referred user's OWN first purchase (applied as a Stripe coupon at checkout).
    "referral_discount_percent": "15",
    # Free credits every account gets EACH DAY (use-it-or-lose-it, never accumulate). They only pay for
    # tools that cost us nothing but server time -- Basic videos, slideshows, standard-voice audio,
    # shorts, standard-voice translation (see services/pricing.py). Premium extras are always paid.
    "free_daily_credits": "6",
    # A video only counts as "Basic" (and so can use the free daily credits) up to this many seconds.
    "free_basic_max_seconds": "60",
}

_CONFIG_MIGRATIONS = {"signup_bonus_credits": ("25", "15")}


def _seed_credit_defaults(conn: sqlite3.Connection) -> None:
    now = _now()
    for key, label, cost in _DEFAULT_CREDIT_COSTS:
        conn.execute(
            "INSERT OR IGNORE INTO credit_costs (feature_key, label, cost, updated_at) VALUES (?, ?, ?, ?)",
            (key, label, cost, now),
        )
        conn.execute("UPDATE credit_costs SET label = ? WHERE feature_key = ?", (label, key))  # labels aren't admin-editable
    for key, (olds, new) in _PRICE_MIGRATIONS.items():
        for old in olds:
            conn.execute(
                "UPDATE credit_costs SET cost = ?, updated_at = ? WHERE feature_key = ? AND cost = ?", (new, now, key, old)
            )
    for sort_order, (pkg_id, name, credits, price_cents) in enumerate(_DEFAULT_CREDIT_PACKAGES):
        conn.execute(
            "INSERT OR IGNORE INTO credit_packages (id, name, credits, price_cents, active, sort_order, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 1, ?, ?, ?)",
            (pkg_id, name, credits, price_cents, sort_order, now, now),
        )
    for key, value in _DEFAULT_SITE_CONFIG.items():
        conn.execute(
            "INSERT OR IGNORE INTO site_config (key, value, updated_at) VALUES (?, ?, ?)",
            (key, value, now),
        )
    for key, (old, new) in _CONFIG_MIGRATIONS.items():
        conn.execute("UPDATE site_config SET value = ?, updated_at = ? WHERE key = ? AND value = ?", (new, now, key, old))


class JobStore:
    def create(
        self, request: dict, batch_id: Optional[str] = None, category: Optional[str] = None,
        user_id: Optional[str] = None, credits_charged: int = 0,
    ) -> dict:
        job_id = new_id()
        now = _now()
        record = {
            "id": job_id,
            "batch_id": batch_id,
            "user_id": user_id,
            # What this job cost the user up front -- recorded on the job itself (not
            # re-derived from today's price list) so a failure refunds exactly what was
            # actually charged, even if an admin changes pricing in between.
            "credits_charged": credits_charged,
            "credits_refunded": False,
            # Which API key (if any) started this job -- powers the key's daily spending limit.
            "api_key_id": (current_api_key.get() or {}).get("id"),
            "status": "queued",
            "progress": 0,
            "message": "Queued",
            "created_at": now,
            "updated_at": now,
            "request": request,
            # Powers the Library's category filter -- defaults to the video_type already present
            # on normal/batch creation requests; repurpose/translate pass one explicitly since
            # their request payloads don't carry a video_type of their own.
            "category": category or request.get("video_type") or "other",
            "script": None,
            "segments": None,
            "output_url": None,
            "thumbnail_url": None,
            "duration_seconds": None,
            "error": None,
        }
        with _lock, _connect() as conn:
            conn.execute(
                "INSERT INTO jobs (id, batch_id, user_id, created_at, updated_at, data) VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, batch_id, user_id, now, now, json.dumps(record)),
            )
        return record

    def get(self, job_id: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute("SELECT data FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return json.loads(row["data"]) if row else None

    def update(self, job_id: str, **fields) -> Optional[dict]:
        refund: Optional[tuple[str, int]] = None
        with _lock, _connect() as conn:
            row = conn.execute("SELECT data FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            record = json.loads(row["data"])
            record.update(fields)
            record["updated_at"] = _now()
            # A job that ends in "failed" gives back what it cost. The credits_refunded flag
            # is flipped in this same write, so a job reporting "failed" more than once
            # (several code paths can) is still only ever refunded once.
            if (
                fields.get("status") == "failed"
                and record.get("credits_charged")
                and not record.get("credits_refunded")
                and record.get("user_id")
            ):
                record["credits_refunded"] = True
                refund = (record["user_id"], int(record["credits_charged"]))
            conn.execute(
                "UPDATE jobs SET data = ?, updated_at = ? WHERE id = ?",
                (json.dumps(record), record["updated_at"], job_id),
            )
        # Done after the block above closes on purpose: that write holds SQLite's
        # database-wide write lock until it commits, and the refund is a second write.
        if refund:
            try:
                credit_store.grant(refund[0], refund[1], reason="refund", reference=job_id)
            except Exception:  # noqa: BLE001
                logger.exception("Failed to refund %d credits to %s for failed job %s", refund[1], refund[0], job_id)
        if fields.get("status") == "failed":
            try:
                credit_store.release_free_pool(job_id=job_id)  # a failed job gives its free daily credits back too
            except Exception:  # noqa: BLE001
                logger.exception("Failed to release the free-video slot for failed job %s", job_id)
        return record

    def list(self, batch_id: Optional[str] = None, limit: int = 100, user_id: Optional[str] = None) -> list[dict]:
        # user_id=None means "don't filter" (the single-local-user / auth-not-configured
        # case, where every job belongs to the one implicit local user) -- NOT "match
        # rows with a null user_id". Pass an explicit user_id to scope to one account.
        clauses, params = [], []
        if batch_id:
            clauses.append("batch_id = ?")
            params.append(batch_id)
        if user_id:
            clauses.append("user_id = ?")
            params.append(user_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with _connect() as conn:
            rows = conn.execute(
                f"SELECT data FROM jobs {where} ORDER BY created_at DESC LIMIT ?", (*params, limit),
            ).fetchall()
        return [json.loads(r["data"]) for r in rows]

    def count_since(self, user_id: str, since_iso: str) -> int:
        """Jobs a user has created since a given ISO timestamp -- the quota check."""
        with _connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE user_id = ? AND created_at >= ?", (user_id, since_iso),
            ).fetchone()
        return row["n"] if row else 0

    def delete(self, job_id: str) -> bool:
        """Deletes the DB record only -- NOT the rendered media files on disk (those
        live under a per-feature storage dir keyed by job id; the caller, e.g. the
        admin content-moderation endpoint, is responsible for removing them too if
        actually reclaiming disk space matters for that call site)."""
        with _lock, _connect() as conn:
            cur = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        return cur.rowcount > 0

    def count_all(self) -> int:
        with _connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()
        return row["n"] if row else 0


job_store = JobStore()


class SimpleStore:
    """Generic id -> JSON-blob store, same shape as JobStore but for small, flat
    collections (Brand Kits, Recipes) that don't need batch_id/status columns."""

    def __init__(self, table: str):
        self.table = table

    def create(self, data: dict, user_id: Optional[str] = None) -> dict:
        item_id = new_id()
        now = _now()
        record = {"id": item_id, "created_at": now, "updated_at": now, **data, "user_id": user_id}
        with _lock, _connect() as conn:
            conn.execute(
                f"INSERT INTO {self.table} (id, created_at, updated_at, data) VALUES (?, ?, ?, ?)",
                (item_id, now, now, json.dumps(record)),
            )
        return record

    def get(self, item_id: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute(f"SELECT data FROM {self.table} WHERE id = ?", (item_id,)).fetchone()
        return json.loads(row["data"]) if row else None

    def update(self, item_id: str, **fields) -> Optional[dict]:
        with _lock, _connect() as conn:
            row = conn.execute(f"SELECT data FROM {self.table} WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return None
            record = json.loads(row["data"])
            record.update(fields)
            record["updated_at"] = _now()
            conn.execute(
                f"UPDATE {self.table} SET data = ?, updated_at = ? WHERE id = ?",
                (json.dumps(record), record["updated_at"], item_id),
            )
        return record

    def delete(self, item_id: str) -> bool:
        with _lock, _connect() as conn:
            cur = conn.execute(f"DELETE FROM {self.table} WHERE id = ?", (item_id,))
        return cur.rowcount > 0

    def list(self, limit: int = 200, user_id: Optional[str] = None) -> list[dict]:
        # user_id=None means "don't filter" -- same convention as JobStore.list(). Filtered
        # in Python rather than SQL since this table has no real user_id column (it's a
        # small, local, flat collection -- Brand Kits/Recipes, not something queried at scale).
        with _connect() as conn:
            rows = conn.execute(
                f"SELECT data FROM {self.table} ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        records = [json.loads(r["data"]) for r in rows]
        if user_id:
            records = [r for r in records if r.get("user_id") == user_id]
        return records


brand_kit_store = SimpleStore("brand_kits")
recipe_store = SimpleStore("recipes")


def _user_row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["is_admin"] = bool(d["is_admin"])
    d["disabled"] = bool(d["disabled"])
    d["referral_reward_granted"] = bool(d["referral_reward_granted"])
    return d


def _new_referral_code() -> str:
    import secrets
    return secrets.token_hex(4)  # 8 hex chars -- short enough to share, collision-checked below


class UserStore:
    """Real SQL columns, not a JSON blob (unlike JobStore/SimpleStore) -- this table is
    small, has a genuinely fixed shape, and benefits from a real UNIQUE constraint on
    google_sub (the one thing that must never collide) rather than an app-level check."""

    def get_by_google_sub(self, google_sub: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE google_sub = ?", (google_sub,)).fetchone()
        return _user_row_to_dict(row) if row else None

    def get(self, user_id: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user_row_to_dict(row) if row else None

    def get_by_referral_code(self, code: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE referral_code = ?", (code,)).fetchone()
        return _user_row_to_dict(row) if row else None

    def create(
        self, google_sub: str, email: str, name: str, picture: Optional[str], is_admin: bool = False,
        referred_by: Optional[str] = None,
    ) -> dict:
        user_id = new_id()
        now = _now()
        with _lock, _connect() as conn:
            # Retry on the vanishingly unlikely referral_code collision (8 hex chars =
            # 4 billion codes) rather than letting a real signup fail on it.
            for _ in range(5):
                code = _new_referral_code()
                try:
                    conn.execute(
                        "INSERT INTO users (id, google_sub, email, name, picture, created_at, updated_at, "
                        "is_admin, disabled, daily_quota, credit_balance, referral_code, referred_by) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, 0, ?, ?)",
                        (user_id, google_sub, email, name, picture, now, now, int(is_admin), code, referred_by),
                    )
                    break
                except sqlite3.IntegrityError:
                    continue
            else:
                raise RuntimeError("Could not generate a unique referral code")
        return self.get(user_id)

    def update(self, user_id: str, **fields) -> Optional[dict]:
        if not fields:
            return self.get(user_id)
        if "is_admin" in fields:
            fields["is_admin"] = int(bool(fields["is_admin"]))
        if "disabled" in fields:
            fields["disabled"] = int(bool(fields["disabled"]))
        fields["updated_at"] = _now()
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        with _lock, _connect() as conn:
            conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", (*fields.values(), user_id))
        return self.get(user_id)

    def list(self, limit: int = 500) -> list[dict]:
        with _connect() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_user_row_to_dict(r) for r in rows]


user_store = UserStore()


class InsufficientCreditsError(Exception):
    def __init__(self, balance: int, needed: int):
        self.balance = balance
        self.needed = needed
        super().__init__(f"Insufficient credits: have {balance}, need {needed}")


class ApiKeyStore:
    """Personal API keys. Hash-only storage, soft revoke, and a per-key daily spending figure computed from the
    jobs the key started (so refunds for failed jobs automatically free up the limit again)."""

    MAX_ACTIVE_PER_USER = 5

    @staticmethod
    def hash_key(plain: str) -> str:
        return hashlib.sha256(plain.encode("utf-8")).hexdigest()

    def create(self, user_id: str, name: str, daily_limit: int) -> tuple[dict, str]:
        plain = "qv_" + secrets.token_urlsafe(30)
        record = {
            "id": new_id(), "user_id": user_id, "name": name, "prefix": plain[:10], "key_hash": self.hash_key(plain),
            "daily_limit": int(daily_limit), "created_at": _now(), "last_used_at": None, "revoked_at": None,
        }
        with _lock, _connect() as conn:
            active = conn.execute(
                "SELECT COUNT(*) AS n FROM api_keys WHERE user_id = ? AND revoked_at IS NULL", (user_id,)
            ).fetchone()["n"]
            if active >= self.MAX_ACTIVE_PER_USER:
                raise ValueError(f"You can have at most {self.MAX_ACTIVE_PER_USER} active API keys. Revoke one first.")
            conn.execute(
                "INSERT INTO api_keys (id, user_id, name, prefix, key_hash, daily_limit, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (record["id"], user_id, name, record["prefix"], record["key_hash"], record["daily_limit"], record["created_at"]),
            )
        return self._public(record), plain

    @staticmethod
    def _public(record: dict) -> dict:
        return {k: v for k, v in record.items() if k != "key_hash"}

    def find_active(self, plain: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute(
                "SELECT * FROM api_keys WHERE key_hash = ? AND revoked_at IS NULL", (self.hash_key(plain),)
            ).fetchone()
        return self._public(dict(row)) if row else None

    def touch(self, key_id: str) -> None:
        """Records use, at most once a minute so a busy assistant doesn't hammer the database."""
        now = datetime.now(timezone.utc)
        cutoff = (now - timedelta(seconds=60)).isoformat(timespec="seconds")
        with _lock, _connect() as conn:
            conn.execute(
                "UPDATE api_keys SET last_used_at = ? WHERE id = ? AND (last_used_at IS NULL OR last_used_at < ?)",
                (now.isoformat(timespec="seconds"), key_id, cutoff),
            )

    def list_for_user(self, user_id: str) -> list[dict]:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM api_keys WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
            ).fetchall()
        return [self._public(dict(r)) | {"spent_today": self.spent_today(r["id"])} for r in rows]

    def update(self, key_id: str, user_id: str, name: Optional[str] = None, daily_limit: Optional[int] = None) -> Optional[dict]:
        with _lock, _connect() as conn:
            row = conn.execute(
                "SELECT * FROM api_keys WHERE id = ? AND user_id = ? AND revoked_at IS NULL", (key_id, user_id)
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "UPDATE api_keys SET name = ?, daily_limit = ? WHERE id = ?",
                (name if name is not None else row["name"], int(daily_limit) if daily_limit is not None else row["daily_limit"], key_id),
            )
            row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone()
        return self._public(dict(row)) | {"spent_today": self.spent_today(key_id)}

    def revoke(self, key_id: str, user_id: str) -> bool:
        with _lock, _connect() as conn:
            cur = conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL", (_now(), key_id, user_id)
            )
            return cur.rowcount > 0

    def spent_today(self, key_id: str) -> int:
        """Credits taken from the balance today (UTC) by jobs this key started, minus those already refunded."""
        day_start = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00")
        with _connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(json_extract(data, '$.credits_charged')), 0) AS n FROM jobs "
                "WHERE created_at >= ? AND json_extract(data, '$.api_key_id') = ? "
                "AND COALESCE(json_extract(data, '$.credits_refunded'), 0) = 0",
                (day_start, key_id),
            ).fetchone()
        return int(row["n"] or 0)


class CreditStore:
    """The credit ledger (users.credit_balance + the append-only credit_transactions
    log), plus the three small admin-editable config tables (credit_costs,
    credit_packages, site_config) and the real-money purchases record."""

    # --- balance / ledger ----------------------------------------------------------

    def get_balance(self, user_id: str) -> int:
        with _connect() as conn:
            row = conn.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
        return row["credit_balance"] if row else 0

    def grant(self, user_id: str, amount: int, reason: str, reference: Optional[str] = None) -> int:
        """Adds credits (amount must be positive). Returns the new balance."""
        if amount <= 0:
            raise ValueError("grant() amount must be positive -- use deduct() to remove credits")
        return self._apply(user_id, amount, reason, reference)

    def deduct(self, user_id: str, amount: int, reason: str, reference: Optional[str] = None) -> int:
        """Removes credits (amount must be positive). Raises InsufficientCreditsError
        without changing anything if the balance is too low -- checked and applied
        under the same lock so two concurrent spends can't both pass the check against
        a balance that's already been spent by the other."""
        if amount <= 0:
            raise ValueError("deduct() amount must be positive")
        with _lock:
            balance = self.get_balance(user_id)
            if balance < amount:
                raise InsufficientCreditsError(balance, amount)
            return self._apply(user_id, -amount, reason, reference, _already_locked=True)

    def _apply(self, user_id: str, delta: int, reason: str, reference: Optional[str], _already_locked: bool = False) -> int:
        now = _now()
        tx_id = new_id()

        def _do(conn: sqlite3.Connection) -> int:
            row = conn.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise ValueError(f"No such user: {user_id}")
            new_balance = row["credit_balance"] + delta
            conn.execute("UPDATE users SET credit_balance = ?, updated_at = ? WHERE id = ?", (new_balance, now, user_id))
            conn.execute(
                "INSERT INTO credit_transactions (id, user_id, delta, balance_after, reason, reference, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (tx_id, user_id, delta, new_balance, reason, reference, now),
            )
            return new_balance

        if _already_locked:
            with _connect() as conn:
                return _do(conn)
        with _lock, _connect() as conn:
            return _do(conn)

    def list_transactions(self, user_id: Optional[str] = None, limit: int = 200) -> list[dict]:
        with _connect() as conn:
            if user_id:
                rows = conn.execute(
                    "SELECT * FROM credit_transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM credit_transactions ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(r) for r in rows]

    # --- credit costs (admin-editable) ----------------------------------------------

    def get_costs(self) -> list[dict]:
        with _connect() as conn:
            rows = conn.execute("SELECT * FROM credit_costs ORDER BY feature_key").fetchall()
        return [dict(r) for r in rows]

    def get_cost(self, feature_key: str) -> int:
        with _connect() as conn:
            row = conn.execute("SELECT cost FROM credit_costs WHERE feature_key = ?", (feature_key,)).fetchone()
        if row is None:
            raise ValueError(f"No credit cost configured for feature '{feature_key}'")
        return row["cost"]

    def set_cost(self, feature_key: str, cost: int) -> dict:
        with _lock, _connect() as conn:
            conn.execute(
                "UPDATE credit_costs SET cost = ?, updated_at = ? WHERE feature_key = ?",
                (cost, _now(), feature_key),
            )
            row = conn.execute("SELECT * FROM credit_costs WHERE feature_key = ?", (feature_key,)).fetchone()
        if row is None:
            raise ValueError(f"No credit cost configured for feature '{feature_key}'")
        return dict(row)

    # --- free daily credits -----------------------------------------------------------

    @staticmethod
    def _today() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def free_pool_history(self, user_id: str, days: int = 14) -> list[dict]:
        """Free daily credits this account used, one row per day (newest first) -- shown next to the paid activity."""
        since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
        with _connect() as conn:
            rows = conn.execute(
                "SELECT day, SUM(credits) AS credits FROM free_pool_uses WHERE user_id = ? AND day >= ? GROUP BY day ORDER BY day DESC",
                (user_id, since),
            ).fetchall()
        return [dict(r) for r in rows]

    def free_pool_left(self, user_id: str, per_day: int) -> int:
        """Free daily credits still unspent today (the day rolls over at 00:00 UTC)."""
        with _connect() as conn:
            used = conn.execute(
                "SELECT COALESCE(SUM(credits), 0) AS n FROM free_pool_uses WHERE user_id = ? AND day = ?",
                (user_id, self._today()),
            ).fetchone()["n"]
        return max(0, per_day - used)

    def take_free_pool(self, user_id: str, want: int, per_day: int) -> tuple[int, Optional[int]]:
        """Spends up to `want` of today's free credits (whatever is left, if less). Check + spend happen
        under one lock so concurrent requests can't both use the same credits. Returns
        (credits taken, reservation id or None when nothing was taken)."""
        if want <= 0 or per_day <= 0:
            return 0, None
        with _lock, _connect() as conn:
            used = conn.execute(
                "SELECT COALESCE(SUM(credits), 0) AS n FROM free_pool_uses WHERE user_id = ? AND day = ?",
                (user_id, self._today()),
            ).fetchone()["n"]
            take = min(want, max(0, per_day - used))
            if take <= 0:
                return 0, None
            cur = conn.execute(
                "INSERT INTO free_pool_uses (user_id, day, credits) VALUES (?, ?, ?)", (user_id, self._today(), take)
            )
            return take, cur.lastrowid

    def attach_free_pool(self, reservation_id: int, job_id: str) -> None:
        with _lock, _connect() as conn:
            conn.execute("UPDATE free_pool_uses SET job_id = ? WHERE id = ?", (job_id, reservation_id))

    def release_free_pool(self, reservation_id: Optional[int] = None, job_id: Optional[str] = None) -> None:
        """Gives free daily credits back (the job failed, or was never created)."""
        with _lock, _connect() as conn:
            if reservation_id is not None:
                conn.execute("DELETE FROM free_pool_uses WHERE id = ?", (reservation_id,))
            if job_id is not None:
                conn.execute("DELETE FROM free_pool_uses WHERE job_id = ?", (job_id,))

    # --- credit packages (admin-editable) --------------------------------------------

    def get_packages(self, active_only: bool = False) -> list[dict]:
        with _connect() as conn:
            if active_only:
                rows = conn.execute("SELECT * FROM credit_packages WHERE active = 1 ORDER BY sort_order").fetchall()
            else:
                rows = conn.execute("SELECT * FROM credit_packages ORDER BY sort_order").fetchall()
        return [dict(r) | {"active": bool(r["active"])} for r in rows]

    def get_package(self, package_id: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM credit_packages WHERE id = ?", (package_id,)).fetchone()
        return (dict(row) | {"active": bool(row["active"])}) if row else None

    def create_package(self, name: str, credits: int, price_cents: int) -> dict:
        package_id = new_id()
        now = _now()
        with _lock, _connect() as conn:
            next_sort = conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM credit_packages").fetchone()["n"]
            conn.execute(
                "INSERT INTO credit_packages (id, name, credits, price_cents, active, sort_order, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 1, ?, ?, ?)",
                (package_id, name, credits, price_cents, next_sort, now, now),
            )
        return self.get_package(package_id)

    def update_package(self, package_id: str, **fields) -> Optional[dict]:
        if not fields:
            return self.get_package(package_id)
        if "active" in fields:
            fields["active"] = int(bool(fields["active"]))
        fields["updated_at"] = _now()
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        with _lock, _connect() as conn:
            conn.execute(f"UPDATE credit_packages SET {set_clause} WHERE id = ?", (*fields.values(), package_id))
        return self.get_package(package_id)

    # --- site config (admin-editable small numbers) ----------------------------------

    def get_config(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with _connect() as conn:
            row = conn.execute("SELECT value FROM site_config WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def get_config_int(self, key: str, default: int) -> int:
        raw = self.get_config(key)
        return int(raw) if raw is not None else default

    def set_config(self, key: str, value: str) -> None:
        with _lock, _connect() as conn:
            conn.execute(
                "INSERT INTO site_config (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, value, _now()),
            )

    def get_all_config(self) -> dict:
        with _connect() as conn:
            rows = conn.execute("SELECT key, value FROM site_config").fetchall()
        return {r["key"]: r["value"] for r in rows}

    # --- purchases (real money) -------------------------------------------------------

    def record_purchase(
        self, user_id: str, package_id: Optional[str], credits: int, price_cents: int,
        stripe_session_id: str, status: str, discount_percent: int = 0,
        stripe_payment_intent: Optional[str] = None, provider: str = "stripe",
    ) -> dict:
        purchase_id = new_id()
        now = _now()
        with _lock, _connect() as conn:
            conn.execute(
                "INSERT INTO purchases (id, user_id, package_id, credits, price_cents, discount_percent, "
                "stripe_session_id, status, created_at, stripe_payment_intent, provider) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (purchase_id, user_id, package_id, credits, price_cents, discount_percent, stripe_session_id, status, now,
                 stripe_payment_intent, provider),
            )
        return {
            "id": purchase_id, "user_id": user_id, "package_id": package_id, "credits": credits,
            "price_cents": price_cents, "discount_percent": discount_percent,
            "stripe_session_id": stripe_session_id, "status": status, "created_at": now,
        }

    def get_purchase(self, purchase_id: str) -> Optional[dict]:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
        return dict(row) if row else None

    def mark_purchase_refunded(self, purchase_id: str) -> None:
        with _lock, _connect() as conn:
            conn.execute(
                "UPDATE purchases SET status = 'refunded', refunded_at = ? "
                "WHERE id = ? AND status IN ('completed', 'refund_pending')",
                (_now(), purchase_id),
            )

    # --- self-service refund bookkeeping ---------------------------------------------------

    def try_begin_refund(self, purchase_id: str, source: str, held: int) -> bool:
        """Atomically completed -> refund_pending (recording who asked and how many credits are on hold).
        Returns False if someone else already moved it, so only ONE of two simultaneous clicks proceeds."""
        with _lock, _connect() as conn:
            cur = conn.execute(
                "UPDATE purchases SET status = 'refund_pending', refund_source = ?, credits_held = ? "
                "WHERE id = ? AND status = 'completed'", (source, held, purchase_id),
            )
            return cur.rowcount == 1

    def revert_refund(self, purchase_id: str) -> None:
        with _lock, _connect() as conn:
            conn.execute(
                "UPDATE purchases SET status = 'completed', refund_source = NULL, credits_held = 0 "
                "WHERE id = ? AND status = 'refund_pending'", (purchase_id,),
            )

    def clear_credits_held(self, purchase_id: str) -> None:
        with _lock, _connect() as conn:
            conn.execute("UPDATE purchases SET credits_held = 0 WHERE id = ?", (purchase_id,))

    def count_self_service_refunds(self, user_id: str) -> int:
        with _connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM purchases WHERE user_id = ? AND refund_source = 'self' "
                "AND status IN ('refund_pending', 'refunded')", (user_id,),
            ).fetchone()
        return row["n"]

    def set_purchase_status(self, purchase_id: str, status: str) -> None:
        with _lock, _connect() as conn:
            conn.execute("UPDATE purchases SET status = ? WHERE id = ?", (status, purchase_id))

    def is_purchase_recorded(self, stripe_session_id: str) -> bool:
        with _connect() as conn:
            row = conn.execute("SELECT 1 FROM purchases WHERE stripe_session_id = ?", (stripe_session_id,)).fetchone()
        return row is not None

    def list_purchases(self, user_id: Optional[str] = None, limit: int = 200) -> list[dict]:
        with _connect() as conn:
            if user_id:
                rows = conn.execute(
                    "SELECT * FROM purchases WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM purchases ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def revenue_summary(self) -> dict:
        """Aggregate numbers for the admin analytics dashboard."""
        with _connect() as conn:
            total = conn.execute(
                "SELECT COALESCE(SUM(price_cents), 0) AS cents, COUNT(*) AS n FROM purchases WHERE status = 'completed'"
            ).fetchone()
            payers = conn.execute(
                "SELECT COUNT(DISTINCT user_id) AS n FROM purchases WHERE status = 'completed'"
            ).fetchone()
            referral_cost = conn.execute(
                "SELECT COALESCE(SUM(delta), 0) AS n FROM credit_transactions WHERE reason = 'referral_bonus'"
            ).fetchone()
        return {
            "total_revenue_cents": total["cents"],
            "total_purchases": total["n"],
            "paying_users": payers["n"],
            "referral_credits_granted": referral_cost["n"],
        }

    # --- Stripe webhook idempotency ---------------------------------------------------

    def is_event_processed(self, event_id: str) -> bool:
        with _connect() as conn:
            row = conn.execute("SELECT 1 FROM stripe_events WHERE event_id = ?", (event_id,)).fetchone()
        return row is not None

    def mark_event_processed(self, event_id: str) -> None:
        with _lock, _connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO stripe_events (event_id, processed_at) VALUES (?, ?)",
                (event_id, _now()),
            )


credit_store = CreditStore()


api_key_store = ApiKeyStore()
class ClonedVoiceStore:
    """Local ownership record for ElevenLabs cloned voices -- see the table comment in
    init_db() for why this exists at all."""

    def record(self, voice_id: str, user_id: str, name: str) -> None:
        with _lock, _connect() as conn:
            conn.execute(
                "INSERT INTO cloned_voices (voice_id, user_id, name, created_at) VALUES (?, ?, ?, ?)",
                (voice_id, user_id, name, _now()),
            )

    def owner(self, voice_id: str) -> Optional[str]:
        with _connect() as conn:
            row = conn.execute("SELECT user_id FROM cloned_voices WHERE voice_id = ?", (voice_id,)).fetchone()
        return row["user_id"] if row else None

    def list_for_user(self, user_id: str) -> list[str]:
        with _connect() as conn:
            rows = conn.execute("SELECT voice_id FROM cloned_voices WHERE user_id = ?", (user_id,)).fetchall()
        return [r["voice_id"] for r in rows]

    def delete(self, voice_id: str) -> None:
        with _lock, _connect() as conn:
            conn.execute("DELETE FROM cloned_voices WHERE voice_id = ?", (voice_id,))


cloned_voice_store = ClonedVoiceStore()
