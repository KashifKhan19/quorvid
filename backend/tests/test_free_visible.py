"""The free daily credits are visible: /me and /history report them, and usage shows up per day."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user
import app.config as config
from app.services.auth import get_current_user

s = config.get_settings()
s.PADDLE_API_KEY, s.PADDLE_CLIENT_TOKEN = "k", "t"
u = db.user_store.create("u1", "u@example.com", "U", None)
import app.routers.auth as ar
ar.get_current_user = lambda request, settings: db.user_store.get(u["id"])
app.dependency_overrides[current_user] = lambda: db.user_store.get(u["id"])
c = TestClient(app, raise_server_exceptions=False)
me = c.get("/api/auth/me").json()
assert me["free_daily_per_day"] == 6 and me["free_daily_left"] == 6, me
taken, _ = db.credit_store.take_free_pool(u["id"], 2, 6)
assert taken == 2
me = c.get("/api/auth/me").json(); assert me["free_daily_left"] == 4, me
h = c.get("/api/billing/history").json()
assert h["free"]["left"] == 4 and h["free_used"][0]["credits"] == 2, h
print("free daily credits are reported by /me and /history, and usage is listed per day")
