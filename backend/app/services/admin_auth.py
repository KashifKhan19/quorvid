"""
Owner-only admin sign-in. There is exactly ONE admin (the owner) and no code anywhere that can create another.

Layers, outermost first (each one alone is enough to stop a stranger; they are stacked on purpose):
  1. Network: the admin addresses are not served to the public internet. They live on a private port that is only
     reachable through an SSH tunnel (needs the owner's private key). The public proxies (Caddy, nginx) also refuse them.
  2. Code: any request that carries a proxy header (X-Forwarded-For & co., which every public request has) is answered
     "not found" -- so even a proxy misconfiguration cannot expose the admin.
  3. Sign-in needs BOTH a password and a current 6-digit code from the owner's authenticator app. Wrong attempts lock the
     sign-in for 30 minutes; each authenticator code works once.
  4. The session is a random token (only its hash is stored), expires after 20 minutes idle / 8 hours total, and signing
     in again ends every older session.
  5. Every sign-in attempt and every change is written to a permanent audit log.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request

from ..config import Settings, get_settings
from ..db import _connect, _lock, _now

IDLE_MINUTES = 20
MAX_SESSION_HOURS = 8
MAX_FAILURES = 5
LOCK_MINUTES = 30
TOKEN_PREFIX = "qva_"

# Headers a public request always carries after going through a proxy. The private admin port gets none of them.
_PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "forwarded", "cf-connecting-ip", "via")

ADMIN_IDENTITY = {"id": "owner", "email": "owner", "name": "Owner", "is_admin": True}


# ---- password (scrypt) -----------------------------------------------------------------------------------------------

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, maxmem=64 * 1024 * 1024)
    # ":" not "$": Docker Compose treats "$..." inside .env files as a variable and silently blanks it.
    return f"scrypt:{_SCRYPT_N}:{_SCRYPT_R}:{_SCRYPT_P}:{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$" if "$" in stored else ":")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p), maxmem=64 * 1024 * 1024,
        )
        return hmac.compare_digest(digest, bytes.fromhex(digest_hex))
    except Exception:  # noqa: BLE001 -- a malformed stored value simply never matches
        return False


# ---- authenticator code (TOTP, RFC 6238: SHA-1, 30 s, 6 digits) -------------------------------------------------------

def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_at(secret: str, counter: int) -> str:
    key = base64.b32decode(secret.upper() + "=" * ((-len(secret)) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{value:06d}"


def totp_uri(secret: str, account: str = "owner", issuer: str = "Quorvid Admin") -> str:
    from urllib.parse import quote
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def check_totp(secret: str, code: str, now: Optional[float] = None) -> Optional[int]:
    """The 30-second step the code belongs to (this one and the neighbours, for clock drift), or None if it's wrong."""
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return None
    current = int((now if now is not None else time.time()) // 30)
    matched = None
    for step in (current - 1, current, current + 1):  # no early exit: same work whether or not it matches
        if hmac.compare_digest(_totp_at(secret, step), code):
            matched = step
    return matched


# ---- small persistent state (lockout, last used code) ----------------------------------------------------------------

def _state_get(key: str, default: str = "") -> str:
    with _connect() as conn:
        row = conn.execute("SELECT value FROM admin_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def _state_set(key: str, value: str) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO admin_state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


# ---- audit log -------------------------------------------------------------------------------------------------------

def audit(action: str, target: str = "", detail: str = "", ip: str = "") -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO admin_audit (at, action, target, detail, ip) VALUES (?, ?, ?, ?, ?)",
            (_now(), action, target[:200], detail[:1000], ip[:64]),
        )


def list_audit(limit: int = 200) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM admin_audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---- sessions --------------------------------------------------------------------------------------------------------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _create_session(ip: str) -> str:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    now = _now()
    with _lock, _connect() as conn:
        conn.execute("UPDATE admin_sessions SET revoked = 1 WHERE revoked = 0")  # signing in ends every older session
        conn.execute(
            "INSERT INTO admin_sessions (token_hash, created_at, last_seen, ip, revoked) VALUES (?, ?, ?, ?, 0)",
            (_hash_token(token), now, now, ip[:64]),
        )
    return token


def _session_valid(token: str, touch: bool = True) -> bool:
    if not token.startswith(TOKEN_PREFIX):
        return False
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM admin_sessions WHERE token_hash = ?", (_hash_token(token),)).fetchone()
        if row is None or row["revoked"]:
            return False
        now = datetime.now(timezone.utc)
        if now - _parse(row["last_seen"]) > timedelta(minutes=IDLE_MINUTES) or now - _parse(row["created_at"]) > timedelta(hours=MAX_SESSION_HOURS):
            conn.execute("UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?", (row["token_hash"],))
            return False
        if touch:
            conn.execute("UPDATE admin_sessions SET last_seen = ? WHERE token_hash = ?", (_now(), row["token_hash"]))
    return True


def revoke_all_sessions() -> None:
    with _lock, _connect() as conn:
        conn.execute("UPDATE admin_sessions SET revoked = 1 WHERE revoked = 0")


# ---- request gates ---------------------------------------------------------------------------------------------------

def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _not_found() -> HTTPException:
    return HTTPException(404, "Not Found")  # same answer as an address that does not exist


def ensure_private_request(request: Request, settings: Optional[Settings] = None) -> None:
    """Gate 1+2: admin switched on, and the request came straight to the private port (no public proxy in between)."""
    settings = settings or get_settings()
    if not settings.ADMIN_ENABLED or not settings.ADMIN_PASSWORD_HASH or not settings.ADMIN_TOTP_SECRET:
        raise _not_found()
    if any(h in request.headers for h in _PROXY_HEADERS):
        raise _not_found()


def require_admin(request: Request) -> dict:
    """Dependency for every /api/admin endpoint: private request + a live admin session."""
    ensure_private_request(request)
    header = request.headers.get("authorization", "")
    token = header.removeprefix("Bearer ").strip() if header.startswith("Bearer ") else ""
    if not token or not _session_valid(token):
        raise HTTPException(401, "Sign in to the admin panel.")
    return ADMIN_IDENTITY


def login(request: Request, password: str, code: str) -> str:
    """Checks password + authenticator code together, applies the lockout, returns a new session token."""
    settings = get_settings()
    ensure_private_request(request, settings)
    ip = client_ip(request)

    locked_until = _state_get("locked_until")
    if locked_until and datetime.now(timezone.utc) < _parse(locked_until):
        audit("login_blocked_locked", ip=ip)
        raise HTTPException(429, "Too many wrong attempts. Sign-in is locked for a while.")

    password_ok = verify_password(password or "", settings.ADMIN_PASSWORD_HASH)
    step = check_totp(settings.ADMIN_TOTP_SECRET, code)
    last_step = int(_state_get("last_totp_step", "0") or 0)
    fresh = step is not None and step > last_step  # each authenticator code works once

    if not (password_ok and fresh):
        failures = int(_state_get("failures", "0") or 0) + 1
        _state_set("failures", str(failures))
        if failures >= MAX_FAILURES:
            _state_set("locked_until", (datetime.now(timezone.utc) + timedelta(minutes=LOCK_MINUTES)).isoformat())
            _state_set("failures", "0")
            audit("login_locked", detail=f"{MAX_FAILURES} wrong attempts", ip=ip)
        else:
            audit("login_failed", detail=f"password_ok={password_ok} code_ok={step is not None}", ip=ip)
        raise HTTPException(401, "Sign-in failed.")  # never says which part was wrong

    _state_set("last_totp_step", str(step))
    _state_set("failures", "0")
    _state_set("locked_until", "")
    token = _create_session(ip)
    audit("login_ok", ip=ip)
    return token


def logout(token: str, ip: str = "") -> None:
    with _lock, _connect() as conn:
        conn.execute("UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?", (_hash_token(token),))
    audit("logout", ip=ip)
