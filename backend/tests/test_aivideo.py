"""AI-video router checks: billing ON + non-admin user (throwaway DB). One REAL Replicate call
(image-to-video, 5s, standard quality) for the success path; failure/validation paths are patched
or rejected before any spend."""
import io, pathlib, tempfile, time
import app.db as db
tmp = pathlib.Path(tempfile.mkdtemp())
db.DB_PATH = tmp / "t.db"
db.init_db()
import app.config as config
import app.routers.ai_video as rt
rt.AI_VIDEO_DIR = tmp / "aivid"; rt.AI_VIDEO_DIR.mkdir()
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.deps import current_user, current_user_with_quota
import app.services.auth as authsvc, app.routers.billing as brt
from app.services import replicate_video as rv

real = config.get_settings()
class S:
    def __getattr__(self, k): return getattr(real, k)
    billing_configured = True
rt.get_settings = lambda: S(); authsvc.get_settings = lambda: S(); brt.get_settings = lambda: S()
u = db.user_store.create("s", "u@example.com", "U", None)
db.credit_store.grant(u["id"], 200, reason="purchase")
me = lambda: db.user_store.get(u["id"])
app.dependency_overrides[current_user] = me
app.dependency_overrides[current_user_with_quota] = me
c = TestClient(app)
bal = lambda: db.credit_store.get_balance(u["id"])

costs = c.get("/api/billing/costs").json()["costs"]
assert costs["ai_video"] == 12 and costs["ai_video_hd"] == 24, costs
print("costs:", costs["ai_video"], costs["ai_video_hd"])

# validation rejected before any charge
for bad in ({"aspect_ratio": "7:3"}, {"duration": 7}, {"resolution": "1080p"}):
    data = {"prompt": "a calm lake", "aspect_ratio": "16:9", "duration": "5", "resolution": "480p", **{k: str(v) for k, v in bad.items()}}
    r = c.post("/api/ai-video", data=data)
    assert r.status_code == 400, (bad, r.status_code, r.text)
assert c.post("/api/ai-video", data={"prompt": "hi"}).status_code == 422  # prompt too short
assert bal() == 200
print("validation ok, nothing charged")

# failure -> charged 48 (10 s HD = 24 x 2) then auto-refunded
async def boom(*a, **k): raise rv.ReplicateVideoError("simulated failure")
real_gen = rv.generate_clip
rv.generate_clip = boom
r = c.post("/api/ai-video", data={"prompt": "a calm lake at dawn", "aspect_ratio": "9:16", "duration": "10", "resolution": "720p"})
assert r.status_code == 200, r.text
jid = r.json()["id"]
assert db.job_store.get(jid)["credits_charged"] == 48
for _ in range(40):
    j = db.job_store.get(jid)
    if j["status"] == "failed": break
    time.sleep(0.25)
assert j["status"] == "failed" and bal() == 200, (j["status"], bal())
print("10s HD charged 48 then refunded on failure; balance", bal())

# insufficient credits
db.credit_store.deduct(u["id"], 195, reason="spend")  # balance 5
r = c.post("/api/ai-video", data={"prompt": "a calm lake at dawn", "aspect_ratio": "16:9", "duration": "5", "resolution": "480p"})
assert r.status_code == 402 and bal() == 5, (r.status_code, bal())
print("402 when short ok")
db.credit_store.grant(u["id"], 195, reason="purchase")  # back to 200
import os
if os.environ.get("OFFLINE"):
    print("ALL OFFLINE AI-VIDEO CHECKS PASSED (real Replicate generation skipped)"); raise SystemExit(0)

# REAL generation: image-to-video from an uploaded picture, 1:1, 5s, standard (charges 12)
rv.generate_clip = real_gen
buf = io.BytesIO(); Image.new("RGB", (900, 600), (30, 90, 160)).save(buf, "JPEG")
r = c.post("/api/ai-video", data={"prompt": "gentle ocean waves rolling, soft light", "aspect_ratio": "1:1", "duration": "5", "resolution": "480p"},
           files={"file": ("start.jpg", buf.getvalue(), "image/jpeg")})
assert r.status_code == 200, r.text
jid = r.json()["id"]; assert bal() == 188
t0 = time.time()
while time.time() - t0 < 300:
    j = db.job_store.get(jid)
    if j["status"] in ("completed", "failed"): break
    time.sleep(3)
assert j["status"] == "completed", j
out = rt.AI_VIDEO_DIR / jid / "output.mp4"
assert out.exists() and out.stat().st_size > 50_000
print("REAL image-to-video completed in", round(time.time() - t0), "s;", out.stat().st_size // 1024, "KB; balance", bal())
# other users cannot read it
other = db.user_store.create("s2", "o@example.com", "O", None)
app.dependency_overrides[current_user] = lambda: db.user_store.get(other["id"])
assert c.get(f"/api/ai-video/{jid}").status_code in (403, 404)
print("ownership ok")
import shutil; shutil.copy(out, "storage/ai_video_i2v_test.mp4")
print("ALL AI-VIDEO CHECKS PASSED")
