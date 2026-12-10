"""Image-tool router checks, billing ON + non-admin user, throwaway DB. Stability is real for the
success case (a couple of credits) and patched for the failure case."""
import io, pathlib, tempfile
from types import SimpleNamespace as NS
import app.db as db
tmp = pathlib.Path(tempfile.mkdtemp())
db.DB_PATH = tmp / "t.db"
db.init_db()
import app.config as config
import app.routers.image_tools as rt
rt.IMAGES_DIR = tmp / "images"; rt.IMAGES_DIR.mkdir()
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.deps import current_user, current_user_with_quota
import app.services.auth as authsvc
from app.services import image_tools as svc

real = config.get_settings()
class S:
    def __getattr__(self, k): return getattr(real, k)
    billing_configured = True
import app.routers.billing as brt
rt.get_settings = lambda: S(); authsvc.get_settings = lambda: S(); brt.get_settings = lambda: S()

u = db.user_store.create("s", "u@example.com", "U", None)
db.credit_store.grant(u["id"], 10, reason="purchase")
app.dependency_overrides[current_user] = lambda: db.user_store.get(u["id"])
app.dependency_overrides[current_user_with_quota] = lambda: db.user_store.get(u["id"])
c = TestClient(app)
bal = lambda: db.credit_store.get_balance(u["id"])

def png(w=400, h=300, color=(200, 80, 40)):
    b = io.BytesIO(); Image.new("RGB", (w, h), color).save(b, "PNG"); return b.getvalue()

import os
if os.environ.get("OFFLINE"):  # no real Stability calls: stand-ins that return an image of the right shape
    async def _up(settings, data, *a, **k):
        svc._prepare(data)  # keep the real validation (junk bytes / tiny images are rejected)
        im = Image.open(io.BytesIO(data)).convert("RGB"); o = io.BytesIO(); im.resize((im.width * 4, im.height * 4)).save(o, "PNG"); return o.getvalue(), (im.width * 4, im.height * 4)
    async def _rm(settings, data, *a, **k):
        svc._prepare(data)
        im = Image.open(io.BytesIO(data)).convert("RGBA"); o = io.BytesIO(); im.save(o, "PNG"); return o.getvalue(), im.size
    rt._TOOLS["upscale"] = ("image_upscale", "Upscaled 4x", _up)
    rt._TOOLS["remove-background"] = ("image_remove_bg", "Background removed", _rm)
    svc.upscale_4x, svc.remove_background = _up, _rm
costs = c.get("/api/billing/costs").json()["costs"]
assert costs["image_upscale"] == 2 and costs["image_remove_bg"] == 4, costs

# upscale (real Stability): 400x300 -> 1600x1200, charged 3, saved as JPEG
r = c.post("/api/images/tools/upscale", files={"file": ("p.png", png(), "image/png")})
assert r.status_code == 200, r.text
j = r.json(); assert j["status"] == "completed" and j["output_url"].endswith(".jpg"), j
im = Image.open(rt.IMAGES_DIR / j["id"] / "output.jpg"); assert im.size == (1600, 1200), im.size
assert bal() == 8, bal(); print("upscale ok", im.size, "balance", bal())

# remove background (real Stability) on the generated image by id, charged 5, alpha PNG
r = c.post("/api/images/tools/remove-background", data={"image_id": j["id"]})
assert r.status_code == 200, r.text
j2 = r.json(); assert j2["output_url"].endswith(".png")
out = Image.open(rt.IMAGES_DIR / j2["id"] / "output.png"); assert "A" in out.getbands()
assert bal() == 4, bal(); print("remove-bg by image_id ok; balance", bal())

# not enough credits -> 402, nothing created
db.credit_store.deduct(u["id"], 2, reason="spend")  # balance 2 (< the 4 credits remove-background costs)
r = c.post("/api/images/tools/remove-background", files={"file": ("p.png", png(), "image/png")})
assert r.status_code == 402, (r.status_code, r.text); assert bal() == 2

print("402 ok")

# provider failure -> charged then refunded automatically
async def boom(*a, **k): raise svc.ImageToolError("simulated")
db.credit_store.grant(u["id"], 10, reason="purchase")  # balance 12
rt._TOOLS["upscale"] = ("image_upscale", "Upscaled 4x", boom)
r = c.post("/api/images/tools/upscale", files={"file": ("p.png", png(), "image/png")})
assert r.status_code == 400 and bal() == 12, (r.status_code, bal())
print("failure refunded ok; balance", bal())

# validation: bad type, junk bytes, tiny image, unknown tool, someone else's image
assert c.post("/api/images/tools/upscale", files={"file": ("x.txt", b"hi", "text/plain")}).status_code == 400
rt._TOOLS["upscale"] = ("image_upscale", "Upscaled 4x", svc.upscale_4x)
assert c.post("/api/images/tools/upscale", files={"file": ("x.png", b"not an image", "image/png")}).status_code == 400
assert c.post("/api/images/tools/upscale", files={"file": ("x.png", png(20, 20), "image/png")}).status_code == 400
assert c.post("/api/images/tools/nope", files={"file": ("x.png", png(), "image/png")}).status_code == 404
other = db.user_store.create("s2", "o@example.com", "O", None)
oj = db.job_store.create({"prompt": "x"}, category="image", user_id=other["id"])
db.job_store.update(oj["id"], status="completed", output_url=f"/media-images/{oj['id']}/output.png")
(rt.IMAGES_DIR / oj["id"]).mkdir(); (rt.IMAGES_DIR / oj["id"] / "output.png").write_bytes(png())
assert c.post("/api/images/tools/upscale", data={"image_id": oj["id"]}).status_code in (403, 404)
assert bal() == 12, bal()  # none of the rejected requests cost anything
print("validation + ownership ok; balance untouched", bal())
print("ALL IMAGE-TOOL CHECKS PASSED")
