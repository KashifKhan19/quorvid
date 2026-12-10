"""
Script translation for the video-dubbing feature: translates a list of
scene narration strings into a target language in one LLM call (keeps
tone/meaning natural for spoken dubbing, not a literal word-for-word
translation), and picks an appropriate edge-tts voice for that language.
"""

from __future__ import annotations

import json
import logging

import edge_tts
import httpx

from ..config import Settings

logger = logging.getLogger("app.translation")

SYSTEM_PROMPT = """You are a professional dubbing translator. Translate each given line of video \
narration into the requested target language. Keep the tone, meaning, and register natural for \
SPOKEN dubbing (not a stiff literal translation) -- imagine a professional dub actor reading it \
aloud. Preserve names, numbers, and any proper nouns as-is unless they have a standard localized \
form. Respond with ONLY valid JSON, no commentary, in this exact shape:
{"translations": ["translated line 1", "translated line 2", ...]}
The output list MUST have exactly the same number of items, in the same order, as the input list."""


class TranslationError(RuntimeError):
    pass


async def translate_lines(lines: list[str], target_language_name: str, settings: Settings) -> list[str]:
    if not settings.llm_configured:
        raise TranslationError(
            "Translation requires an LLM key (LLM_API_KEY) -- there's no free/local translation "
            "path in this app yet, unlike scripts (which have a template fallback)."
        )

    user_prompt = (
        f"Target language: {target_language_name}\n"
        f"Lines to translate (as a JSON array), in order:\n{json.dumps(lines, ensure_ascii=False)}"
    )
    payload = {
        "model": settings.LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
        "max_tokens": 6000,
    }

    from .script_writer import _parse_retry_after  # shared helper, see its own module

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json=payload,
        )
        if resp.status_code == 429:
            import asyncio
            wait_s = _parse_retry_after(resp) or 5.0
            logger.info("Translation rate-limited, retrying once after %.1fs", wait_s)
            await asyncio.sleep(wait_s)
            resp = await client.post(
                f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                json=payload,
            )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

    data = json.loads(content)
    translations = data.get("translations", [])
    if len(translations) != len(lines):
        raise TranslationError(
            f"Translation returned {len(translations)} lines for {len(lines)} input lines -- "
            f"refusing to guess which maps to which."
        )
    return [t.strip() for t in translations]


# Curated defaults for common dubbing targets -- covers the common case with a known-good voice
# without a network call; anything else falls back to a live lookup against edge-tts's full list.
_CURATED_VOICE_BY_LANGUAGE = {
    "es": "es-ES-AlvaroNeural", "fr": "fr-FR-HenriNeural", "de": "de-DE-ConradNeural",
    "it": "it-IT-DiegoNeural", "pt": "pt-BR-AntonioNeural", "hi": "hi-IN-MadhurNeural",
    "ur": "ur-PK-AsadNeural", "ar": "ar-SA-HamedNeural", "ja": "ja-JP-KeitaNeural",
    "ko": "ko-KR-InJoonNeural", "zh": "zh-CN-YunxiNeural", "ru": "ru-RU-DmitryNeural",
    "tr": "tr-TR-AhmetNeural", "nl": "nl-NL-MaartenNeural", "pl": "pl-PL-MarekNeural",
    "id": "id-ID-ArdiNeural", "vi": "vi-VN-NamMinhNeural", "th": "th-TH-NiwatNeural",
    "bn": "bn-IN-BashkarNeural", "fa": "fa-IR-FaridNeural",
}


async def pick_voice_for_language(language_code: str, requested_voice: str = "auto") -> str:
    if requested_voice and requested_voice not in ("auto", "standard"):
        return requested_voice

    code = language_code.strip().lower()
    if code in _CURATED_VOICE_BY_LANGUAGE:
        return _CURATED_VOICE_BY_LANGUAGE[code]

    # Fall back to a live lookup for anything not curated above -- keeps this from being a
    # hard blocker for less common languages, at the cost of one extra network call.
    try:
        voices = await edge_tts.list_voices()
        match = next((v for v in voices if v["Locale"].lower().startswith(code)), None)
        if match:
            return match["ShortName"]
    except Exception:
        logger.warning("Live voice lookup failed for language %s", code, exc_info=True)

    raise TranslationError(
        f"No edge-tts voice found for language code '{language_code}'. Pass an exact voice "
        f"short-name (e.g. 'es-ES-ElviraNeural') instead of 'auto'."
    )
