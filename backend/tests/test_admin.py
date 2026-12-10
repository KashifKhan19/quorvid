"""Owner-only admin: unreachable unless switched on AND coming straight to the private port; password + authenticator code;
lockout; one-time codes; session expiry; analytics numbers; credit changes; suspend; full erase; audit log."""
import pathlib, tempfile, time
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()

from fastapi.testclient import TestClient
from app.main import app
import app.config as config
from app.services import admin_auth as aa

S = config.get_settings()
SECRET = aa.new_totp_secret()
PASSWORD = "correct horse battery staple 42"
c = TestClient(app, raise_server_exceptions=False)


def code(offset=0):
    return aa._totp_at(SECRET, int(time.time() // 30) + offset)


def login(pw=PASSWORD, cd=None, headers=None):
    from app import rate_limit
    rate_limit._buckets.clear()            # the per-address request limiter is tested elsewhere; here we test the lockout
    return c.post("/api/admin/login", json={"password": pw, "code": cd if cd is not None else code()}, headers=headers or {})


# 1) off by default: every admin address looks like it does not exist
assert S.ADMIN_ENABLED is False
for path in ("/api/admin/overview", "/api/admin/users", "/admin", "/admin/"):
    assert c.get(path).status_code == 404, path
assert login().status_code == 404
print("1 admin switched off (default): every admin address answers 404")

# switch on
S.ADMIN_ENABLED, S.ADMIN_PASSWORD_HASH, S.ADMIN_TOTP_SECRET = True, aa.hash_password(PASSWORD), SECRET

# 2) anything that came through a public proxy is refused, even with perfect credentials
for h in ({"X-Forwarded-For": "1.2.3.4"}, {"X-Real-IP": "1.2.3.4"}, {"Forwarded": "for=1.2.3.4"}, {"CF-Connecting-IP": "1.2.3.4"}):
    assert login(headers=h).status_code == 404, h
assert c.get("/api/admin/overview", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 404
print("2 requests with proxy headers (every public request) get 404, even with the right password and code")

# 3) no session -> 401; garbage token -> 401
assert c.get("/api/admin/overview").status_code == 401
assert c.get("/api/admin/overview", headers={"Authorization": "Bearer qva_nonsense"}).status_code == 401
assert c.get("/api/admin/overview", headers={"Authorization": "Bearer " + "x" * 40}).status_code == 401
print("3 no / fake session = 401")

# 4) wrong things never get in, and the message never says which part was wrong
r1 = login(pw="wrong password here 1234", cd=code())
r2 = login(cd="000000")
assert r1.status_code == r2.status_code == 401 and r1.json() == r2.json() == {"detail": "Sign-in failed."}
print("4 wrong password / wrong code = identical 401")

# 5) 5 wrong attempts lock sign-in, even for the right password+code
aa._state_set("failures", "0")
for _ in range(5):
    login(cd="111111")
locked = login()
assert locked.status_code == 429, locked.status_code
aa._state_set("locked_until", "")      # (simulate the 30 minutes passing)
aa._state_set("failures", "0")
print("5 five wrong attempts lock sign-in (429) even for the right credentials")

# 6) good login works; the same authenticator code cannot be used twice; a new login ends the old session
good = login(cd=code())
assert good.status_code == 200, good.text
tok1 = good.json()["token"]
H1 = {"Authorization": f"Bearer {tok1}"}
assert c.get("/api/admin/session", headers=H1).status_code == 200
assert login(cd=code()).status_code == 401, "a code must work only once"
tok2 = login(cd=code(1)).json()["token"]   # next 30-second code
assert c.get("/api/admin/session", headers=H1).status_code == 401, "signing in again must end the older session"
H = {"Authorization": f"Bearer {tok2}"}
assert c.get("/api/admin/session", headers=H).status_code == 200
print("6 login ok; code is single-use; a newer login ends the older session")

# 7) idle timeout and absolute lifetime
import sqlite3
from datetime import datetime, timedelta, timezone
def set_session(col, minutes_ago):
    with db._connect() as conn:
        conn.execute(f"UPDATE admin_sessions SET {col} = ? WHERE revoked = 0", ((datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(),))
set_session("last_seen", 21)
assert c.get("/api/admin/session", headers=H).status_code == 401
aa._state_set("last_totp_step", "0")        # (a later 30-second code would do the same in real life)
tok3 = login(cd=code()).json()["token"]; H = {"Authorization": f"Bearer {tok3}"}
set_session("created_at", 8 * 60 + 5)
assert c.get("/api/admin/session", headers=H).status_code == 401
print("7 20-minute idle and 8-hour limits end the session")
# fresh session for the rest (codes: use +3 step is outside window, so rewind the one-time guard instead)
aa._state_set("last_totp_step", "0")
tok = login(cd=code()).json()["token"]; H = {"Authorization": f"Bearer {tok}"}

# 8) a normal signed-in customer is NOT an admin: the old admin addresses are gone / closed
u = db.user_store.create("sub-a", "alice@example.com", "Alice", None)
v = db.user_store.create("sub-b", "bob@example.com", "Bob", None)
assert c.get("/api/auth/admin/users").status_code in (404, 405)
assert db.user_store.get(u["id"])["is_admin"] is False
print("8 customers are never admins; the old /api/auth/admin addresses are gone")

# 9) numbers: purchases, spending by feature, estimated profit
p = db.credit_store.record_purchase(u["id"], None, 500, 999, "sess1", "completed", provider="paddle")
db.credit_store.grant(u["id"], 500, reason="purchase", reference="sess1")
db.credit_store.deduct(u["id"], 100, reason="spend", reference="video")
db.credit_store.deduct(u["id"], 50, reason="spend", reference="image")
db.credit_store.grant(v["id"], 15, reason="signup_bonus")
db.credit_store.deduct(v["id"], 10, reason="spend", reference="audio")
ov = c.get("/api/admin/overview?days=30", headers=H).json()
assert ov["money"]["gross_cents"] == 999 and ov["money"]["paddle_fees_cents"] == 50 + round(999 * 0.05), ov["money"]
assert ov["money"]["net_cents"] == 999 - (50 + 50), ov["money"]
assert ov["credits"]["spent"] == 160 and ov["users"]["total"] == 2 and ov["users"]["paying"] == 1
assert {f["feature"]: f["credits"] for f in ov["by_feature"]} == {"video": 100, "image": 50, "audio": 10}
assert len(ov["series"]["days"]) == 30 and sum(ov["series"]["revenue_cents"]) == 999
users = c.get("/api/admin/users?sort=spent", headers=H).json()
assert users["total"] == 2 and users["users"][0]["email"] == "alice@example.com" and users["users"][0]["spent"] == 150
alice = users["users"][0]
assert alice["paid_cents"] == 999 and alice["est_cost_cents"] == round(100 * 0.8 + 50 * 1.0, 1), alice
assert c.get("/api/admin/users?q=BOB", headers=H).json()["total"] == 1
det = c.get(f"/api/admin/users/{u['id']}", headers=H).json()
assert det["stats"]["credits_spent"] == 150 and det["spend_by_feature"][0]["feature"] == "video" and len(det["purchases"]) == 1
print("9 overview / user list / user detail numbers are right (revenue, Paddle fee, spend by feature, est. profit)")

# 10) credit changes need a reason, are capped, and are logged
assert c.post(f"/api/admin/users/{u['id']}/credits", json={"delta": 20, "reason": ""}, headers=H).status_code == 422
assert c.post(f"/api/admin/users/{u['id']}/credits", json={"delta": 10**7, "reason": "typo test"}, headers=H).status_code == 400
assert c.post(f"/api/admin/users/{u['id']}/credits", json={"delta": -99999, "reason": "too much"}, headers=H).status_code == 400
b0 = db.credit_store.get_balance(u["id"])
assert c.post(f"/api/admin/users/{u['id']}/credits", json={"delta": 20, "reason": "goodwill after a failed video"}, headers=H).json()["balance"] == b0 + 20
print("10 credit change: reason required, capped, applied")

# 11) suspend blocks the customer and can be undone
assert c.post(f"/api/admin/users/{v['id']}/suspend", json={"suspended": True, "reason": "abuse"}, headers=H).status_code == 200
assert db.user_store.get(v["id"])["disabled"] is True
assert c.post(f"/api/admin/users/{v['id']}/suspend", json={"suspended": False}, headers=H).status_code == 200
assert db.user_store.get(v["id"])["disabled"] is False
print("11 suspend / unsuspend")

# 12) erase: wrong confirmation does nothing; right one removes account + videos + files + keys, keeps payment records
import app.config as cfg
job = db.job_store.create({"kind": "video", "topic": "secret topic"}, category="history", user_id=u["id"])
d = cfg.JOBS_DIR / job["id"]; d.mkdir(parents=True, exist_ok=True); (d / "output.mp4").write_bytes(b"x" * 10)
kit = db.brand_kit_store.create({"name": "kit"}, user_id=u["id"])
kd = cfg.BRAND_KITS_DIR / kit["id"]; kd.mkdir(parents=True, exist_ok=True); (kd / "logo.png").write_bytes(b"x")
rec, plain = db.api_key_store.create(u["id"], "k", 10)
bystander = db.job_store.create({"kind": "video"}, category="x", user_id=v["id"])
bd = cfg.JOBS_DIR / bystander["id"]; bd.mkdir(parents=True, exist_ok=True); (bd / "output.mp4").write_bytes(b"y")
assert c.post(f"/api/admin/users/{u['id']}/erase", json={"confirm_email": "someone@else.com"}, headers=H).status_code == 400
assert db.user_store.get(u["id"]) is not None and d.exists()
r = c.post(f"/api/admin/users/{u['id']}/erase", json={"confirm_email": "ALICE@example.com"}, headers=H)
assert r.status_code == 200 and r.json()["jobs_removed"] == 1, r.text
assert db.user_store.get(u["id"]) is None and not d.exists() and not kd.exists()
assert db.api_key_store.find_active(plain) is None
assert db.job_store.get(job["id"]) is None
assert bd.exists() and db.job_store.get(bystander["id"]) is not None, "another customer's data must be untouched"
assert db.credit_store.get_purchase(p["id"]) is not None, "payment records are kept"
bd.joinpath("output.mp4").unlink(); bd.rmdir()
print("12 erase: needs the typed email; removes account, videos, files, kits, keys; keeps payment records; others untouched")

# 13) moderation: list + remove content with files
bj = db.job_store.create({"kind": "video", "topic": "removeme"}, category="x", user_id=v["id"])
bjd = cfg.JOBS_DIR / bj["id"]; bjd.mkdir(parents=True, exist_ok=True); (bjd / "output.mp4").write_bytes(b"z")
lst = c.get("/api/admin/jobs?q=removeme", headers=H).json()
assert len(lst) == 1 and lst[0]["email"] == "bob@example.com"
assert c.delete(f"/api/admin/jobs/{bj['id']}?reason=test", headers=H).status_code == 200 and not bjd.exists()
print("13 moderation: search, remove content + files")

# 14) everything above left a trail
actions = [a["action"] for a in c.get("/api/admin/audit", headers=H).json()]
for needed in ("login_ok", "login_failed", "login_locked", "credits", "suspend", "unsuspend", "erase_user", "remove_content"):
    assert needed in actions, (needed, actions)
print("14 audit log recorded sign-ins, failures, lockout and every change")

# 15) the panel's web files: served only privately; no path escapes
assert c.get("/admin/", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 404
r = c.get("/admin/../../app/config.py")
assert b"Settings" not in r.content
r = c.get("/admin/%2e%2e/%2e%2e/app/config.py")
assert b"class Settings" not in r.content
print("15 panel files: 404 via proxy; path tricks don't read other files")

# 16) logout ends the session
assert c.post("/api/admin/logout", headers=H).status_code == 200
assert c.get("/api/admin/session", headers=H).status_code == 401
print("16 logout ends the session")
print("ALL ADMIN CHECKS PASSED")
# 17) the stored password format has no "$" (Docker Compose would blank it); old "$" format still verifies
h = aa.hash_password("some long password 123")
assert "$" not in h and aa.verify_password("some long password 123", h) and not aa.verify_password("other", h)
assert aa.verify_password("some long password 123", h.replace(":", "$"))
print("17 password hash survives Docker env files; both formats verify")
