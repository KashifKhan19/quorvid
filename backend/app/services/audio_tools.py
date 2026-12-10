"""
ElevenLabs audio utility tools: sound-effect generation, background-noise
removal (audio isolation), and voice conversion (speech-to-speech --
re-voice an existing recording into a different voice while keeping the
original timing/delivery, unlike cloning/TTS which needs a written
script). All three confirmed against the real API before building on top
of them (see TODO.md for exact request shapes verified).

Same story as voice cloning: requires ELEVENLABS_API_KEY, no free fallback
-- none of these are things any free tier/local tool does well.
"""

from __future__ import annotations

import httpx

from ..config import Settings

_BASE = "https://api.elevenlabs.io/v1"


class AudioToolError(RuntimeError):
    pass


def _error_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        return body.get("detail", {}).get("message") or str(body.get("detail") or body)
    except Exception:  # noqa: BLE001
        return resp.text[:300] or f"HTTP {resp.status_code}"


async def generate_sound_effect(settings: Settings, text: str, duration_seconds: float | None = None) -> bytes:
    """Text -> a short sound effect clip (NOT speech) -- e.g. "glass shattering",
    "footsteps on gravel". duration_seconds is optional (0.5-22s); omitted lets the
    provider pick a length that fits the description."""
    payload = {"text": text}
    if duration_seconds:
        payload["duration_seconds"] = max(0.5, min(22.0, duration_seconds))
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{_BASE}/sound-generation",
            headers={"xi-api-key": settings.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
            json=payload,
        )
        if resp.status_code >= 400:
            raise AudioToolError(_error_detail(resp))
        return resp.content


async def isolate_audio(settings: Settings, filename: str, content: bytes, content_type: str) -> bytes:
    """Strips background noise and isolates the primary voice from an uploaded
    recording -- useful for cleaning up a noisy phone recording or room echo
    before using it as a voice-clone sample or narration source."""
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(
            f"{_BASE}/audio-isolation",
            headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
            files={"audio": (filename, content, content_type)},
        )
        if resp.status_code >= 400:
            raise AudioToolError(_error_detail(resp))
        return resp.content


async def convert_speech(
    settings: Settings, voice_id: str, filename: str, content: bytes, content_type: str,
) -> bytes:
    """Re-voices an existing recording into a different voice, preserving the
    original delivery/timing/emotion -- distinct from cloning + TTS, which needs
    a written script and doesn't preserve the original performance."""
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(
            f"{_BASE}/speech-to-speech/{voice_id}",
            headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
            data={"model_id": "eleven_multilingual_sts_v2"},
            files={"audio": (filename, content, content_type)},
        )
        if resp.status_code >= 400:
            raise AudioToolError(_error_detail(resp))
        return resp.content
