"""
Text-to-speech. Default engine is `edge-tts` (Microsoft neural voices --
free, no API key, genuinely close to ElevenLabs quality for narration).
If ELEVENLABS_API_KEY is configured, ElevenLabs is used instead for
higher-end/expressive voices and cloning.

Every synthesis call returns word-level timings (seconds) so captions can
be burned in perfectly synced to speech -- the karaoke-style effect used
by most high-performing short-form video.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import edge_tts
import httpx

from ..config import Settings

logger = logging.getLogger("app.tts")


@dataclass
class WordTiming:
    word: str
    start: float  # seconds
    end: float    # seconds


@dataclass
class TTSResult:
    audio_path: Path
    duration: float
    words: list[WordTiming]
    provider: str = "edge-tts"


# A curated subset of edge-tts's 300+ voices -- natural, high-quality, and
# tagged so "auto" mode can pick something that fits the video type.
CURATED_VOICES = [
    {"short_name": "en-US-AndrewNeural", "display_name": "Andrew (US, warm male)", "gender": "male", "locale": "en-US", "style_tags": ["explainer", "story", "news"]},
    {"short_name": "en-US-AvaNeural", "display_name": "Ava (US, friendly female)", "gender": "female", "locale": "en-US", "style_tags": ["explainer", "listicle", "cartoon"]},
    {"short_name": "en-US-GuyNeural", "display_name": "Guy (US, confident male)", "gender": "male", "locale": "en-US", "style_tags": ["motivational", "news"]},
    {"short_name": "en-US-EmmaNeural", "display_name": "Emma (US, clear female)", "gender": "female", "locale": "en-US", "style_tags": ["explainer", "news"]},
    {"short_name": "en-US-BrianNeural", "display_name": "Brian (US, deep male)", "gender": "male", "locale": "en-US", "style_tags": ["history", "story", "movie_explainer"]},
    {"short_name": "en-GB-RyanNeural", "display_name": "Ryan (UK, male)", "gender": "male", "locale": "en-GB", "style_tags": ["history", "explainer", "game_lore"]},
    {"short_name": "en-GB-SoniaNeural", "display_name": "Sonia (UK, female)", "gender": "female", "locale": "en-GB", "style_tags": ["story", "listicle"]},
    {"short_name": "en-AU-NatashaNeural", "display_name": "Natasha (AU, female)", "gender": "female", "locale": "en-AU", "style_tags": ["motivational", "listicle"]},
    {"short_name": "en-US-AnaNeural", "display_name": "Ana (US, child-like female)", "gender": "female", "locale": "en-US", "style_tags": ["cartoon"]},
]

_DEFAULT_BY_TYPE = {
    "history": "en-US-BrianNeural",
    "story": "en-US-AndrewNeural",
    "explainer": "en-US-AvaNeural",
    "motivational": "en-US-GuyNeural",
    "listicle": "en-GB-SoniaNeural",
    "news": "en-US-EmmaNeural",
    "cartoon": "en-US-AnaNeural",
    "movie_explainer": "en-US-BrianNeural",
    "game_lore": "en-GB-RyanNeural",
    "custom": "en-US-AndrewNeural",
}


_ARABIC_SCRIPT = re.compile("[؀-ۿݐ-ݿࢠ-ࣿ]")
# Letters Urdu adds to the Arabic script (ٹ ڈ ڑ ں ھ ہ ے ۓ گ ک پ چ ژ) -- their presence
# tells Urdu apart from Arabic proper.
_URDU_ONLY = re.compile("[ٹڈڑںھہےۓگکپچژ]")
_DEVANAGARI = re.compile("[ऀ-ॿ]")


def _voice_for_text_language(text: str) -> str | None:
    """A free edge-tts voice matching a non-Latin script's language, or None for
    Latin-script/unknown text (callers keep their own voice then)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    arabic = sum(1 for c in letters if _ARABIC_SCRIPT.match(c))
    if arabic / len(letters) > 0.4:
        return "ur-PK-AsadNeural" if _URDU_ONLY.search(text) else "ar-SA-HamedNeural"
    if sum(1 for c in letters if _DEVANAGARI.match(c)) / len(letters) > 0.4:
        return "hi-IN-MadhurNeural"
    return None


