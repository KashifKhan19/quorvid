import pathlib, tempfile
import app.db as db
tmp = pathlib.Path(tempfile.mkdtemp())
db.DB_PATH = tmp / "t.db"
db.init_db()
import app.services.media_cleanup as mc
dirs = {n: tmp / n for n in ("jobs", "images", "audio", "avatars", "ai_video", "audio_tools", "lipsync", "uploads", "imgup")}
for p in dirs.values(): p.mkdir()
mc.JOBS_DIR, mc.IMAGES_DIR, mc.AUDIO_DIR, mc.AVATAR_DIR = dirs["jobs"], dirs["images"], dirs["audio"], dirs["avatars"]
mc.AI_VIDEO_DIR, mc.AUDIO_TOOLS_DIR, mc.LIPSYNC_DIR = dirs["ai_video"], dirs["audio_tools"], dirs["lipsync"]
mc.UPLOADS_DIR, mc.IMAGE_UPLOADS_DIR = dirs["uploads"], dirs["imgup"]
mc._OUTPUT_DIRS = (mc.JOBS_DIR, mc.IMAGES_DIR, mc.AUDIO_DIR, mc.AVATAR_DIR, mc.AI_VIDEO_DIR, mc.AUDIO_TOOLS_DIR, mc.LIPSYNC_DIR)
import app.routers.videos as vr
vr.delete_job_files = mc.delete_job_files
from fastapi.testclient import TestClient
from app.main import app
from app.deps import current_user

A = db.user_store.create("a", "a@x.com", "A", None); B = db.user_store.create("b", "b@x.com", "B", None)
who = {"u": A}
app.dependency_overrides[current_user] = lambda: db.user_store.get(who["u"]["id"])
c = TestClient(app)

def mkjob(user, folder, request=None, status="completed"):
    j = db.job_store.create(request or {"title": "t"}, user_id=user["id"])
    db.job_store.update(j["id"], status=status)
    d = dirs[folder] / j["id"]; d.mkdir(); (d / "output.mp4").write_bytes(b"x" * 100)
    return j["id"]

# 1) own video + own image: record and files both gone
v = mkjob(A, "jobs"); i = mkjob(A, "images")
for jid, folder in ((v, "jobs"), (i, "images")):
    assert (dirs[folder] / jid).exists()
    assert c.delete(f"/api/videos/{jid}").status_code == 200
    assert db.job_store.get(jid) is None and not (dirs[folder] / jid).exists()
print("1 delete removes record and files (video + image)")

# 2) another customer's item: 404, nothing touched
bj = mkjob(B, "jobs")
r = c.delete(f"/api/videos/{bj}"); assert r.status_code == 404 and (dirs["jobs"] / bj).exists() and db.job_store.get(bj)
print("2 cannot delete someone else's item")

# 3) still rendering: refused, nothing deleted
rj = mkjob(A, "jobs", status="rendering")
r = c.delete(f"/api/videos/{rj}"); assert r.status_code == 409 and (dirs["jobs"] / rj).exists()
print("3 in-progress job refused")

# 4) failed job (no output) can be deleted; unknown id 404
fj = db.job_store.create({"title": "f"}, user_id=A["id"]); db.job_store.update(fj["id"], status="failed")
assert c.delete(f"/api/videos/{fj['id']}").status_code == 200 and c.delete("/api/videos/nope").status_code == 404
print("4 failed job deletable; unknown id 404")

# 5) uploads shared by two jobs survive until the LAST one is deleted; reference images are files
(dirs["uploads"] / "up1").mkdir(); (dirs["uploads"] / "up1" / "source.mp4").write_bytes(b"s")
(dirs["imgup"] / "asset1.png").write_bytes(b"i")
j1 = mkjob(A, "jobs", {"source_upload_id": "up1", "reference_images": [{"asset_id": "asset1"}]})
j2 = mkjob(A, "jobs", {"source_upload_id": "up1"})
assert c.delete(f"/api/videos/{j1}").status_code == 200
assert (dirs["uploads"] / "up1").exists(), "shared upload deleted while another job still uses it"
assert not (dirs["imgup"] / "asset1.png").exists(), "unreferenced reference image left behind"
assert c.delete(f"/api/videos/{j2}").status_code == 200
assert not (dirs["uploads"] / "up1").exists()
print("5 uploads kept while shared, removed with the last job")

# 6) path-escape attempt through a poisoned id never leaves the media folder
outside = tmp / "precious"; outside.mkdir(); (outside / "keep.txt").write_text("keep")
assert mc._remove_child(dirs["jobs"], "..") is False and mc._remove_child(dirs["jobs"], "../precious") is False
assert mc._remove_child(dirs["jobs"], "..\\precious") is False and (outside / "keep.txt").exists()
print("6 path-escape ids rejected")
print("ALL DELETION CHECKS PASSED")
