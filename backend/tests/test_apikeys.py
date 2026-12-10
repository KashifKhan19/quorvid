"""API keys for AI assistants: creation, hash-only storage, what a key may and may not do, and the daily spending limit.
Real auth path (session cookie vs Bearer key) against a throwaway DB; the render queue is stubbed."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()

from fastapi.testclient import TestClient
from app.main import app
import app.config as config
import app.routers.videos as vr, app.routers.billing as br
from app.services.auth import create_session_token

real = config.get_settings()
assert real.auth_configured, "needs the Google sign-in keys from .env (auth on)"
class S:
    def __getattr__(self, k): return getattr(real, k)
    billing_configured = True
    payment_provider = "paddle"
    elevenlabs_configured = True
for mod in (vr, br):
    mod.get_settings = lambda: S()
async def _noop(*a, **k): return None
vr.enqueue = _noop

user = db.user_store.create("g1", "me@example.com", "Me", None)
uid = user["id"]
db.credit_store.grant(uid, 500, reason="purchase")
browser = TestClient(app); browser.cookies.set("session", create_session_token(real, uid))
assistant = TestClient(app)
VIDEO = {"mode": "prompt", "prompt": "cats", "target_duration_seconds": 60, "voice": "auto"}          # premium voice: 14 credits
bearer = lambda key: {"Authorization": f"Bearer {key}"}

# ---- 1) creating keys: shown once, stored only as a hash ---------------------------------------------------
r = browser.post("/api/keys", json={"name": "Claude Desktop", "daily_limit": 40}); assert r.status_code == 200, r.text
made = r.json(); KEY = made["key"]
assert KEY.startswith("qv_") and len(KEY) > 30 and made["prefix"] == KEY[:10] and made["daily_limit"] == 40
with db._connect() as c:
    row = c.execute("SELECT * FROM api_keys").fetchone()
assert KEY not in "".join(str(v) for v in dict(row).values()) and row["key_hash"] != KEY and len(row["key_hash"]) == 64
lst = browser.get("/api/keys").json()
assert len(lst["keys"]) == 1 and "key" not in lst["keys"][0] and "key_hash" not in lst["keys"][0] and lst["keys"][0]["spent_today"] == 0
print("1 key created: shown once, only a hash stored, list never reveals it")

# ---- 2) a key authenticates as its owner ------------------------------------------------------------------
me = assistant.get("/api/auth/me", headers=bearer(KEY)); assert me.status_code == 200 and me.json()["email"] == "me@example.com", me.text
assert assistant.get("/api/auth/me", headers=bearer("qv_notarealkey")).status_code == 401
assert assistant.get("/api/auth/me").status_code == 401
assert db.api_key_store.list_for_user(uid)[0]["last_used_at"]
print("2 key = its owner; wrong or missing key = 401; last-used recorded")

# ---- 3) what a key may NOT do ---------------------------------------------------------------------------
H = bearer(KEY)
assert assistant.post("/api/billing/checkout", json={"package_id": "starter"}, headers=H).status_code == 403
assert assistant.post("/api/billing/portal", headers=H).status_code == 403
assert assistant.post("/api/voices/clone", headers=H).status_code == 403
assert assistant.get("/api/admin/pricing/config", headers=H).status_code in (401, 403, 404)
j = db.job_store.create({"title": "x"}, user_id=uid)
assert assistant.delete(f"/api/videos/{j['id']}", headers=H).status_code == 403            # no deleting your videos
assert assistant.get("/api/keys", headers=H).status_code == 401                              # can't even list keys...
assert assistant.post("/api/keys", json={"name": "evil"}, headers=H).status_code == 401      # ...or mint new ones
assert assistant.patch(f"/api/keys/{made['id']}", json={"daily_limit": 9999}, headers=H).status_code == 401   # ...or lift its own limit
db.job_store.update(j["id"], status="failed")
assert browser.delete(f"/api/videos/{j['id']}").status_code == 200                           # the browser session still can
print("3 key can't buy credits, clone voices, hit admin, delete, or manage keys")

# ---- 4) what a key CAN do, and its daily spending limit -------------------------------------------------
assert assistant.get("/api/billing/balance", headers=H).json()["credit_balance"] == 500
q = assistant.post("/api/billing/quote", json={"kind": "video", "voice": "auto", "target_duration_seconds": 60}, headers=H).json()
assert q["credits"] == 14, q
ids = []
for i in range(2):                                                                            # 2 x 14 = 28 of the 40 limit
    r = assistant.post("/api/videos", json=VIDEO, headers=H); assert r.status_code == 200, r.text
    ids.append(r.json()["id"])
assert all(db.job_store.get(i)["api_key_id"] == made["id"] and db.job_store.get(i)["credits_charged"] == 14 for i in ids)
assert db.api_key_store.spent_today(made["id"]) == 28 and db.credit_store.get_balance(uid) == 500 - 28
r = assistant.post("/api/videos", json=VIDEO, headers=H)                                      # 28 + 14 = 42 > 40
assert r.status_code == 429 and "daily limit of 40" in r.json()["detail"] and db.credit_store.get_balance(uid) == 472, r.text
print("4a spending limit: 28 spent, the next 14-credit video is refused (429), nothing charged")
db.job_store.update(ids[0], status="failed", error="boom")                                     # failed job is refunded...
assert db.api_key_store.spent_today(made["id"]) == 14                                          # ...and frees the limit again
assert assistant.post("/api/videos", json=VIDEO, headers=H).status_code == 200
print("4b a failed job is refunded and no longer counts against the limit")

# free-pool jobs cost the key nothing
free_body = {**VIDEO, "voice": "standard"}
before = db.api_key_store.spent_today(made["id"])
r = assistant.post("/api/videos", json=free_body, headers=H); assert r.status_code == 200
assert db.job_store.get(r.json()["id"])["credits_charged"] == 0 and db.api_key_store.spent_today(made["id"]) == before
print("4c jobs paid by the free daily credits don't touch the key's limit")

# ---- 5) the owner (browser) can change the limit, revoke, and is capped at 5 keys -----------------------------
assert browser.patch(f"/api/keys/{made['id']}", json={"daily_limit": 100}).json()["daily_limit"] == 100
assert assistant.post("/api/videos", json=VIDEO, headers=H).status_code == 200
assert browser.delete(f"/api/keys/{made['id']}").json() == {"revoked": True}
assert assistant.get("/api/auth/me", headers=H).status_code == 401 and browser.get("/api/keys").json()["keys"] == []
for i in range(5): assert browser.post("/api/keys", json={"name": f"k{i}"}).status_code == 200
r = browser.post("/api/keys", json={"name": "k6"}); assert r.status_code == 400 and "at most 5" in r.json()["detail"]
assert browser.post("/api/keys", json={"name": "", "daily_limit": 5}).status_code == 422
assert browser.post("/api/keys", json={"name": "x", "daily_limit": 0}).status_code == 422
print("5 owner raises the limit, revokes (key dies at once), max 5 keys, bad input rejected")

# ---- 6) other people's keys and a disabled account ---------------------------------------------------------
other = db.user_store.create("g2", "other@example.com", "Other", None)
bro2 = TestClient(app); bro2.cookies.set("session", create_session_token(real, other["id"]))
k2 = bro2.post("/api/keys", json={"name": "mine"}).json()
assert browser.delete(f"/api/keys/{k2['id']}").status_code == 404 and browser.patch(f"/api/keys/{k2['id']}", json={"name": "x"}).status_code == 404
with db._connect() as c:
    c.execute("UPDATE users SET disabled = 1 WHERE id = ?", (other["id"],))
assert assistant.get("/api/auth/me", headers=bearer(k2["key"])).status_code == 401
print("6 can't touch someone else's key; a disabled account's key stops working")

print("ALL API KEY CHECKS PASSED")
