# CPU-only production image for the main app. Deliberately does NOT include
# sadtalker_env/sadtalker_repo (Lip Sync) -- that's a real PyTorch ML pipeline
# that needs a GPU box, and this project's own plan is "CPU VPS now, GPU/Lip
# Sync later" (see TODO.md). Lip Sync just stays gracefully "not configured"
# on this image -- lipsync_configured() already checks for those files on disk
# and the feature hides itself in the UI when they're missing, same as every
# other optional integration in this app.
FROM python:3.12-slim

# ffmpeg: used throughout (renderer.py, audio_tools, translation) for every
# encode/transcode/probe operation -- not optional at any tier of this app.
# libglib2.0-0: opencv-python-headless still needs it for some codec/plugin
# loading even in the "headless" build.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg libglib2.0-0 fontconfig fonts-dejavu-core fonts-liberation2 fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

# Caption styles ask for Windows font names (Arial Black, Arial, Verdana, Tahoma). Map them to fonts this image has,
# so Urdu/Arabic captions get real glyphs instead of empty boxes.
COPY fonts.conf /etc/fonts/conf.d/99-quorvid-aliases.conf
RUN fc-cache -f

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# The owner's admin panel (built from ../admin by deploy; served only on the private port -- see services/admin_auth.py)
COPY admin_ui ./admin_ui

# Job/media/database storage -- mount a volume here in production so generated
# videos and the SQLite DB survive a container restart/redeploy.
VOLUME ["/app/storage"]

EXPOSE 8420

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8420"]
