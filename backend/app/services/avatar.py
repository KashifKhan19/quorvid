"""
Talking-head avatar videos via D-ID (https://www.d-id.com/). Turns a face
photo + a script into a lip-synced talking video.

Unlike every other integration in this app, there is NO zero-key fallback
here -- D-ID is a paid service and there's no free way to generate a real
lip-synced talking video, so this feature is simply unavailable without a
D_ID_API_KEY configured (surfaced clearly in the UI, not silently degraded).

Two things D-ID's Talks API needs that this app has to work around, since
it normally runs entirely locally:
  1. A source face photo at a PUBLIC url -- D-ID's servers fetch it directly,
     they can't reach a file on your machine. Users can paste any public
     image URL; for convenience, `fetch_avatar_presets()` also offers a
     small set of stock presenter-style portraits sourced live from Pexels
     (already a public https URL, no hosting needed on our end).
  2. Voice: D-ID proxies Microsoft Azure's neural TTS internally, so a
     script + a standard Azure voice id is enough -- no separate Azure key.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from pathlib import Path
from typing import Optional

import httpx

from ..config import Settings

logger = logging.getLogger("app.avatar")

D_ID_BASE = "https://api.d-id.com"

# A curated subset of Azure's neural voices D-ID supports directly -- picked for natural
# quality and a spread of genders/accents, not the full multi-hundred-voice Azure catalog.
AVATAR_VOICES = [
    {"voice_id": "en-US-JennyNeural", "label": "Jenny (US, female)"},
    {"voice_id": "en-US-GuyNeural", "label": "Guy (US, male)"},
    {"voice_id": "en-US-AriaNeural", "label": "Aria (US, female)"},
    {"voice_id": "en-US-DavisNeural", "label": "Davis (US, male)"},
    {"voice_id": "en-GB-SoniaNeural", "label": "Sonia (UK, female)"},
    {"voice_id": "en-GB-RyanNeural", "label": "Ryan (UK, male)"},
    {"voice_id": "en-AU-NatashaNeural", "label": "Natasha (Australian, female)"},
    {"voice_id": "en-IN-NeerjaNeural", "label": "Neerja (Indian, female)"},
]

_AUTH_CACHE: dict[str, str] = {}


def _auth_header(settings: Settings) -> dict:
    # D-ID's key is already shaped "user:secret" -- HTTP Basic auth is base64(that string
    # as-is), not base64 of anything we construct ourselves.
    key = settings.D_ID_API_KEY
    token = _AUTH_CACHE.get(key)
    if token is None:
        token = base64.b64encode(key.encode()).decode()
        _AUTH_CACHE[key] = token
    return {"Authorization": f"Basic {token}"}


async def get_credits(settings: Settings) -> Optional[dict]:
    """Best-effort credit balance check -- returns None rather than raising if it fails,
    since this is only used for an informational UI badge, never to gate generation."""
    if not settings.d_id_configured:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{D_ID_BASE}/credits", headers=_auth_header(settings))
            resp.raise_for_status()
            return resp.json()
    except Exception:  # noqa: BLE001
        logger.info("D-ID credit check failed", exc_info=True)
        return None


# D-ID needs a clear, front-facing, well-lit single face to lip-sync convincingly -- generic
# "portrait" searches return plenty of moody/artsy crops (half-face, looking away, heavy
# shadow) that don't work well as a talking-head source. These specific query phrasings were
# checked by hand and reliably return clean, camera-facing headshots on a neutral background.
_PRESET_QUERIES = [
    "corporate headshot white background", "confident businessperson face camera",
    "professional headshot studio smiling", "business portrait plain background",
]


async def fetch_avatar_presets(settings: Settings, count: int = 8) -> list[dict]:
    """Stock presenter-style photos for users with no photo of their own handy -- sourced
    live from Pexels (already a public https URL D-ID can fetch directly, so there's no
    need to host anything ourselves). Returns [] (not an error) if Pexels isn't configured
    or the search fails -- the UI falls back to "paste a URL yourself" in that case."""
    if not settings.pexels_configured:
        return []
    import random
    query = random.choice(_PRESET_QUERIES)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": settings.PEXELS_API_KEY},
                params={"query": query, "orientation": "portrait", "per_page": count},
            )
            resp.raise_for_status()
            photos = resp.json().get("photos", [])
    except Exception:  # noqa: BLE001
        logger.info("Avatar preset fetch failed", exc_info=True)
        return []

    return [
        {"id": str(p["id"]), "image_url": p["src"]["large"], "thumb_url": p["src"]["medium"]}
        for p in photos
    ]


class AvatarGenerationError(RuntimeError):
    pass


async def generate_avatar_video(
    settings: Settings, script: str, source_image_url: str, voice_id: str, out_dir: Path,
) -> Path:
    """Creates a D-ID talk, polls until it's done, downloads the result. Raises
    AvatarGenerationError with D-ID's own error detail on failure (a bad/unreachable
    source_image_url is the most likely real-world failure -- surfaced verbatim rather than
    a generic message, since the fix is almost always "use a different photo URL")."""
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = {**_auth_header(settings), "Content-Type": "application/json"}
    payload = {
        "source_url": source_image_url,
        "script": {
            "type": "text",
            "input": script,
            "provider": {"type": "microsoft", "voice_id": voice_id},
        },
        "config": {"fluent": True},
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{D_ID_BASE}/talks", headers=headers, json=payload)
        if resp.status_code >= 400:
            detail = _extract_error_detail(resp)
            raise AvatarGenerationError(f"Avatar request rejected: {detail}")
        talk_id = resp.json()["id"]

        # Poll for completion -- D-ID talks typically take 10-40s depending on script
        # length and queue load. 3 minutes is a generous ceiling before giving up.
        for _ in range(60):
            await asyncio.sleep(3)
            status_resp = await client.get(f"{D_ID_BASE}/talks/{talk_id}", headers=headers)
            status_resp.raise_for_status()
            data = status_resp.json()
            status = data.get("status")
            if status == "done":
                result_url = data["result_url"]
                out_path = out_dir / "output.mp4"
                await _download(client, result_url, out_path)
                return out_path
            if status == "error" or status == "rejected":
                detail = data.get("error", {}).get("description") or data.get("status") or "unknown error"
                raise AvatarGenerationError(f"Avatar generation failed: {detail}")
            # "created" / "started" -- keep polling

    raise AvatarGenerationError("Timed out waiting for the avatar video to finish generating (3 min).")


def _extract_error_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        return body.get("description") or body.get("message") or str(body)
    except Exception:  # noqa: BLE001
        return resp.text[:300] or f"HTTP {resp.status_code}"


async def _download(client: httpx.AsyncClient, url: str, dest: Path) -> None:
    async with client.stream("GET", url) as resp:
        resp.raise_for_status()
        with dest.open("wb") as f:
            async for chunk in resp.aiter_bytes(1 << 16):
                f.write(chunk)