# "standard" = the free voices: auto-picked like "auto" (by video type / script language) but never
# the paid ElevenLabs voice. The pricing page's free Basic videos use this.
STANDARD_VOICE = "standard"


def resolve_voice(requested: str, video_type: str) -> str:
    if requested and requested not in ("auto", STANDARD_VOICE):
        return requested
    return _DEFAULT_BY_TYPE.get(video_type, "en-US-AndrewNeural")


# ElevenLabs voice_settings presets (the "Narration style" picker). `stability` is the main
# dial: lower = more expressive/varied delivery, higher = steadier and more uniform.
NARRATION_STYLES = {
    "balanced": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "speed": 1.0, "use_speaker_boost": True},
    # Storytelling / viral-short delivery: livelier, a touch faster.
    "expressive": {"stability": 0.32, "similarity_boost": 0.75, "style": 0.35, "speed": 1.05, "use_speaker_boost": True},
    # Documentary / explainer delivery: even and calm.
    "steady": {"stability": 0.75, "similarity_boost": 0.8, "style": 0.0, "speed": 0.97, "use_speaker_boost": True},
}

# "best" = the highest-quality model (1 credit per character on ElevenLabs); "fast" = Flash v2.5,
# roughly half the characters billed and near-real-time, a little less expressive.
NARRATION_MODELS = {"best": "eleven_multilingual_v2", "fast": "eleven_flash_v2_5"}

# Context sent with each scene so ElevenLabs keeps intonation continuous across scene
# boundaries instead of treating every scene as an isolated utterance. Not billed.
_CONTEXT_CHARS = 400


