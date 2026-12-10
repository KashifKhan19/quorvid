"""Throwaway backend for the MCP end-to-end test: temp DB, one user with credits and an API key (written to a file),
render/image/audio workers stubbed so nothing real is spent. Usage: python e2e_backend.py <port> <keyfile>"""
import os, pathlib, sys, tempfile
os.chdir(pathlib.Path(__file__).resolve().parent.parent)  # backend/ (so the real .env is read)
sys.path.insert(0, os.getcwd())
import app.db as db

db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "e2e.db"
db.init_db()
user = db.user_store.create("e2e-user", "assistant-user@example.com", "Assistant User", None)
db.credit_store.grant(user["id"], 200, reason="purchase")
record, plain = db.api_key_store.create(user["id"], "e2e", 60)
pathlib.Path(sys.argv[2]).write_text(plain)

import app.config as config
real = config.get_settings()


class S:
    def __getattr__(self, k): return getattr(real, k)
    billing_configured = True
    payment_provider = "paddle"
    elevenlabs_configured = True


import app.routers.videos as vr, app.routers.billing as br, app.routers.audio as ar, app.routers.images as ir
import app.routers.repurpose as rr, app.routers.translate as tr
for mod in (vr, br, ar, ir, rr, tr):
    mod.get_settings = lambda: S()


async def _noop(*a, **k):
    return None


vr.enqueue = _noop
ar._run_audio_job = _noop
ir._run_image_job = _noop
rr.run_repurpose_batch = _noop
tr.run_translation_job = _noop

from app.main import app  # noqa: E402
import uvicorn  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
