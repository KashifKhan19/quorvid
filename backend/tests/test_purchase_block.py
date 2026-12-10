"""While Paddle is in test (sandbox) mode nobody can buy credits -- a fake card would hand out real credits."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user, current_user_with_quota
import app.config as config

s = config.get_settings()
s.PADDLE_API_KEY, s.PADDLE_CLIENT_TOKEN, s.PADDLE_ENVIRONMENT, s.ALLOW_TEST_PURCHASES = "k", "t", "sandbox", False
assert s.billing_configured and s.payment_provider == "paddle"
user = db.user_store.create("u1", "u@example.com", "U", None)
app.dependency_overrides[current_user] = app.dependency_overrides[current_user_with_quota] = lambda: db.user_store.get(user["id"])
c = TestClient(app, raise_server_exceptions=False)
pkg = db.credit_store.get_packages(active_only=True)[0]

assert s.purchases_open is False
assert c.get("/api/billing/config").json()["purchases_open"] is False
assert c.post("/api/billing/checkout", json={"package_id": pkg["id"]}).status_code == 400
assert c.post("/api/billing/paddle/confirm", json={"transaction_id": "txn_x"}).status_code == 400
s.PADDLE_WEBHOOK_SECRET = "whsec"
assert c.post("/api/billing/paddle/webhook", content=b"{}", headers={"paddle-signature": "ts=1;h1=a"}).status_code == 400
assert db.credit_store.get_balance(user["id"]) == 0
print("1 sandbox: config says closed; checkout, confirm and webhook all refused; no credits given")

s.ALLOW_TEST_PURCHASES = True
assert s.purchases_open is True and c.get("/api/billing/config").json()["purchases_open"] is True
s.ALLOW_TEST_PURCHASES = False
s.PADDLE_ENVIRONMENT = "live"
assert s.purchases_open is True
s.PURCHASES_PAUSED = True
assert s.purchases_open is False and c.get("/api/billing/config").json()["purchases_open"] is False
assert c.post("/api/billing/checkout", json={"package_id": pkg["id"]}).status_code == 400
s.PURCHASES_PAUSED = False
print("2 open only when the owner allows test buying, or when Paddle is live; PURCHASES_PAUSED always closes it")
print("ALL PURCHASE-BLOCK CHECKS PASSED")
