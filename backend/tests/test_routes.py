"""Router-level checks with billing ON and a NON-admin user (fresh throwaway DB; Stability and
Stripe are patched where a real call would spend money or needs a Stripe account)."""
import pathlib, shutil, tempfile
from types import SimpleNamespace as NS
import app.db as db
import app.config as config

tmp = pathlib.Path(tempfile.mkdtemp())
db.DB_PATH = tmp / "t.db"
db.init_db()

# Point the jobs dir at a temp copy holding one finished real video (so thumbnails can render).
SRC = pathlib.Path("storage/jobs/e8b25366099b")
JOBS = tmp / "jobs"
(JOBS / "j1").mkdir(parents=True)
for name in ("output.mp4", "visual_concat.mp4"):
    shutil.copy(SRC / name, JOBS / "j1" / name)
import app.routers.thumbnails as thr
thr.JOBS_DIR = JOBS

from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user, require_admin
import app.routers.billing as brouter, app.routers.admin as arouter
from app.services import billing as bsvc, thumbnail as thsvc

user = db.user_store.create("s", "u@example.com", "U", None)
uid = user["id"]
db.credit_store.grant(uid, 12, reason="purchase")
job = db.job_store.create({"title": "Test", "aspect_ratio": "9:16"}, user_id=uid)
db.job_store.update(job["id"], status="completed", script="Cleopatra lived closer to the Moon landing than to the pyramids.")
# route expects the job dir to match the job id
(JOBS / job["id"]).mkdir(exist_ok=True)
for name in ("output.mp4", "visual_concat.mp4"):
    shutil.copy(SRC / name, JOBS / job["id"] / name)

live_user = lambda: db.user_store.get(uid)
app.dependency_overrides[current_user] = live_user
real_settings = config.get_settings()
fake = lambda billing: NS(**{**{k: getattr(real_settings, k) for k in dir(real_settings) if not k.startswith("_") and not callable(getattr(real_settings, k))}, "billing_configured": billing})
class S:  # settings stand-in: billing on, real Stability/LLM keys kept
    def __getattr__(self, k): return getattr(real_settings, k)
    billing_configured = True
    payment_provider = 'stripe'   # pin: .env now also has Paddle keys, which 'auto' would prefer
import app.services.auth as authsvc
for mod in (thr, brouter, authsvc):
    mod.get_settings = lambda: S()
client = TestClient(app)

# costs: charged for a normal user, includes the thumbnail price
r = client.get("/api/billing/costs").json()
assert r["charged"] and r["costs"]["thumbnail"] == 4, r
print("costs ok: thumbnail =", r["costs"]["thumbnail"])

# 1) frame source: free
r = client.post(f"/api/videos/{job['id']}/thumbnail", json={"source": "frame"}).json()
assert r["source"] == "frame" and r["charged"] == 0 and db.credit_store.get_balance(uid) == 12, r
print("frame thumbnail free ok:", r["text"])

# 2) AI source, Stability FAILS -> charged then auto-refunded, frame fallback returned
async def boom(*a, **k): raise thsvc.ThumbnailError("simulated Stability failure")
real_bg = thsvc.stability_background
thsvc.stability_background = boom
r = client.post(f"/api/videos/{job['id']}/thumbnail", json={"source": "ai"}).json()
assert r["source"] == "frame" and r["charged"] == 0 and "weren't charged" in (r["note"] or ""), r
assert db.credit_store.get_balance(uid) == 12, db.credit_store.get_balance(uid)
reasons = [t["reason"] for t in db.credit_store.list_transactions(uid, limit=10)]
assert "spend" in reasons and "refund" in reasons, reasons
print("AI failure -> charged+refunded ok; balance", db.credit_store.get_balance(uid))

# 3) AI source succeeds -> charged 5
thsvc.stability_background = real_bg
r = client.post(f"/api/videos/{job['id']}/thumbnail", json={"source": "ai"}).json()
assert r["source"] == "ai" and r["charged"] == 4 and db.credit_store.get_balance(uid) == 8, r
print("AI thumbnail charged ok:", r["text"], "balance", db.credit_store.get_balance(uid))

# 4) insufficient credits -> 402, nothing generated
db.credit_store.deduct(uid, 7, reason="spend")
r = client.post(f"/api/videos/{job['id']}/thumbnail", json={"source": "ai"})
assert r.status_code == 402, (r.status_code, r.text)
print("insufficient credits ok:", r.json()["detail"][:60])

# 5) someone else's job is hidden
other = db.user_store.create("s2", "o@example.com", "O", None)
oj = db.job_store.create({"title": "x"}, user_id=other["id"])
r = client.post(f"/api/videos/{oj['id']}/thumbnail", json={"source": "frame"})
assert r.status_code in (403, 404), r.status_code
print("ownership ok:", r.status_code)

# 6) portal route: needs a purchase first; then returns the URL
r = client.post("/api/billing/portal")
assert r.status_code == 400, r.status_code
db.user_store.update(uid, stripe_customer_id="cus_x")
class FakeClient:
    class v1:
        class billing_portal:
            class sessions:
                @staticmethod
                def create(p): assert p["customer"] == "cus_x"; return NS(url="https://portal.example/p")
        class refunds:
            @staticmethod
            def create(p): return NS(id="re_x")
bsvc._client = lambda s: FakeClient()
r = client.post("/api/billing/portal")
assert r.status_code == 200 and r.json()["url"] == "https://portal.example/p", r.text
print("portal route ok")

# 7) admin refund route
app.dependency_overrides[require_admin] = lambda: {"id": "admin", "is_admin": True}
arouter.get_settings = lambda: S()
import app.config as c2
c2.get_settings = lambda: S()
p = db.credit_store.record_purchase(uid, "starter", 100, 499, "cs_t", "completed", stripe_payment_intent="pi_t")
db.credit_store.grant(uid, 100, reason="purchase", reference="cs_t")
r = client.post(f"/api/admin/purchases/{p['id']}/refund")
assert r.status_code == 200 and r.json()["credits_clawed_back"] == 100, r.text
r2 = client.post(f"/api/admin/purchases/{p['id']}/refund")
assert r2.status_code == 400, r2.status_code
print("admin refund route ok:", r.json())
print("ALL ROUTE CHECKS PASSED")
