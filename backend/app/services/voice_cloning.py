"""
ElevenLabs voices: Instant Voice Cloning (upload a few audio samples of a
real voice, get back a voice_id) and the studio voice library (their large
catalog of ready-made premade/professional voices, browsable without
cloning anything). Both are used for narration afterward via TTSEngine
(see tts.py) using the "elevenlabs:<voice_id>" voice string -- kept as an
internal routing detail, not surfaced to end users (the frontend never
shows this literal string; it only appears as a hidden <option> value).

Requires ELEVENLABS_API_KEY. Cloning specifically also needs an ElevenLabs
plan that includes Instant Voice Cloning (their Free tier explicitly does
not -- confirmed via the account's own /v1/user response,
`can_use_instant_voice_cloning`). The studio voice library is listable on
any plan, but actually USING a library voice for synthesis via the API
also requires a paid plan -- confirmed directly: a Free-tier key got a 402
"Free users cannot use library voices via the API" on a plain
text-to-speech call. There is no free fallback for either, unlike
everything else in this app -- neither is something any free tier offers.
"""

from __future__ import annotations

import logging

import httpx

from ..config import Settings

logger = logging.getLogger("app.voice_cloning")

_BASE = "https://api.elevenlabs.io/v1"


class VoiceCloningError(RuntimeError):
    pass


def _error_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        return body.get("detail", {}).get("message") or str(body.get("detail") or body)
    except Exception:  # noqa: BLE001
        return resp.text[:300] or f"HTTP {resp.status_code}"


async def clone_voice(
    settings: Settings, name: str, samples: list[tuple[str, bytes, str]],
) -> str:
    """samples: list of (filename, content_bytes, content_type) audio files. Returns the
    new voice_id. Raises VoiceCloningError with ElevenLabs' own message on failure -- most
    commonly a plan-tier gate (`can_use_instant_voice_cloning: false`) or a voice-slot
    limit, both of which are worth surfacing verbatim rather than a generic failure."""
    async with httpx.AsyncClient(timeout=120) as client:
        files = [("files", (fn, content, ctype)) for fn, content, ctype in samples]
        resp = await client.post(
            f"{_BASE}/voices/add",
            headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
            data={"name": name},
            files=files,
        )
        if resp.status_code >= 400:
            raise VoiceCloningError(_error_detail(resp))
        return resp.json()["voice_id"]


async def _list_voices(settings: Settings) -> list[dict]:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(f"{_BASE}/voices", headers={"xi-api-key": settings.ELEVENLABS_API_KEY})
        if resp.status_code >= 400:
            raise VoiceCloningError(_error_detail(resp))
        return resp.json().get("voices", [])


async def list_cloned_voices(settings: Settings) -> list[dict]:
    """Only the user's OWN cloned voices (category == "cloned") -- the full voice list also
    includes the large premade library (see list_library_voices), which would make this
    picker unusably long if not filtered out."""
    voices = await _list_voices(settings)
    return [
        {"voice_id": v["voice_id"], "name": v["name"], "preview_url": v.get("preview_url")}
        for v in voices if v.get("category") == "cloned"
    ]


async def list_library_voices(settings: Settings) -> list[dict]:
    """The studio voice library (premade + professionally generated voices) -- lets users
    pick a ready-made high-quality voice without cloning anything themselves. Includes
    ElevenLabs' own descriptive labels (gender/age/accent/use-case) when present, useful
    for a filterable picker."""
    voices = await _list_voices(settings)
    return [
        {
            "voice_id": v["voice_id"],
            "name": v["name"],
            "preview_url": v.get("preview_url"),
            "labels": v.get("labels") or {},
        }
        for v in voices if v.get("category") in ("premade", "generated", "professional")
    ]


async def delete_cloned_voice(settings: Settings, voice_id: str) -> None:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.delete(f"{_BASE}/voices/{voice_id}", headers={"xi-api-key": settings.ELEVENLABS_API_KEY})
        if resp.status_code >= 400:
            raise VoiceCloningError(_error_detail(resp))


async def get_cloning_eligibility(settings: Settings) -> dict:
    """Best-effort account-tier check so the UI can explain clearly WHY cloning (or using a
    studio library voice) is unavailable -- free plan vs. simply not configured -- instead
    of just a generic error once someone actually tries it. Returns a dict with
    configured/can_clone/can_use_library/tier/voice_slots_used/voice_limit, or
    configured=False if no key at all."""
    if not settings.elevenlabs_configured:
        return {"configured": False}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{_BASE}/user", headers={"xi-api-key": settings.ELEVENLABS_API_KEY})
            resp.raise_for_status()
            sub = resp.json().get("subscription", {})
        return {
            "configured": True,
            "can_clone": bool(sub.get("can_use_instant_voice_cloning")),
            # Library-voice synthesis via the API is a paid-plan-only feature too, confirmed
            # directly (see module docstring) -- there's no dedicated flag for it in /v1/user
            # the way cloning has one, so tier != "free" is the best available signal.
            "can_use_library": sub.get("tier") not in (None, "free"),
            "tier": sub.get("tier"),
            "voice_slots_used": sub.get("voice_slots_used"),
            "voice_limit": sub.get("voice_limit"),
            "character_count": sub.get("character_count"),
            "character_limit": sub.get("character_limit"),
        }
    except Exception:  # noqa: BLE001
        logger.info("ElevenLabs eligibility check failed", exc_info=True)
        return {"configured": True, "can_clone": None, "can_use_library": None}
