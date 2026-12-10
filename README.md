# Quorvid

A self-hosted AI video generator: give it a topic (or your own script) and it
writes/narrates/visualizes a fully rendered, captioned video at any length
and aspect ratio — 9:16 Shorts, 16:9 YouTube, or 1:1 feed posts. Includes a
mass-production mode for batching out many videos at once.

Includes (**Quorvid**): Google sign-in, prepaid credits via Stripe,
referrals, a standalone admin panel and a marketing site are all built in — each one optional
and off until you configure it. See [Credits, payments, referrals & admin](#credits-payments-referrals--admin)
and the [Launch checklist](#launch-checklist-what-you-still-have-to-do).

Works with **zero API keys** out of the box (template scripts + free
`edge-tts` voices + generated backgrounds), and transparently upgrades in
quality as you add free/paid keys.

## Architecture

```
ai video generator/
├── backend/            FastAPI + ffmpeg render pipeline
│   ├── app/
│   │   ├── main.py          FastAPI app, CORS, static media serving
│   │   ├── worker.py         in-process async job queue
│   │   ├── db.py             SQLite job store
│   │   ├── models.py          request/response schemas
│   │   ├── routers/           /api/videos, /api/voices, /api/capabilities
│   │   └── services/
│   │       ├── script_writer.py   LLM (any OpenAI-compatible API) + template fallback
│   │       ├── tts.py              edge-tts (free) / ElevenLabs, word-level timings
│   │       ├── media_sourcing.py    Pexels/Pixabay/AI-image/gradient-fallback per scene
│   │       ├── visual_fallback.py    procedural gradient backgrounds (no network needed)
│   │       ├── captions.py          karaoke-style synced .ass subtitle builder
│   │       ├── renderer.py           ffmpeg: Ken Burns, crop/trim, concat, mix, encode
│   │       └── pipeline.py            orchestrates the full script→video run
│   └── storage/          jobs/ (rendered output), cache/ (downloaded media), assets/music/
├── frontend/            React + Vite customer app: sidebar shell, one page per tool,
│                        Buy credits, Refer a friend, Help & guide
├── admin/               Standalone owner-only admin panel (users, credits, pricing, jobs)
│                        — separate Vite app on :5175, NOT meant for the public deployment
├── website/             Static marketing/landing site (plain HTML/CSS/JS, own README)
└── docker-compose.yml   backend + nginx (serves frontend, proxies /api and /media*)
```

**Why this stack**: the hard parts (TTS, audio/video processing, and later
Whisper-based transcription for the shorts-repurposing feature) are all
Python-native — a Python backend avoids shelling out to a second language.
React gives a fast, polished UI. Both sides scale independently later
(swap the in-process job queue for Celery+Redis, swap SQLite for Postgres,
without touching the API surface).

## How a video gets made

1. **Script** — either you paste one (blank line = new scene), or you give
   a topic and it's written for you (LLM if configured, otherwise a
   structured template so the pipeline never blocks).
2. **Per scene**: narration is synthesized with word-level timestamps, a
   matching stock video/photo is fetched (or an AI image, or — with zero
   keys — a procedurally generated gradient card), and a Ken-Burns/crop
   clip is rendered to match the narration's exact duration.
3. **Assembly**: all scene clips + audio are concatenated, karaoke-style
   captions are burned in from the word timestamps (breaking cleanly at
   scene/sentence boundaries), background music is mixed in low, and the
   final video is encoded (H.264, or NVENC if you enable GPU encoding).

## Setup

**Backend**
```bash
cd backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy .env.example .env        # then optionally add API keys, see below
venv\Scripts\python -m uvicorn app.main:app --reload --port 8420
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. The frontend expects the backend at
`http://127.0.0.1:8420` (see `frontend/.env.development`).

> This repo also has a `.claude/launch.json` entry (`video-generator-frontend`)
> registered in the sibling `opportunityhub` project for previewing via the
> Claude Code browser pane — it points at a space-free junction
> `C:\Users\<you>\vidgen-frontend` → `frontend/` (Windows/npm doesn't handle
> `--prefix` paths with spaces well). Harmless to delete if you don't use it.

### Local lip-sync setup (optional)

The Lip Sync tab (local, free, no API key -- the offline alternative to the D-ID Avatar
tab) runs a real PyTorch model ([SadTalker](https://github.com/OpenTalker/SadTalker)),
a categorically heavier dependency than everything else in this app. It lives in its own
dedicated environment, not `backend/venv`, and is entirely optional -- skip this and every
other feature still works; the Lip Sync tab just reports itself "not set up" until you do.

**Licensing, checked deliberately before building this**: SadTalker's own code (Apache
2.0), its core checkpoints, and the Deep3DFaceRecon checkpoint it depends on (MIT) are
all genuinely free for commercial use. Its optional `--enhancer gfpgan` flag is NOT --
it pulls in NVIDIA's non-commercial-only StyleGAN2 code -- so this integration never
passes that flag and never downloads the GFPGAN model weights. Basic (non-enhanced)
inference still produces a real animated talking video; the enhancer only sharpens it
afterward.

```bash
cd backend

# 1. A dedicated Python 3.10 env (SadTalker's dependency pins are old; a newer Python
#    can fail to find compatible wheels). Adjust the python3.10 path for your machine.
"C:\path\to\python3.10\python.exe" -m venv sadtalker_env

# 2. PyTorch -- pick ONE:
sadtalker_env\Scripts\pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124   # NVIDIA GPU (much faster)
sadtalker_env\Scripts\pip install torch torchvision torchaudio                                                       # CPU only

# 3. Clone SadTalker and install its requirements
git clone --depth 1 https://github.com/OpenTalker/SadTalker.git sadtalker_repo
sadtalker_env\Scripts\pip install -r sadtalker_repo\requirements.txt

# 4. Two real compatibility patches needed for current package versions (confirmed live):
#    a) very new setuptools dropped pkg_resources, which librosa (an old pinned dep) still needs
sadtalker_env\Scripts\pip install "setuptools<81"
#    b) basicsr (gfpgan's dependency, imported at module load even though --enhancer is
#       never used) references a torchvision function that moved in newer torchvision --
#       edit sadtalker_env\Lib\site-packages\basicsr\data\degradations.py, change:
#         from torchvision.transforms.functional_tensor import rgb_to_grayscale
#       to:
#         from torchvision.transforms.functional import rgb_to_grayscale

# 5. Download the core checkpoints (~875MB total) -- NOT the gfpgan/weights ones, those
#    are enhancer-only and skipped deliberately (see licensing note above)
mkdir sadtalker_repo\checkpoints
cd sadtalker_repo\checkpoints
REM -f makes curl fail loudly (nonzero exit) on a bad response instead of silently
REM writing a truncated/partial file -- confirmed live that a plain `curl -sL` can
REM leave a corrupted-looking-fine .safetensors file that only errors much later,
REM deep inside SadTalker's own model loading.
for /f %f in ("mapping_00109-model.pth.tar" "mapping_00229-model.pth.tar" "SadTalker_V0.0.2_256.safetensors" "SadTalker_V0.0.2_512.safetensors") do curl -fL -o %f "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc/%f"
REM Sanity-check sizes afterward (curl -f still won't catch every truncated transfer) --
REM ~155MB / ~155MB / ~725MB / ~725MB respectively; if one looks far short, re-run its
REM curl line with `-C -` appended to resume rather than re-downloading from scratch.
dir
cd ..\..

# 6. Restart the backend -- GET /api/lipsync/configured (and the Lip Sync tab) should now report true
venv\Scripts\python -m uvicorn app.main:app --reload --port 8420
```

## Deployment (accounts, bot protection, going live)

Everything below is optional and additive -- with no accounts/`.env` values set, the app
runs exactly as described above: one implicit local user, no login wall, nothing gated.
Set these up when you're ready to actually put this in front of real users.

> **Docker Compose setup verified live** (see TODO.md for the full troubleshooting
> writeup, including a real Docker Desktop virtualization-detection issue hit and
> fixed along the way): both images build clean, `/api/health` and `/api/auth/config`
> are reachable through the nginx reverse proxy, a real job renders successfully
> inside the backend container (ffmpeg/edge-tts both confirmed working in-image),
> its output media file serves correctly through nginx's proxy, and job data survives
> a `docker compose restart backend` via the persistent volume. What's still NOT been
> tested with real credentials: an actual Google OAuth round-trip (needs real
> `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`) and a real Turnstile site (the test above
> used Cloudflare's own published always-pass keys, not a real site).

### 1. Google sign-in

1. [Google Cloud Console](https://console.cloud.google.com/apis/credentials) → **Create
   Credentials → OAuth client ID** → Application type **Web application**.
2. **Authorized redirect URIs**: add `https://yourdomain.com/api/auth/google/callback`
   (production) and, if you also want Google login to work in local dev,
   `http://localhost:5174/api/auth/google/callback`.
   **This must point at your public/frontend domain, not the backend's internal
   host:port** -- see `backend/app/config.py`'s `GOOGLE_OAUTH_REDIRECT_URI` comment for
   why: the session cookie is `SameSite=Lax`, and a browser with third-party-cookie
   blocking on (default in current Chrome, always-on in Safari) silently drops it
   otherwise. This only works at all because the reverse proxy in front of this app
   (nginx in `docker-compose.yml`, or your own) serves the frontend AND proxies `/api`
   to the backend from the SAME origin.
3. Copy the **Client ID** and **Client Secret** into `backend/.env`:
   `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI`.
4. Set `FRONTEND_URL` to your real public URL, and `SESSION_SECRET_KEY` to a real
   persistent secret (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) --
   without it, every backend restart silently logs out every signed-in user.
5. Optionally set `ADMIN_EMAILS` (comma-separated) so specific accounts get admin access
   (the admin panel: user list, disable/enable, per-account `daily_quota`) on first sign-in.

Once `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` are set, the app starts requiring sign-in
and every job gets tagged with the signed-in account -- Library/Dashboard/batches only
ever show your own jobs (admins see everyone's).

### 2. Bot protection (Cloudflare Turnstile)

1. [Cloudflare dashboard → Turnstile](https://dash.cloudflare.com/?to=/:account/turnstile)
   → add a site → get a **Site Key** (public) and **Secret Key** (backend-only).
2. Put them in `backend/.env`: `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`.

Once set, the login page requires passing the Turnstile challenge before the Google
sign-in button becomes clickable -- verified live against Cloudflare's real API using
their own published always-pass test keys (`1x00000000000000000000AA` /
`1x0000000000000000000000000000000AA`), useful for testing this yourself before
switching to real keys.

### 3. Free-tier quota & rate limiting

- `DEFAULT_DAILY_QUOTA` (default 5): how many jobs a non-admin account can create per
  rolling 24h before a clean "contact us" message instead of a raw error. Override per
  account via the admin panel. Admins and the local (no-auth-configured) user are never
  limited.
- Raw request-flood protection (distinct from the above, applies whether signed in or
  not): 300 req/min general; 20 req/min on the brute-forceable `/api/auth/*` routes (login start/callback, Turnstile verify, logout) -- counted separately from general traffic, and `/api/auth/config` + `/api/auth/me` (called on every page load) use the general limit -- per IP, always on, no config
  needed -- except `TRUST_PROXY_HEADERS`, which see below.

### 4. Running it

**Docker Compose** (`docker-compose.yml` at the repo root) builds the backend and an
nginx container that serves the built frontend and reverse-proxies `/api`+`/media*` to
the backend -- same-origin, which the session cookie depends on:

```bash
cp backend/.env.example backend/.env   # fill in the values from steps 1-3 above
docker compose up -d --build
```

This exposes the app on `localhost:8080`. Put your own TLS-terminating reverse proxy (or
a service like Caddy/Cloudflare Tunnel) in front of that with your real domain --
`docker-compose.yml` deliberately doesn't take an opinion on certificates.

`TRUST_PROXY_HEADERS=true` is already set for the `backend` service in
`docker-compose.yml`, since nginx is the one trusted hop directly in front of it in this
exact setup -- leave it `false` (the default) for any other topology unless you've
confirmed exactly one proxy sits between the real client and this app.

**Without Docker**: run `backend` (uvicorn) and a `npm run build && npm run preview` (or
serve `frontend/dist` some other way) behind your own reverse proxy configured the same
way as `frontend/nginx.conf` -- one domain, `/api` and `/media*` proxied to the backend,
everything else served as the static frontend build.

### 5. Lip Sync on this setup

The CPU-only `backend/Dockerfile` deliberately does NOT include the SadTalker
environment (a real PyTorch ML pipeline -- see the local setup section above) -- Lip
Sync just stays gracefully "not configured" (the tab reports so, the feature hides
itself) until you add a GPU box, per this project's own "CPU VPS now, GPU/Lip Sync
later" plan. Every other feature works fully on the CPU-only setup.

### 6. Terms of Service / Privacy Policy / Refund Policy

These live on the **marketing website**, not in the app: `website/terms/index.html`, `website/privacy/index.html`,
`website/refund/index.html` (the app links to them via `VITE_SITE_URL`, default `https://quorvid.com`). They
name the operator (an individual) and the support address, and describe the real behavior of the app
(prepaid credits via Paddle, the 14-day unused-pack refund, deletion, which providers see which data).
They were written without a lawyer -- see TODO.md. If your name/email/country change, find-and-replace
`YOUR NAME` and `support@quorvid.com` in those three files and the website footers.

## Credits, payments, referrals & admin

All of this is **off until configured**: with no Stripe keys nothing is gated on credits,
and with no Google keys the app runs as one implicit admin user, never charged.

### How credits work

- Each generation costs a fixed number of credits, deducted **before** the job starts
  (`services/auth.py::check_and_deduct_credits`). Admins and the local no-auth user are
  never charged.
- Default prices (all editable at runtime in the admin panel -- they're DB rows, not code):
  video 10, image 5, AI thumbnail 5, image upscale 3, remove background 5, avatar 40, lip sync 5, slideshow 5, script-to-audio 3, sound effect 3,
  noise removal 3, voice changer 5, translation 10, shorts 8 *per short*, voice clone 20.
- **Customers see the price before they click**: every Generate button shows "Uses N
  credits" (`GET /api/billing/costs`; batch/bulk/shorts multiply by item count). Nothing is
  shown to uncharged users.
- **Failed jobs are refunded automatically.** Each job stores `credits_charged`; the first
  time a job's status becomes `failed`, `JobStore.update` flips `credits_refunded` in the
  same write and grants the credits back (ledger reason `refund`, shown as "Refund (failed
  job)" in the credit history). Idempotent. A batch where a later item can't be afforded
  cancels the earlier items and refunds them. Voice cloning (not a job) refunds directly.
- **Use from an AI assistant.** Users can create personal API keys (app -> Connect to Claude) and connect Claude Desktop / Claude Code
  with `mcp-server/quorvid_mcp.py` -- see `mcp-server/README.md`. Keys are hash-only, allowlisted and have a daily credit limit.
- Every account also gets a free daily credit pool (default 6, admin-editable) that pays for the free-for-us tools only
  (Basic videos, slideshows, standard-voice audio/translation, shorts) -- see `services/pricing.py` and PRICING-PLAN.md.
- New accounts get a signup bonus (default 15 credits); referrals reward the referrer a % of
  the referee's first purchase (default 20%) and give the referee a discount (default 15%).
  All three numbers are editable in the admin panel.

### Getting more out of the provider APIs

- **Narration quality (ElevenLabs).** The Create page's *Narration style* (Balanced / Expressive /
  Steady) and *Voice quality* (Best = Multilingual v2, Fast = Flash v2.5, about half the characters
  billed) apply to ElevenLabs voices. Every scene is also sent with the previous/next scene's text
  so intonation flows across scene cuts. Fields: `narration_style`, `narration_quality`.
- **AI-composed music (ElevenLabs Music).** Pick *AI-composed (custom track)* as the music style
  on Create / Mass Produce for a unique instrumental per video type. Falls back to the built-in
  bed on any failure; tracks are cached so retries don't pay twice.
- **Thumbnail maker.** On any finished video: a high-contrast thumbnail with a short hook line
  burned in (LLM-written, editable). Background = AI image (Stability, costs credits) or the
  video's own best caption-free frame (free; also the automatic fallback — and the refund path —
  if the AI image fails). `POST /api/videos/{id}/thumbnail`.
- **Image Generator aspect ratios.** Nine ratios (1:1, 16:9, 9:16, 4:5, 5:4, 3:2, 2:3, 21:9, 9:21).
  Stability snaps its output to a nearby multiple of 64, so results are center-cropped to the exact
  ratio. Videos still use the three ratios the render pipeline is built around (9:16, 16:9, 1:1).
- **AI Video (Replicate / ByteDance Seedance 1 Lite).** New *AI Video* page in the Studio group:
  describe a scene (text-to-video) or upload a picture to animate (image-to-video), in 7 shapes
  (16:9, 9:16, 1:1, 4:3, 3:4, 21:9, 9:21), 5 or 10 seconds, Standard (480p) or HD (720p). Billed per
  5 s of footage (`ai_video` 12 credits, `ai_video_hd` 24 -- from Replicate's published prices, check them
  against your real Replicate spend and adjust in the admin panel). Needs `REPLICATE_API_KEY`; failures
  refund automatically. The Create page's *AI-generated video clips* visual option now uses it too
  (Runway only as a fallback), animating a Stability still per scene. `POST /api/ai-video`.
- **Animate button.** Every finished image in the Image Generator has *Animate*: it opens the AI
  Video page with that image attached, a starter motion prompt, and the closest of the seven video
  shapes pre-selected (e.g. a 4:5 image -> 3:4). Uses the same `image_id` path as the API.
- **Image enhance tools (Stability).** On the Image Generator page: *Upscale 4x* and *Remove
  background* for any generated image (buttons on each result) or an uploaded photo (the
  *Enhance a photo* card). Upscaled images are saved as high-quality JPEG (a 4x PNG is ~20 MB);
  cut-outs are transparent PNGs. Inputs are auto-shrunk to Stability's limits (upscale: ~1 MP in;
  background removal: 4 MP max, confirmed against the live API). Credit keys `image_upscale` (3)
  and `image_remove_bg` (5); failures refund automatically. `POST /api/images/tools/{upscale|remove-background}`.
- **Fast transcription (Groq Whisper).** Shorts-from-video and Translate use Groq's hosted
  `whisper-large-v3-turbo` when the LLM provider is Groq (same key) — about 10x faster than the
  on-CPU model on a test clip and multilingual — and fall back to local faster-whisper on any
  failure. `TRANSCRIPTION_PROVIDER=local` forces the local engine.
- **Stripe receipts and refunds.** Customers get a *Receipts & billing* link (Stripe's hosted
  portal) after their first purchase; admins get a *Refund* button on the admin dashboard's
  recent purchases (full Stripe refund + credit clawback, capped at what's still in the balance).
  Enable the customer portal once in the Stripe Dashboard (Settings → Billing → Customer
  portal) or the link will error. Purchases made before this feature have no payment record and
  must be refunded in the Stripe Dashboard.

### Stripe setup

1. Stripe Dashboard → API keys → put `STRIPE_SECRET_KEY` and `STRIPE_PUBLISHABLE_KEY` in
   `backend/.env` (use `sk_test_`/`pk_test_` until you're ready for real money).
2. Developers → Webhooks → add endpoint `https://yourdomain.com/api/billing/webhook`,
   event `checkout.session.completed`; put its signing secret in `STRIPE_WEBHOOK_SECRET`.
   For local testing: `stripe listen --forward-to localhost:8420/api/billing/webhook`.
3. Payment is a Stripe-hosted Checkout page -- this app never sees card details. Credits are
   granted **only** from the signature-verified webhook (never the browser redirect) and
   idempotently, so a retried webhook can't double-credit.
4. Use Stripe's test card `4242 4242 4242 4242` to try a full purchase end to end.

Credit packages (default Starter 100 / $4.99, Popular 550 / $19.99, Pro 1500 / $49.99) are
edited in the admin panel.

### Admin panel (`admin/`)

A separate owner-only app -- run it locally, don't deploy it publicly.

```bash
cd admin && npm install && npm run dev      # http://localhost:5175
```

Generate a token (`python -c "import secrets; print(secrets.token_urlsafe(32))"`), put it in
`backend/.env` as `ADMIN_PANEL_TOKEN`, restart the backend, and paste it into the panel's
login screen. From there: a dashboard (analytics), users (disable, per-account daily quota,
add/remove credits), pricing (credit costs, packages, signup/referral numbers) and
moderation (browse and delete jobs -- note this doesn't yet remove the media files from
disk). Stripe's own Dashboard is where you see payments and issue money refunds. A real admin's Google
session cookie also works against every `/api/admin` endpoint. Add your own email to
`ADMIN_EMAILS` so you are admin (and exempt from charges) in the customer app too.

### Customer-facing pieces

- **Buy credits** page (balance, packages, purchase + credit history) and **Refer a friend**
  page (link, signups, purchases, credits earned) in the sidebar's Account group.
- **Help & guide** page: quick start, what each tool does, the live price list, tips, FAQ and
  a support-contact card. The contact card appears only when `SUPPORT_EMAIL` is set.
- The "integrations active" widget and any operator wording are **admin-only**; customers see
  plain "temporarily unavailable" messages instead. Lip Sync's sidebar entry hides itself
  until the server reports it's available.

### Marketing site (`website/`)

Static HTML/CSS/JS, no build. See `website-tools/WEBSITE-README.md` -- set the app URL in `js/config.js`,
add `assets/og-image.png`, and replace the placeholder `https://quorvid.com/` in the meta
tags, `robots.txt` and `sitemap.xml` with your real domain.

## Launch checklist (what you still have to do)

Nothing here is code -- it needs your accounts, money or a decision:

1. **Domain + TLS.** Buy the domain, run the Docker stack (`docker compose up -d --build`)
   and put a TLS-terminating proxy (Caddy / Cloudflare Tunnel / your host's load balancer)
   in front of port 8080. App and `/api` must share one origin.
2. **Google OAuth.** Create the OAuth client; redirect URI
   `https://yourdomain.com/api/auth/google/callback`; set `GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI`, `FRONTEND_URL`, a real persistent
   `SESSION_SECRET_KEY`, and `ADMIN_EMAILS`. (Not yet tested with real credentials.)
3. **Cloudflare Turnstile.** Create a site; set `TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY`.
4. **Stripe.** Create/verify the account, add live keys and the webhook (above), and run one
   real test purchase + a refund-to-yourself before announcing. (Not yet tested against real
   Stripe.)
5. **Provider keys with real credit.** The app is only as available as your provider
   accounts: LLM, ElevenLabs (Starter plan or higher for library voices/cloning), Pexels/
   Pixabay, Stability, D-ID, Runway as you want them. Watch their balances -- a drained key
   shows customers "temporarily unavailable" and fails (then refunds) their jobs.
6. **Check your prices cover your costs.** The default credit prices are guesses -- compare
   each feature's real provider cost per job with what a credit sells for, then adjust in
   the admin panel. Avatar (D-ID) and AI video clips (Runway) are the expensive ones.
7. **Legal.** Have a lawyer review Terms and Privacy and remove the "template" notice.
   Decide your refund policy for real-money purchases (failed *jobs* auto-refund credits;
   refunding *money* is a Stripe Dashboard action you do by hand).
8. **Support contact.** Set `SUPPORT_EMAIL` and make sure someone reads that inbox.
9. **Marketing site.** Set `QUORVID_APP_URL`, create the 1200×630 OG image, swap the
   placeholder domain in `website/`, deploy it (Vercel/Netlify/etc.).
10. **Backups.** All data is in the `backend_storage` Docker volume (SQLite DB + rendered
    media). Schedule snapshots; losing it loses credit balances and purchase history.
11. **GPU later (optional).** Lip Sync needs a GPU box; until then it stays hidden.
12. **Sizing.** Rendering is CPU-heavy. Start with a VPS with several cores and watch
    queue times; render concurrency is a known limit (see TODO.md).

## Upgrading quality (all optional)

| Key | What it unlocks | Cost |
|---|---|---|
| `LLM_API_KEY` (+ `LLM_BASE_URL`, `LLM_MODEL`) | Real AI-written scripts instead of templates. Any OpenAI-compatible endpoint works. | **Free** via [Groq](https://console.groq.com/keys) |
| `PEXELS_API_KEY` | Curated stock video **and** photo backgrounds, best quality/consistency | Free — [pexels.com/api](https://www.pexels.com/api/) |
| `PIXABAY_API_KEY` | More stock video/photo coverage | Free — [pixabay.com/api/docs](https://pixabay.com/api/docs/) |
| *(none needed)* | Wikipedia article photos — real images, always on as the no-key fallback before Pexels/Pixabay are configured | **Free, no signup** |
| `ELEVENLABS_API_KEY` | Premium/expressive voices, a browsable studio voice library (Voice Library tab), voice cloning (Clone Voice tab), and sound effects/noise removal/voice changer (Audio Tools tab) | Paid -- key must have Text to Speech + Voices (read/write) permissions; actually synthesizing with a library voice OR cloning both need at least the Starter plan (Free can list but not use library voices, and can't clone at all, via the API) |
| `STABILITY_API_KEY` | AI-generated (illustrated/custom) visuals instead of stock — scene-specific original illustrations for Movie Explainer / Game Lore | Paid |
| `D_ID_API_KEY` | Avatar/talking-head videos (Avatar Video tab) | Paid (free trial credits) |
| `RUNWAY_API_KEY` | Real AI-generated video clips instead of a panned still image ("AI-generated video clips" in the Visuals picker — must be explicitly chosen, never triggered by Auto) | Paid, no free tier — $0.03-0.28/sec depending on model, billed per second of generated footage |

Getting a Pexels key is still worth doing even with the Wikipedia fallback
active — Wikipedia's image is whatever happens to illustrate the matching
article (great for concrete/historical subjects, hit-or-miss for abstract
ones), while Pexels returns actual video clips and photography curated
for exactly this use case.

Drop real royalty-free `.mp3`/`.wav` files into `backend/storage/assets/music/`
to get real background music instead of the procedural ambient bed.

## Features (current)

- Script from a prompt (AI or template) **or** your own script
- Any length, any of 3 aspect ratios (9:16 / 16:9 / 1:1)
- Free, natural neural voices (edge-tts), curated per video type, or plug in ElevenLabs
- Word-level synced karaoke-style captions, burned in
- Stock video/photo sourcing per scene (Pexels/Pixabay with a free key),
  falling back to **real Wikipedia article photos with zero key required**
  (filtered to skip maps/diagrams-as-SVG/icons), then AI-generated images
  if configured, then a procedural gradient as the last-resort guarantee
  — the pipeline never gets stuck, and a from-scratch install still gets
  real photos, not just color cards
- Ken Burns pan/zoom on stills, **face-aware crop-to-fill** on video clips
  (detects the primary subject via OpenCV's YuNet face detector and tracks
  them across the whole clip with a smooth panning crop, not just one
  sampled frame -- falls back to plain centering when no face is found) + fades
- Background music mixing (your files, or a selectable no-copyright music
  library -- 5 procedural styles: calm/upbeat/dramatic/corporate/playful,
  each 100% algorithmically generated with its own chords/tempo/rhythm, so
  nothing is downloaded or licensed; `auto` picks a style matching the
  video type, or pin one and preview it before generating. Mixed low
  enough that narration always stays clearly audible over it -- see
  `GET /api/music/styles`)
- **Mass production**: queue up to 50 videos at once from a list of topics/scripts
- **Long-video → Shorts repurposing**: upload a video (or reuse one from
  your library), it's transcribed locally (faster-whisper, free, no key),
  scored for engaging/hook-worthy moments (LLM if configured, otherwise a
  heuristic blend of text signals + audio energy), and cut into multiple
  standalone shorts — reframed to vertical (face-aware), freshly captioned,
  spread across the source rather than clustered.
- Live progress tracking per job, a video library with thumbnails
- **Movie Explainer / Game Lore** video types: plot recap, ending analysis,
  or lore/story explainers for any film/show/game — written entirely as
  original commentary (never verbatim dialogue) and illustrated with
  generic mood/genre stock footage or AI art. Deliberately **never** uses
  real clips, screenshots, or posters from the actual work — see below.
- **Your own images**: upload image(s) with a short description on the
  Create tab. With an LLM key configured, the model itself decides
  placement — it sees both the actual scene content and your image
  descriptions together and judges real-world subject match, not shared
  wording (your caption and the narration are written independently and
  routinely share zero vocabulary). Without an LLM key, falls back to
  keyword overlap between the description and each scene. Scenes with no
  genuine match source visuals normally. Check **"Use my images for visuals
  only"** to build the whole video around your photos instead — no stock/AI
  visuals at all. In prompt mode this forces exactly one scene per image and
  has the LLM write narration around each photo (choosing the best story
  order), with every image guaranteed to be used exactly once; in script
  mode any scene the images don't clearly match still gets one of your
  photos (round-robin), never an outside visual.
- **Translate / dub a video** (Translate tab): translates the narration
  into another language (one LLM call, natural dubbing-style translation,
  not literal), re-voices it with an appropriate edge-tts voice for that
  locale (100+ languages including RTL scripts like Urdu/Arabic, free),
  and retimes the *existing* visuals to the new speech length rather than
  re-sourcing them. Works on **either** a video generated in this app
  (reuses its exact narration text + clip files) **or** any video uploaded
  from your computer (transcribed with faster-whisper first, same engine
  the Shorts-repurposing feature uses).
- **Library categories + search**: every video is tagged with a category
  (its video type, or "Shorts"/"Translated" for repurposed/dubbed videos,
  which inherit the source's original category where there is one) —
  filter by category or search by title on the Library tab.
- **Script to Audio**: narration-only output, no video — paste a script,
  get an MP3 back. Free by default (edge-tts), ElevenLabs automatically
  used instead if configured. Runs as a background job like everything
  else here rather than blocking the request: a genuinely long script
  (~8,000 characters) measured at 3m44s of synthesis time, which is fine
  as a background job with a status poll, not something to make an HTTP
  request sit and wait on.
- **Image Generator** (Image Generator tab): standalone prompt -> image, no
  video involved. Pick a style (photorealistic, cinematic, cartoon, anime,
  fantasy art, digital painting, watercolor, 3D render, sketch, minimalist)
  and an aspect ratio. AI generation (Stability) when a key is configured;
  without one, or if it's out of credits, falls back to a real stock photo
  matching your prompt (Pexels/Pixabay, then a zero-key Wikipedia search),
  then a placeholder card as a last resort — the result always says
  honestly which tier actually produced it rather than passing a stock
  photo off as AI art. Has its own **mass-produce mode**: paste a bulleted
  list of prompts (up to 50) and generate them all at once, one style +
  aspect ratio applied to all. Generated images get their own filterable
  category in the Library, alongside videos.
- **Mass Produce, bulk prompts**: paste a bulleted or numbered list
  (`- topic`, `1. topic`, etc.) into the topics box and each becomes its
  own video — the bullet/number marker is stripped automatically so it
  never ends up spoken as part of the narration.
- **Avatar Video** (Avatar Video tab): a talking-head presenter video via
  **D-ID** — write a script, pick a face (a stock presenter photo fetched
  live from Pexels, or paste any public image URL of your own), get a
  lip-synced video back. This is the one feature with no free fallback —
  requires `D_ID_API_KEY` (small free/trial credit balance to start), and
  the page shows your remaining credits live so you don't get surprised.
  Voice is Microsoft Azure neural TTS, proxied through D-ID itself — no
  separate Azure key needed.
- **Lip Sync tab**: the local, free, no-API-key alternative to Avatar Video --
  upload your own photo + a script, a real local ML model
  ([SadTalker](https://github.com/OpenTalker/SadTalker)) animates it to match
  generated narration, entirely on this machine (GPU-accelerated if you have
  one). Needs a one-time setup (see "Local lip-sync setup" above); reports
  itself honestly not-configured until then, same as every other optional
  integration. Deliberately never uses SadTalker's `--enhancer` mode (see the
  setup section for why) -- checked and confirmed the whole dependency chain
  used here is genuinely free for commercial use, not just free to run.
- **Voice Library tab**: browse ~23 ready-made studio voices (labeled by
  gender/accent/age/use-case, with instant audio preview) — usable on any
  plan tier that isn't Free, no cloning needed. Shows up as a "Voice
  library" group in the Create and Script to Audio voice pickers.
- **Clone Voice tab**: upload audio samples (or record directly in-browser
  via the mic — "Record now") of a real voice and get back a cloned voice,
  selectable anywhere via a "My cloned voices" group. No free fallback —
  needs `ELEVENLABS_API_KEY` with Voices (read/write) permission, on at
  least the Starter plan (Free doesn't support Instant Voice Cloning via
  the API, and can't actually synthesize with library voices via the API
  either — confirmed directly, a Free-tier key gets a 402 on a plain
  text-to-speech call). Both pages explain exactly which of those is
  missing rather than failing generically if either isn't in place yet.
- **Audio Tools tab**: three utilities on the same provider/plan, all
  confirmed working via direct API calls before building on them —
  **Sound effects** (text -> a short non-speech clip, e.g. "glass
  shattering"), **Remove noise** (clean a noisy recording, isolating the
  voice — useful before using it as a clone sample), and **Voice changer**
  (re-voice an existing recording into a different voice while keeping the
  original delivery/timing — unlike cloning, no script needed, just an
  existing performance). Checked first whether this provider could replace
  any of the app's *other* integrations (stock media, AI images, avatar
  video, script writing) — it can't; its API has no image/video generation
  or general text-generation capability, confirmed via `/v1/models` and
  direct endpoint probes, despite an "Image & Video Generation" permission
  category existing in its own dashboard.
- **AI-generated video clips** ("AI-generated video clips (paid, per-second)"
  in the Visuals picker on Create): real AI-generated video, not a still
  image panned with Ken Burns — animates a generated/sourced starting
  frame via a video-generation model. Requires `RUNWAY_API_KEY`; real
  per-second cost with no free tier, so this is the one visual tier that
  must be explicitly chosen and is never selected by "Auto". If generation
  fails for any reason (no credits, API error, not configured), the scene
  falls through to the same stock/AI-image/gradient waterfall "Auto" uses
  rather than breaking the render — verified live end-to-end with a real
  5-scene video where every scene hit "not enough credits" and correctly
  fell back to real stock footage.

- **One-stop-shop pack** (all zero-new-key, built on ffmpeg/OpenCV/Pillow + the existing
  optional LLM key):
  - **Multi-platform export**: check extra aspect ratios on Create and get a 9:16 + 16:9 +
    1:1 (or any combination) from one job -- reuses the sourced visuals and synthesized
    voice, only re-crops and re-encodes for each extra ratio.
  - **Loudness normalization**: every render is two-pass normalized to -14 LUFS (YouTube/
    Spotify's own standard) as a safe post-process step, on top of the existing vocals-
    stay-audible mix.
  - **SEO pack**: 3 title options + a description + hashtags, auto-written per video (uses
    your LLM key if configured, a sensible template if not) -- shown in the job result.
  - **Brand Kits** (Brand Kits tab): save a logo + default voice/music-style/caption-style +
    closing outro text once; pick it on Create and every video applies it automatically
    (logo watermarked bottom-right, outro as a closing title card).
  - **Recipes**: save a full Create-page settings combination by name, load it back in one
    click on a future video.
  - **Caption style themes**: Bold (karaoke-highlight, the default), Minimal, or Classic
    (plain subtitle bar) -- same word-synced timing, different look.
  - **Standalone subtitles**: .srt/.vtt written alongside the burned-in captions, for
    platforms that want a native caption upload instead of (or alongside) captions baked
    into the pixels.
  - **Smart thumbnails**: picks the sharpest of several sampled frames (not just a fixed
    timestamp) and overlays a bold headline pulled from the SEO pack.
- **Video templates** (the CapCut-style feature): 5 selectable edit templates --
  Classic/Smooth/Fast Cuts/Dynamic/Cinematic -- controlling the transition between
  scenes (real cross-dissolves/wipes/slides, not just fade-to-black) and Ken Burns
  pan/zoom intensity, on Create and Mass Produce.
- **Slideshow** (Slideshow tab): the literal CapCut-template experience -- upload your
  own photos, reorder them, add an optional caption per photo, pick a template + music +
  a Brand Kit, done. No AI script, no narration, no LLM call.
- **Dashboard** (the default landing tab): total content generated, broken down by kind
  (video/image/audio) and category, success rate, combined output duration, a rough
  estimated-editing-time-saved figure, and a 14-day activity chart -- computed server-side
  from every job in the store.
- **Auto-trim dead air**: an opt-in checkbox on Shorts-repurposing's and Translate's
  upload flow that cuts silence gaps out of an uploaded video (ffmpeg's own
  `silencedetect`, no external dependency) before it's analyzed -- a denser, tighter
  source makes for better shorts and shorter dubs.
- **Batch ZIP download** (Mass Produce): one click bundles every finished video in a
  batch into a single .zip, each in its own folder with its subtitles alongside it --
  no need to download 50 videos one at a time.

## Why Movie Explainer / Game Lore never touches real footage

This is a deliberate design constraint, not a missing feature. There is no
legitimate license to fetch actual movie/game clips or screenshots for
reuse in a third-party video, and "explanation" framing does not create
one — fair use is a case-by-case legal defense based on factors like how
much was used and its market effect, not a blanket permission, and this
kind of content is exactly what YouTube's Content ID flags automatically
(claims, demonetization, strikes, eventual channel termination on repeat
strikes). Building a scraper for this would actively work against a
channel built on it.

What the app does instead, and why each piece is safe:
- **Script**: the LLM is instructed to describe plot/characters/themes
  entirely in its own words (like a critic or summarizer) and never quote
  more than a short essential phrase of actual dialogue. Discussing a
  film's plot in your own words is ordinary, legal editorial commentary —
  the same thing every movie-review outlet does in text or video form.
- **Visuals**: search queries for these two video types are constrained to
  genre/mood/setting words only (e.g. "tense interrogation room", "ruined
  fantasy castle") — the LLM is told never to put the actual title or
  characters into a visual query, and this is enforced again in template
  mode (no LLM key) by stripping the topic out of the query entirely for
  these two types.
- **Wikipedia fallback is disabled for these two types specifically**:
  Wikipedia's lead image for a film/game article is very often its
  official poster/box art, hosted under a narrow "non-free, for
  identifying this specific encyclopedia article" exception that does not
  extend to reuse elsewhere. Safe for most topics (a real, freely-licensed
  photo), too risky to leave enabled here.
- **AI-generated scene illustrations** (needs `STABILITY_API_KEY`, paid):
  for these two video types, the LLM additionally writes an
  `illustration_prompt` per scene — a vivid, original description of that
  scene's specific composition/action/setting/lighting (e.g. "a cloaked
  wanderer with a cracked shield holds glowing shards, standing on a cliff
  overlooking a fractured landscape at sunrise"), always with generic
  character descriptions, never a copyrighted name or the title. This
  produces new artwork that evokes the actual story beat being narrated —
  closer to the real moment than generic mood stock footage — while still
  being original generated art, not a reproduction of any real frame. Used
  automatically first (ahead of stock) for these two types when a Stability
  key is configured and falls back to stock/gradient otherwise, same as
  every other visual source in this app.

## Known limitations / roadmap

- **Face-aware crop now tracks the subject across the whole clip** (several
  sampled frames turned into a smooth panning crop), not just one fixed
  window computed from a single frame -- verified with a person walking
  across frame: the old approach lost her by the end of the clip, the
  tracked version keeps her framed throughout. Falls back to a single
  static crop if no face is ever detected, same as before.
- **Long videos**: no longer capped. Scripts beyond ~5 minutes are now
  written as multiple chained LLM calls (each sized to stay safely under
  Groq's free-tier 8,000 tokens/minute limit), with each chunk given the
  story so far as context so it continues naturally instead of repeating
  itself, and the final chunk told to land a real conclusion. Verified
  with a real 10-minute (33-scene, 3-chunk) generation with no duplicate
  content and a coherent arc start to finish, plus a full rendered 6-minute
  video end to end through the actual pipeline.
- **Template script mode** (no LLM key) is functional but generic by
  design — plugging in a free Groq key is the single biggest realism
  upgrade, both for writing and for giving each scene a genuinely distinct
  visual search query.
- No auto-publish/export presets per platform.

### Fixed during development (worth knowing about)
- Reference-image matching originally worked by comparing keywords between
  a scene's narration and the image's description — but real narration
  (LLM-written or user-written) and a real image caption are written
  independently and routinely share zero exact vocabulary, so this rarely
  matched in practice. It was *guaranteed* broken for Movie Explainer/Game
  Lore specifically, since their visual queries are deliberately stripped
  of topic words for copyright reasons. Fixed by having the LLM decide
  image placement directly, with full context of both the actual scene
  content and the image descriptions together, judging real-world subject
  match rather than shared wording — verified with a genuinely
  zero-shared-vocabulary test case, a guaranteed-negative case (no false
  positive), and a full rendered video. Keyword overlap remains as the
  fallback only when no LLM key is configured at all.
- Template-mode scripts used to send every scene the *same* visual search
  query (since the narration always re-used the literal topic phrase),
  so a whole video would silently reuse one cached background. Fixed by
  rotating a per-scene "visual angle" so every scene gets a distinct query.
- All ffmpeg/whisper calls are CPU-bound and were originally invoked
  synchronously inside async request handlers — this blocked the entire
  server (including unrelated requests) for the duration of any render or
  transcription. Fixed by running them via `asyncio.to_thread`.
- Repurposing a video that already had burned-in captions (e.g. anything
  this app generated with `captions: true`) would burn a *second* set on
  top, producing overlapping/unreadable text. Fixed: the repurpose
  pipeline now detects this from the source job's own settings and skips
  re-captioning automatically (surfaced as a warning in the UI too).
- Stock media selection randomized across the whole first page of Pexels/
  Pixabay results instead of favoring their own relevance ranking, which
  occasionally surfaced clearly mismatched footage for specific/niche
  queries. Fixed by biasing selection to the top 2 results.
- LLM script requests had no explicit `max_tokens` -- "reasoning" models
  (Groq's gpt-oss family and similar) can spend their entire default token
  budget on hidden reasoning and return an empty final answer, which
  surfaced as an opaque `json_validate_failed` error with no hint it was a
  token-budget problem. This silently capped every LLM-written script at
  ~4 minutes regardless of the requested length. Fixed by setting an
  explicit budget and adding a one-retry backoff for 429 rate limits.
- Word-by-word karaoke captions (the per-word `{\kf...}` highlight tags)
  broke RTL scripts (Arabic/Urdu/Hebrew) in libass -- visibly garbled,
  disconnected glyphs. Fixed by detecting RTL text and rendering those
  lines as plain (un-tagged) text in a script-appropriate font (Tahoma),
  keeping full word-by-word highlighting for LTR languages. (A confusing
  false alarm during the same investigation -- stray English words
  appearing to "leak into" Urdu captions -- turned out to be a test-data
  artifact, not a second bug: the test used an already-captioned video as
  a stand-in upload, so its old burned-in English captions were visually
  overlapping the new Urdu ones. Documented as a real limitation for
  arbitrary third-party uploads in the Translate tab's UI.)

## How it was built

Built by Kashif Khan with AI assistance (Claude Code). I designed the features and architecture, directed the build, tested it and deployed it to a server myself.
