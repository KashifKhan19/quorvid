"""
Central configuration. Every third-party integration is optional — the app
is designed to run and produce a real video with ZERO API keys configured
(template script writer + free edge-tts voices + generated gradient
backgrounds), and to transparently upgrade quality as keys are added.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BACKEND_DIR / "storage"
JOBS_DIR = STORAGE_DIR / "jobs"
CACHE_DIR = STORAGE_DIR / "cache"
UPLOADS_DIR = STORAGE_DIR / "uploads"
IMAGE_UPLOADS_DIR = STORAGE_DIR / "uploads" / "images"
AUDIO_DIR = STORAGE_DIR / "audio"
IMAGES_DIR = STORAGE_DIR / "images"  # standalone image-generator output (separate from video scene visuals)
AVATAR_DIR = STORAGE_DIR / "avatars"  # D-ID talking-head avatar videos
AI_VIDEO_DIR = STORAGE_DIR / "ai_video"  # standalone AI video clips (Replicate)
AUDIO_TOOLS_DIR = STORAGE_DIR / "audio_tools"  # sound effects / noise removal / voice changer output
MUSIC_PREVIEW_DIR = STORAGE_DIR / "cache" / "music_previews"  # cached short previews of each background-music style
BRAND_KITS_DIR = STORAGE_DIR / "brand_kits"  # per-kit logo files: brand_kits/{kit_id}/logo.<ext>
LIPSYNC_DIR = STORAGE_DIR / "lipsync"  # local, free, no-API talking-head videos (SadTalker)
DB_PATH = STORAGE_DIR / "app.db"

# SadTalker lives in its own dedicated Python env/checkout (backend/sadtalker_env,
# backend/sadtalker_repo) rather than the main app's venv/requirements.txt -- it's a real
# PyTorch ML pipeline, a categorically heavier and more failure-prone dependency than
# everything else here (ffmpeg, edge-tts, OpenCV), so it's deliberately isolated and
# entirely optional: the feature just reports itself unconfigured if this isn't set up,
# same fail-open pattern as every other optional integration in this app.
SADTALKER_REPO_DIR = BACKEND_DIR / "sadtalker_repo"
SADTALKER_ENV_PYTHON = BACKEND_DIR / "sadtalker_env" / "Scripts" / "python.exe"
SADTALKER_CHECKPOINTS_DIR = SADTALKER_REPO_DIR / "checkpoints"
SADTALKER_GFPGAN_DIR = SADTALKER_REPO_DIR / "gfpgan"

for d in (STORAGE_DIR, JOBS_DIR, CACHE_DIR, UPLOADS_DIR, IMAGE_UPLOADS_DIR, AUDIO_DIR, IMAGES_DIR, AVATAR_DIR, AI_VIDEO_DIR, AUDIO_TOOLS_DIR, MUSIC_PREVIEW_DIR, BRAND_KITS_DIR, LIPSYNC_DIR):
    d.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    # Features switched off for this deployment, comma separated. Names: avatar, voice_clone, voice_changer, lipsync.
    # Hidden in the app's menus AND refused by the server (see deps.ensure_feature).
    DISABLED_FEATURES: str = ""
    # The interactive API documentation (/docs, /redoc, /openapi.json). Handy while developing; off by default so a
    # public server doesn't hand strangers a map of every endpoint. Set ENABLE_API_DOCS=true locally if you want it.
    ENABLE_API_DOCS: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Script writing (LLM) -------------------------------------------------
    # Any OpenAI-compatible chat-completions endpoint works: OpenAI, Groq
    # (free tier, recommended), OpenRouter, Together, local Ollama, etc.
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = "openai/gpt-oss-120b"

    # --- Voice / TTS ------------------------------------------------------------
    ELEVENLABS_API_KEY: str = ""  # optional: premium voice cloning / ultra-realistic voices

    # --- Stock visuals ------------------------------------------------------------
    PEXELS_API_KEY: str = ""   # free: https://www.pexels.com/api/
    PIXABAY_API_KEY: str = ""  # free: https://pixabay.com/api/docs/

    # --- AI image generation (optional upgrade over stock) -----------------------
    STABILITY_API_KEY: str = ""   # https://platform.stability.ai/
    REPLICATE_API_KEY: str = ""   # https://replicate.com/

    # --- Avatar (talking-head) video generation -----------------------------------
    D_ID_API_KEY: str = ""   # https://studio.d-id.com/ -- format is "user:secret" already, used as HTTP Basic auth

    # --- AI-generated video clips (optional, paid, per-second billed) -----------------
    RUNWAY_API_KEY: str = ""   # https://dev.runwayml.com -- unified access to several video-gen models

    # --- Rendering ------------------------------------------------------------
    USE_GPU_ENCODING: bool = False  # set true to use NVENC if you have an Nvidia GPU
    MAX_CONCURRENT_JOBS: int = 2

    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:5174", "http://127.0.0.1:5174",
            ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_comma_separated(cls, v):
        # `NoDecode` stops pydantic-settings from trying to JSON-decode the raw env
        # string itself -- without it, anything other than a literal JSON array
        # (e.g. '["a","b"]') hard-crashes the whole app at startup, before this
        # validator even runs. Accept the natural comma-separated form a .env file
        # actually gets written in, but still accept a JSON array too.
        if isinstance(v, str) and v.strip():
            stripped = v.strip()
            if stripped.startswith("["):
                import json
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return v

    # --- Accounts (Google login) -----------------------------------------------
    # Same optional-integration philosophy as every provider key above: if these
    # aren't set, the app runs exactly as it always has -- single local user, no
    # login wall, nothing gated -- so local development never needs real Google
    # credentials. Set both to actually require sign-in (the real production mode).
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    # The exact callback URL registered in Google Cloud Console for this deployment --
    # must match exactly. IMPORTANT: this must point at the FRONTEND's own origin
    # (proxied through to the backend -- see frontend/vite.config.js's dev proxy, or
    # the production reverse-proxy setup in the README), NOT the backend's origin
    # directly. Reason: the session cookie is SameSite=Lax, and a browser with
    # third-party-cookie blocking on (default in current Chrome, always-on in Safari)
    # will silently drop it if it's ever set while the top-level page is on a
    # genuinely different origin than the one the frontend's own fetch() calls use.
    # Routing the OAuth callback through the same origin as the frontend (via a
    # proxy) keeps the whole login handshake first-party throughout.
    # Local dev: http://localhost:5174/api/auth/google/callback (Vite's dev proxy
    # forwards /api to the backend). Production: https://yourdomain.com/api/auth/
    # google/callback (your reverse proxy forwards /api to the backend the same way).
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:5174/api/auth/google/callback"
    # Where to send the browser after a successful login.
    FRONTEND_URL: str = "http://localhost:5174"
    # Signs the login session cookie -- MUST be a real, persistent random value in
    # production (a fresh one is generated at startup if unset, which is fine for
    # local dev but invalidates every session on every restart, so it is NOT
    # acceptable for a real deployment). Generate one with:
    #   python -c "import secrets; print(secrets.token_urlsafe(48))"
    SESSION_SECRET_KEY: str = ""
    # Free-tier safety net: how many jobs (of any kind) a non-admin user can create
    # per rolling 24h, REGARDLESS of credit balance -- a rate/abuse safety net (can't
    # script-hammer the render queue), not the spending gate anymore. Credits (see
    # billing settings below) are what actually charge for usage; this just caps raw
    # request *rate*. Kept generous by default since credits already gate cost. 0 or
    # negative = unlimited. Per-user override possible via the admin panel.
    DEFAULT_DAILY_QUOTA: int = 50

    # --- Bot protection (Cloudflare Turnstile) ----------------------------------
    # Same optional pattern -- if unset, the login gate simply skips the human-
    # verification step rather than breaking.
    TURNSTILE_SITE_KEY: str = ""    # public, safe to expose to the frontend
    TURNSTILE_SECRET_KEY: str = ""  # backend-only, verifies the token server-side

    # --- Rate limiting ------------------------------------------------------------
    # Only turn this on if this app sits behind exactly ONE reverse proxy you
    # control (e.g. the nginx container in this repo's own docker-compose.yml) --
    # rate_limit.py then trusts the LAST entry in X-Forwarded-For, which only that
    # proxy could have appended. If there's no reverse proxy, or more than one hop
    # between the real client and it, leave this off -- the fallback (the raw TCP
    # peer address) is spoof-proof but would be the proxy's own IP, shared by
    # every user, if one IS actually in front of this.
    TRUST_PROXY_HEADERS: bool = False

    # --- Billing (Stripe) -- prepaid credits ---------------------------------------
    # Same optional pattern as every other integration: if unset, credit checks are
    # skipped entirely (nothing is gated on credits) so local dev never needs a real
    # Stripe account. Set all three to actually require credits for paid actions.
    # https://dashboard.stripe.com/apikeys (use a TEST key while developing --
    # starts with sk_test_/pk_test_ -- switch to sk_live_/pk_live_ only when ready
    # to take real payments).
    # Payment provider. Paddle (merchant of record) is the one that works for sellers in Pakistan; Stripe
    # is kept as an alternative. "auto" = Paddle if its keys are set, else Stripe.
    PAYMENT_PROVIDER: str = "auto"
    PADDLE_API_KEY: str = ""
    PADDLE_CLIENT_TOKEN: str = ""  # public, safe for the browser (opens the payment box)
    PADDLE_WEBHOOK_SECRET: str = ""  # from the notification destination; optional (browser-confirm also fulfills)
    PADDLE_ENVIRONMENT: str = "sandbox"  # "sandbox" (fake money) or "live"
    # Test payments hand out REAL credits, so while Paddle is in sandbox nobody can buy unless this is switched on
    # on purpose (only while the owner is testing). Live Paddle needs no switch.
    ALLOW_TEST_PURCHASES: bool = False
    # Emergency brake: true closes buying credits at once (existing credits and everything else keep working).
    PURCHASES_PAUSED: bool = False
    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""  # public, safe to expose to the frontend
    # From the Stripe Dashboard webhook endpoint you create pointing at
    # <your-domain>/api/billing/webhook (or via `stripe listen` for local testing) --
    # verifies a webhook request genuinely came from Stripe, not a spoofed POST.
    STRIPE_WEBHOOK_SECRET: str = ""

    # --- Owner-only admin (see services/admin_auth.py and SECURITY-REVIEW.md) ------------------------------------------
    # Off unless true. Even then the admin addresses answer ONLY requests that arrive directly on the private admin port
    # (an SSH tunnel to the server) -- anything that came through the public web proxies is refused as "not found".
    ADMIN_ENABLED: bool = False
    # scrypt hash of the owner's password and the base32 secret of the owner's authenticator app. Both are generated by
    # backend/scripts/admin_setup.py -- never type a real password into .env.
    ADMIN_PASSWORD_HASH: str = ""
    ADMIN_TOTP_SECRET: str = ""


    # Where customers can reach you (shown on the in-app Help page, and what the Terms /
    # Privacy Policy's "contact method listed on the site" refers to). Blank = no contact
    # line is shown at all rather than a placeholder.
    SUPPORT_EMAIL: str = ""

    # Speech-to-text engine for Shorts-from-video and Translate: "auto" uses hosted Whisper
    # (Groq, same key as LLM_API_KEY) when the LLM provider is Groq -- much faster than the
    # on-CPU model and multilingual -- and falls back to local faster-whisper on any failure;
    # "local" always uses the on-CPU model.
    TRANSCRIPTION_PROVIDER: str = "auto"

    @property
    def paddle_configured(self) -> bool:
        return bool(self.PADDLE_API_KEY and self.PADDLE_CLIENT_TOKEN)

    @property
    def stripe_configured(self) -> bool:
        return bool(self.STRIPE_SECRET_KEY and self.STRIPE_WEBHOOK_SECRET)

    @property
    def payment_provider(self) -> str | None:
        """"paddle", "stripe", or None when no provider is set up (billing off)."""
        want = (self.PAYMENT_PROVIDER or "auto").lower()
        if want == "paddle":
            return "paddle" if self.paddle_configured else None
        if want == "stripe":
            return "stripe" if self.stripe_configured else None
        if self.paddle_configured:
            return "paddle"
        return "stripe" if self.stripe_configured else None

    @property
    def billing_configured(self) -> bool:
        return self.payment_provider is not None

    @property
    def purchases_open(self) -> bool:
        """Customers may buy credits: billing is set up AND it is real money (or the owner switched test buying on)."""
        if not self.billing_configured or self.PURCHASES_PAUSED:
            return False
        if self.payment_provider == "paddle" and self.PADDLE_ENVIRONMENT.lower() != "live":
            return self.ALLOW_TEST_PURCHASES
        if self.payment_provider == "stripe" and self.STRIPE_SECRET_KEY.startswith("sk_test"):
            return self.ALLOW_TEST_PURCHASES
        return True

    @property
    def disabled_features(self) -> set[str]:
        return {f.strip().lower() for f in self.DISABLED_FEATURES.split(",") if f.strip()}

    @property
    def auth_configured(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)

    @property
    def turnstile_configured(self) -> bool:
        return bool(self.TURNSTILE_SITE_KEY and self.TURNSTILE_SECRET_KEY)

    @property
    def llm_configured(self) -> bool:
        return bool(self.LLM_API_KEY)

    @property
    def elevenlabs_configured(self) -> bool:
        return bool(self.ELEVENLABS_API_KEY)

    @property
    def pexels_configured(self) -> bool:
        return bool(self.PEXELS_API_KEY)

    @property
    def pixabay_configured(self) -> bool:
        return bool(self.PIXABAY_API_KEY)

    @property
    def d_id_configured(self) -> bool:
        return bool(self.D_ID_API_KEY)

    @property
    def runway_configured(self) -> bool:
        return bool(self.RUNWAY_API_KEY)

    @property
    def replicate_configured(self) -> bool:
        return bool(self.REPLICATE_API_KEY)

    @property
    def ai_video_provider_configured(self) -> bool:
        """Any provider able to turn an image/prompt into a video clip."""
        return self.runway_configured or self.replicate_configured


@lru_cache
def get_settings() -> Settings:
    return Settings()
