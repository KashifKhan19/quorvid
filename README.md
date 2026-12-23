# Quorvid

Self-hosted video generator. Type a topic or paste a script, and it writes the scenes, records the narration, finds pictures or clips, adds captions and gives you a finished MP4 in vertical, wide or square format.

![Dashboard](docs/screenshots/dashboard.png)

It runs without any API keys, using template scripts, the free `edge-tts` voices and generated backgrounds. Adding keys for a language model, stock footage or ElevenLabs improves the result.

## Features

- Create a video from a topic or your own script, one at a time or in batches
- Captions that highlight each word as it is spoken
- Cut a long video into Shorts, or dub one into another language
- Image generator, slideshows, avatar videos, text to audio and audio tools
- Brand kits for logo, colours and captions
- Google sign-in, prepaid credits with Stripe, referrals and rate limits, all off until you set them up
- Separate admin panel for users, credits, pricing and jobs

| Create a video | Translate |
|---|---|
| ![Create video](docs/screenshots/create-video.png) | ![Translate](docs/screenshots/translate.png) |

![Image generator](docs/screenshots/image-generator.png)

## How a video is made

1. **Script.** A language model writes it. With no key set, a template does. You can also paste your own.
2. **Scenes.** Each scene gets narration with word timings and a matching clip, photo or generated background, cut to the length of the narration.
3. **Final render.** FFmpeg joins the scenes, burns in the captions, mixes in quiet music and encodes the file.

Jobs wait in a queue and render in the background, so the site stays responsive.

## Built with

| Folder | What it is | Stack |
|---|---|---|
| `backend` | API and rendering, over 100 endpoints | Python, FastAPI, SQLite, FFmpeg |
| `frontend` | Customer app | React, Vite |
| `admin` | Owner's panel | React, Vite |
| `website` | Marketing site | HTML, CSS, JavaScript |
| `mcp-server` | Lets AI assistants use the API | Python |

## Running it

You need Python 3.10 or newer, Node.js and FFmpeg.

```bash
cd backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy .env.example .env         # keys are optional
venv\Scripts\python -m uvicorn app.main:app --reload --port 8420
```

```bash
cd frontend
npm install
npm run dev                    # http://localhost:5173
```

There is also a `docker-compose.yml` that runs the backend and serves the frontend through nginx.

## More

- [Full guide](docs/GUIDE.md): deployment, sign-in, payments, lip-sync setup, known limits
- [Backend checks](backend/tests/README.md)
- [Third-party software and licences](THIRD-PARTY.md)
