from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import AI_VIDEO_DIR, AUDIO_DIR, AUDIO_TOOLS_DIR, AVATAR_DIR, BRAND_KITS_DIR, IMAGES_DIR, JOBS_DIR, LIPSYNC_DIR, UPLOADS_DIR, get_settings
from .db import init_db
from .rate_limit import rate_limit_middleware
from .routers import account, api_keys, ai_video, image_tools, thumbnails, admin, assets, audio, audio_tools, auth, avatar, billing, brand_kits, images, lipsync, music, recipes, referrals, repurpose, slideshow, stats, translate, videos, voices
from .worker import start_workers, stop_workers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_workers()
    yield
    stop_workers()


app = FastAPI(
    title="AI Video Generator", version="1.0.0", lifespan=lifespan,
    docs_url="/docs" if get_settings().ENABLE_API_DOCS else None,
    redoc_url="/redoc" if get_settings().ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if get_settings().ENABLE_API_DOCS else None,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    """Baseline hardening headers every real deployment should send -- cheap, no
    external dependency, and doesn't change behavior for anyone (browsers that don't
    understand a header just ignore it)."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.middleware("http")(rate_limit_middleware)

app.include_router(auth.router)
app.include_router(account.router)
app.include_router(api_keys.router)
app.include_router(videos.router)
app.include_router(thumbnails.router)
app.include_router(image_tools.router)
app.include_router(ai_video.router)
app.include_router(voices.router)
app.include_router(repurpose.router)
app.include_router(assets.router)
app.include_router(translate.router)
app.include_router(audio.router)
app.include_router(images.router)
app.include_router(avatar.router)
app.include_router(audio_tools.router)
app.include_router(music.router)
app.include_router(brand_kits.router)
app.include_router(recipes.router)
app.include_router(slideshow.router)
app.include_router(stats.router)
app.include_router(lipsync.router)
app.include_router(billing.router)
app.include_router(referrals.router)
app.include_router(admin.router)
app.include_router(admin.ui_router)

# Serve rendered videos/thumbnails: /media/{job_id}/output.mp4
app.mount("/media", StaticFiles(directory=str(JOBS_DIR)), name="media")
# Serve user-uploaded source material (repurpose source videos, reference images)
app.mount("/media-uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="media-uploads")
# Serve standalone script-to-audio output: /media-audio/{audio_id}/output.mp3
app.mount("/media-audio", StaticFiles(directory=str(AUDIO_DIR)), name="media-audio")
# Serve standalone image-generator output: /media-images/{image_id}/output.png
app.mount("/media-images", StaticFiles(directory=str(IMAGES_DIR)), name="media-images")
# Serve avatar (D-ID) video output: /media-avatar/{job_id}/output.mp4
app.mount("/media-ai-video", StaticFiles(directory=str(AI_VIDEO_DIR)), name="media-ai-video")
app.mount("/media-avatar", StaticFiles(directory=str(AVATAR_DIR)), name="media-avatar")
# Serve audio tools output (sound effects / noise removal / voice changer): /media-audio-tools/{job_id}/output.mp3
app.mount("/media-audio-tools", StaticFiles(directory=str(AUDIO_TOOLS_DIR)), name="media-audio-tools")
# Serve Brand Kit logos: /media-brand-kits/{kit_id}/logo.<ext>
app.mount("/media-brand-kits", StaticFiles(directory=str(BRAND_KITS_DIR)), name="media-brand-kits")
# Serve local lip-sync (SadTalker) output: /media-lipsync/{job_id}/output.mp4
app.mount("/media-lipsync", StaticFiles(directory=str(LIPSYNC_DIR)), name="media-lipsync")


@app.get("/api/health")
async def health():
    return {"status": "ok"}