class TTSEngine:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def synthesize(
        self, text: str, voice: str, out_path: Path, explicit_voice: bool = False,
        narration_style: str = "balanced", narration_quality: str = "best",
        previous_text: str | None = None, next_text: str | None = None, force_free: bool = False,
    ) -> TTSResult:
        """`explicit_voice` = the user picked this exact edge-tts voice (not "auto"). It is
        then honored even when ElevenLabs is configured -- previously any configured
        ElevenLabs key silently overrode it with the fixed English "Rachel" voice, which
        made it impossible to choose e.g. a free Urdu voice."""
        # An explicit "elevenlabs:<voice_id>" selection (a cloned voice, or any other
        # specific ElevenLabs voice) always wins -- this is the only way a cloned voice
        # actually gets used, since the plain elevenlabs_configured branch below has
        # always defaulted to a single fixed voice ("Rachel") regardless of the `voice`
        # the user picked.
        if voice.startswith("elevenlabs:"):
            voice_id = voice.split(":", 1)[1]
            try:
                return await self._synthesize_elevenlabs(
                    text, out_path, voice_id, narration_style=narration_style,
                    narration_quality=narration_quality, previous_text=previous_text, next_text=next_text,
                )
            except Exception:
                fallback = _voice_for_text_language(text) or "en-US-AndrewNeural"
                logger.exception("ElevenLabs synthesis (voice_id=%s) failed, falling back to edge-tts %s", voice_id, fallback)
                return await self._synthesize_edge(text, fallback, out_path)
        if explicit_voice:
            return await self._synthesize_edge(text, voice, out_path)
        if force_free:
            return await self._synthesize_edge(text, _voice_for_text_language(text) or voice, out_path)
        if self.settings.elevenlabs_configured:
            try:
                return await self._synthesize_elevenlabs(
                    text, out_path, narration_style=narration_style, narration_quality=narration_quality,
                    previous_text=previous_text, next_text=next_text,
                )
            except Exception:
                logger.exception("ElevenLabs synthesis failed, falling back to edge-tts")
        # "auto" resolves to an English voice by video type; for a non-English script that
        # would read e.g. Urdu in an American accent, so match the script's language instead.
        return await self._synthesize_edge(text, _voice_for_text_language(text) or voice, out_path)

    async def _synthesize_edge(self, text: str, voice: str, out_path: Path) -> TTSResult:
        communicate = edge_tts.Communicate(text, voice, boundary="WordBoundary")
        words: list[WordTiming] = []
        audio_chunks: list[bytes] = []

        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000  # 100ns ticks -> seconds
                dur = chunk["duration"] / 10_000_000
                words.append(WordTiming(word=chunk["text"], start=start, end=start + dur))

        out_path.write_bytes(b"".join(audio_chunks))
        duration = words[-1].end if words else _estimate_duration(text)
        return TTSResult(audio_path=out_path, duration=duration, words=words)

    async def _synthesize_elevenlabs(
        self, text: str, out_path: Path, voice_id: str = "21m00Tcm4TlvDq8ikWAM",
        narration_style: str = "balanced", narration_quality: str = "best",
        previous_text: str | None = None, next_text: str | None = None,
    ) -> TTSResult:
        # Uses ElevenLabs' "with timestamps" endpoint for word-level sync data.
        # Default voice_id is "Rachel" (used when ElevenLabs is configured but no specific
        # voice was requested); a cloned or otherwise explicit voice overrides this.
        text = _apply_pronunciations(text)
        previous_text = _apply_pronunciations(previous_text) if previous_text else previous_text
        next_text = _apply_pronunciations(next_text) if next_text else next_text
        body: dict = {
            "text": text,
            "model_id": NARRATION_MODELS.get(narration_quality, NARRATION_MODELS["best"]),
            "voice_settings": NARRATION_STYLES.get(narration_style, NARRATION_STYLES["balanced"]),
        }
        if previous_text:
            body["previous_text"] = previous_text[-_CONTEXT_CHARS:]
        if next_text:
            body["next_text"] = next_text[:_CONTEXT_CHARS]
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
                headers={"xi-api-key": self.settings.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        import base64
        audio_bytes = base64.b64decode(data["audio_base64"])
        out_path.write_bytes(audio_bytes)

        chars = data["alignment"]["characters"]
        starts = data["alignment"]["character_start_times_seconds"]
        ends = data["alignment"]["character_end_times_seconds"]
        words = _restore_caption_words(_chars_to_words(chars, starts, ends))
        duration = ends[-1] if ends else _estimate_duration(text)
        return TTSResult(audio_path=out_path, duration=duration, words=words, provider="elevenlabs")


# Phrases ElevenLabs mispronounces in Arabic/Urdu script but says correctly when given a
# romanized spelling -- confirmed by ear for the Urdu "Zafar" voice: صلی اللہ علیہ وسلم in
# Urdu, Arabic or harakat spellings all came out wrong, "sallallahu alaihi wasallam" right.
# Each entry: (written forms in the script, what ElevenLabs is sent, what captions show).
# Only applied on the ElevenLabs path; edge-tts voices keep the original text.
_HARAKAT = "[ً-ْٰٕٔ]*"


def _loose(phrase: str) -> str:
    """Regex for a phrase that tolerates harakat after any letter, flexible spacing, and
    the Urdu/Arabic variants of he/ye (ہ/ه, ی/ى)."""
    variants = {"ہ": "[ہهۃ]", "ه": "[ہهۃ]", "ی": "[یىي]", "ى": "[یىي]", "ي": "[یىي]"}
    parts = []
    for c in phrase:
        if c.isspace():
            parts.append(r"\s*")
        else:
            parts.append(variants.get(c, re.escape(c)) + _HARAKAT)
    return "".join(parts)


_PRONUNCIATIONS = [
    (
        re.compile(rf"{_loose('صلی اللہ علیہ وسلم')}|ﷺ"),
        "sallallahu alaihi wasallam",
        "صلی اللہ علیہ وسلم",
    ),
]


def _apply_pronunciations(text: str) -> str:
    for pattern, spoken, _caption in _PRONUNCIATIONS:
        text = pattern.sub(spoken, text)
    return text


def _restore_caption_words(words: list[WordTiming]) -> list[WordTiming]:
    """Swaps each romanized pronunciation back to its proper script in the timed word list
    (which is what captions/subtitles are built from), spreading the spoken span's timing
    evenly over the caption words and keeping any trailing punctuation."""
    for _pattern, spoken, caption in _PRONUNCIATIONS:
        spoken_tokens = spoken.split()
        caption_tokens = caption.split()
        n = len(spoken_tokens)
        out: list[WordTiming] = []
        i = 0
        while i < len(words):
            window = words[i:i + n]
            if len(window) == n and all(
                re.sub(r"[^a-z]", "", w.word.lower()) == t for w, t in zip(window, spoken_tokens)
            ):
                start, end = window[0].start, window[-1].end
                trailing = re.sub(r"[A-Za-z]", "", window[-1].word)
                step = (end - start) / len(caption_tokens)
                for k, tok in enumerate(caption_tokens):
                    word = tok + trailing if k == len(caption_tokens) - 1 else tok
                    out.append(WordTiming(word=word, start=start + k * step, end=start + (k + 1) * step))
                i += n
            else:
                out.append(words[i])
                i += 1
        words = out
    return words


def align_caption_words(spoken: list[WordTiming], caption_text: str) -> list[WordTiming]:
    """Re-labels word timings from the text the voice actually spoke (e.g. Urdu written in
    Devanagari) with the words of the caption text (the Urdu original). Equal word counts map
    one-to-one; otherwise each caption word is placed proportionally along the spoken timeline
    by character length, so captions stay in sync even when a phrase splits differently
    (e.g. two-word "رسول اللہ" vs one-word "रसूलुल्लाह")."""
    caption = caption_text.split()
    if not spoken or not caption:
        return spoken
    if len(spoken) == len(caption):
        return [WordTiming(word=c, start=w.start, end=w.end) for w, c in zip(spoken, caption)]

    # Piecewise-linear map from "fraction of spoken characters" to time.
    s_lens = [max(1, len(w.word)) for w in spoken]
    s_total = float(sum(s_lens))
    points = [(0.0, spoken[0].start)]
    acc = 0
    for w, n in zip(spoken, s_lens):
        points.append(((acc + n * 0.001) / s_total, w.start))
        acc += n
        points.append((acc / s_total, w.end))

    def time_at(frac: float) -> float:
        for (f0, t0), (f1, t1) in zip(points, points[1:]):
            if f0 <= frac <= f1:
                return t0 if f1 == f0 else t0 + (t1 - t0) * (frac - f0) / (f1 - f0)
        return points[-1][1]

    c_lens = [max(1, len(c)) for c in caption]
    c_total = float(sum(c_lens))
    out, acc = [], 0
    for c, n in zip(caption, c_lens):
        start = time_at(acc / c_total)
        acc += n
        out.append(WordTiming(word=c, start=start, end=max(start + 0.05, time_at(acc / c_total))))
    return out


def _chars_to_words(chars: list[str], starts: list[float], ends: list[float]) -> list[WordTiming]:
    words: list[WordTiming] = []
    buf, buf_start = "", None
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if buf:
                words.append(WordTiming(word=buf, start=buf_start, end=prev_end))
                buf, buf_start = "", None
            continue
        if buf_start is None:
            buf_start = s
        buf += ch
        prev_end = e
    if buf:
        words.append(WordTiming(word=buf, start=buf_start, end=prev_end))
    return words


def _estimate_duration(text: str) -> float:
    word_count = max(1, len(text.split()))
    return word_count / 2.3  # ~2.3 words/sec average narration pace
