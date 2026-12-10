"""Guards: ids that become file paths are strict (no wildcards or ..), and a playlist disguised as a video is refused."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user, current_user_with_quota
user = db.user_store.create("u1", "u@example.com", "U", None)
app.dependency_overrides[current_user] = app.dependency_overrides[current_user_with_quota] = lambda: db.user_store.get(user["id"])
c = TestClient(app, raise_server_exceptions=False)
for bad in ["*", "../images/*/output", "..", "a/b", "abc"]:
    r = c.post("/api/repurpose", json={"source_upload_id": bad})
    assert r.status_code == 422, (bad, r.status_code)
    r = c.post("/api/slideshow", json={"items": [{"asset_id": bad}]})
    assert r.status_code == 422, (bad, r.status_code)
print("bad ids refused (422) on repurpose + slideshow")
# playlist file as an "upload": must be refused before anything is kept
pl = b"#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n"
r = c.post("/api/repurpose/upload", files={"file": ("x.mp4", pl, "video/mp4")})
assert r.status_code == 400, (r.status_code, r.text[:200])
print("playlist disguised as .mp4 refused:", r.json()["detail"][:80])
print("ALL PATH-SAFETY CHECKS PASSED")
