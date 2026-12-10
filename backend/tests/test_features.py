"""The DISABLED_FEATURES switch: capabilities report it, and the server refuses the features themselves."""
import pathlib, tempfile
import app.db as db
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
db.init_db()

from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user, current_user_with_quota
import app.config as config
import app.deps as deps, app.routers.voices as voices

real = config.get_settings()
state = {"off": "avatar,voice_clone,voice_changer,lipsync"}


class S:
    def __getattr__(self, k): return getattr(real, k)
    @property
    def DISABLED_FEATURES(self): return state["off"]
    @property
    def disabled_features(self): return {f.strip() for f in state["off"].split(",") if f.strip()}


deps.get_settings = lambda: S()
voices.get_settings = lambda: S()
user = db.user_store.create("f1", "f@example.com", "F", None)
app.dependency_overrides[current_user] = app.dependency_overrides[current_user_with_quota] = lambda: db.user_store.get(user["id"])
c = TestClient(app)

caps = c.get("/api/capabilities").json()
assert caps["disabled_features"] == ["avatar", "lipsync", "voice_changer", "voice_clone"], caps

body = {"script": "hello", "source_image_url": "https://example.com/a.jpg"}
assert c.post("/api/avatar", json=body).status_code == 404
assert c.post("/api/voices/clone", data={"name": "x"}, files=[("files", ("a.mp3", b"abc", "audio/mpeg"))]).status_code == 404
assert c.post("/api/audio-tools/voice-changer", data={"voice_id": "v"}, files={"file": ("a.mp3", b"abc", "audio/mpeg")}).status_code == 404
assert c.post("/api/lipsync", json={"script": "hello", "source_image_asset_id": "xxxxxxxx"}).status_code == 404
print("1 disabled features: listed in capabilities and refused by the server (404)")

state["off"] = ""
assert c.get("/api/capabilities").json()["disabled_features"] == []
assert c.post("/api/avatar", json=body).status_code != 404                                   # reaches its own checks again
assert c.post("/api/audio-tools/voice-changer", data={"voice_id": "v"}, files={"file": ("a.mp3", b"abc", "audio/mpeg")}).status_code != 404
print("2 switched back on: the routes answer again")
# the interactive API docs are off by default (a public server shouldn't publish a map of its endpoints)
from app.main import app as _app
assert _app.docs_url is None and _app.redoc_url is None and _app.openapi_url is None
assert c.get("/docs").status_code in (404, 405) and c.get("/openapi.json").status_code in (404, 405)
print("3 API docs/schema are not served by default")
print("ALL FEATURE-SWITCH CHECKS PASSED")
