"""A customer can erase their own account: needs their typed email, refuses while videos are still being made, removes
everything of theirs and nothing of anyone else's, and an API key can never do it."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from fastapi.testclient import TestClient
from app.main import app
from app.deps import session_user
from app.services import admin_auth
import app.config as cfg

me = db.user_store.create("sub-me", "me@example.com", "Me", None)
other = db.user_store.create("sub-ot", "other@example.com", "Other", None)
app.dependency_overrides[session_user] = lambda: db.user_store.get(me["id"])
c = TestClient(app, raise_server_exceptions=False)

mine = db.job_store.create({"kind": "video", "topic": "t"}, category="x", user_id=me["id"])
db.job_store.update(mine["id"], status="completed")
d = cfg.JOBS_DIR / mine["id"]; d.mkdir(parents=True, exist_ok=True); (d / "output.mp4").write_bytes(b"1")
theirs = db.job_store.create({"kind": "video"}, category="x", user_id=other["id"])
td = cfg.JOBS_DIR / theirs["id"]; td.mkdir(parents=True, exist_ok=True); (td / "output.mp4").write_bytes(b"2")
busy = db.job_store.create({"kind": "video"}, category="x", user_id=me["id"])   # still queued

s = c.get("/api/account/summary").json()
assert s["videos_and_files"] == 2 and s["running_jobs"] == 1 and s["email"] == "me@example.com", s
assert c.post("/api/account/delete", json={"confirm_email": "nope@example.com"}).status_code == 400
assert c.post("/api/account/delete", json={"confirm_email": "me@example.com"}).status_code == 409   # a video is still being made
db.job_store.update(busy["id"], status="failed")
r = c.post("/api/account/delete", json={"confirm_email": "ME@example.com"})
assert r.status_code == 200 and r.json()["deleted"] is True, r.text
assert db.user_store.get(me["id"]) is None and not d.exists() and db.job_store.get(mine["id"]) is None
assert td.exists() and db.user_store.get(other["id"]) is not None and db.job_store.get(theirs["id"]) is not None
assert all("me@example.com" not in (a["target"] + a["detail"]) for a in admin_auth.list_audit()), "the email must not be kept in the log"
print("1 account deletion: typed email needed, waits for running videos, erases own data only, no email kept in the log")

app.dependency_overrides.clear()
anon = TestClient(app, raise_server_exceptions=False)
assert anon.post("/api/account/delete", json={"confirm_email": "x@y.z"}).status_code == 401
assert anon.post("/api/account/delete", json={"confirm_email": "x@y.z"}, headers={"Authorization": "Bearer qv_whatever"}).status_code in (401, 403)
print("2 signed-out and API-key requests are refused")
print("ALL ACCOUNT-DELETE CHECKS PASSED")
