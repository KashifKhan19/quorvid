"""Guard: exactly these addresses may answer without a login. If a new one shows up, this fails -- decide on purpose
whether it should really be public. Also checks the image-upload fix (login required, and it must be a real image)."""
import pathlib, re, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()

from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user, current_user_with_quota
import app.config as config

PUBLIC = {  # method, path -- harmless lists, sign-in plumbing, health
    ("GET", "/api/ai-video/options"), ("GET", "/api/auth/config"), ("GET", "/api/auth/google/callback"),
    ("GET", "/api/auth/google/login"), ("POST", "/api/auth/logout"), ("POST", "/api/auth/turnstile-verify"),
    ("POST", "/api/admin/login"),  # the owner's sign-in itself (404 unless switched on; password + code; lockout -- see test_admin.py)
    ("GET", "/api/avatar/voices"), ("GET", "/api/billing/config"), ("GET", "/api/billing/packages"),
    ("GET", "/api/capabilities"), ("GET", "/api/caption-styles"), ("GET", "/api/health"),
    ("GET", "/api/lipsync/configured"), ("GET", "/api/music/preview/{style}"), ("GET", "/api/music/styles"),
    ("GET", "/api/templates"), ("GET", "/api/voices"),
}
SKIP = {"/api/billing/paddle/webhook", "/api/billing/webhook"}  # signed by the payment provider instead of a login

c = TestClient(app, raise_server_exceptions=False)
open_now = set()
for path, ops in app.openapi()["paths"].items():
    if path in SKIP:
        continue
    probe = re.sub(r"\{[^}]+\}", "abc123", path)
    for method in ops:
        method = method.upper()
        if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            continue
        r = c.request(method, probe, **({"json": {}} if method in ("POST", "PUT", "PATCH") else {}))
        if r.status_code not in (401, 403) and not (path.startswith("/api/admin/") and r.status_code == 404):  # admin: switched off = 404 on purpose (tested in test_admin.py)
            open_now.add((method, path))
unexpected = sorted(open_now - PUBLIC)
assert not unexpected, f"these answer WITHOUT a login: {unexpected}"
print(f"1 only the {len(PUBLIC)} expected public addresses answer without a login ({len(open_now)} found)")

import io
from PIL import Image
_buf = io.BytesIO(); Image.new("RGB", (8, 8), (200, 80, 40)).save(_buf, "PNG"); png = _buf.getvalue()
before = set(config.IMAGE_UPLOADS_DIR.glob("*"))
assert c.post("/api/assets/upload-image", files={"file": ("x.png", png, "image/png")}).status_code == 401
assert set(config.IMAGE_UPLOADS_DIR.glob("*")) == before, "an anonymous upload left a file behind"
user = db.user_store.create("u1", "u@example.com", "U", None)
app.dependency_overrides[current_user] = app.dependency_overrides[current_user_with_quota] = lambda: db.user_store.get(user["id"])
ok = c.post("/api/assets/upload-image", files={"file": ("x.png", png, "image/png")})
assert ok.status_code == 200 and ok.json()["asset_id"]
bad = c.post("/api/assets/upload-image", files={"file": ("evil.png", b"<html><script>alert(1)</script></html>", "image/png")})
assert bad.status_code == 400 and "valid image" in bad.json()["detail"]
new_files = set(config.IMAGE_UPLOADS_DIR.glob("*")) - before
assert len(new_files) == 1, new_files                                                     # only the real picture was kept
for f in new_files:
    f.unlink()
print("2 upload: anonymous = 401 and nothing saved; a real picture is accepted; a fake .png is rejected and deleted")
print("ALL OPEN-ENDPOINT CHECKS PASSED")
