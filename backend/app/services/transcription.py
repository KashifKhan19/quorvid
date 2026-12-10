"""
Speech-to-text for the shorts-repurposing feature: transcribes an uploaded
long-form video with word-level timestamps using faster-whisper (CPU,
int8-quantized `small.en` -- no GPU or torch required, runs locally, no
API key/cost). The model is loaded once and cached for the process
lifetime (loading takes a while; transcribing is fast once loaded).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

logger = logging.getLogger("app.transcription")

_model = None
_model_lock = Lock()

# "small.en" is the sweet spot for CPU: meaningfully more accurate than
# tiny/base for real spoken content, still transcribes faster than realtime
# on a normal CPU with int8 quantization.
MODEL_SIZE = "small.en"


@dataclass
class TWord:
    word: str
    start: float
    end: float


@dataclass
class TSegment:
    """A Whisper segment is roughly one spoken sentence/clause -- used as the
    natural "sentence boundary" unit for both caption line-breaking and
    engaging-moment candidate windows."""
    start: float
    end: float
    text: str
    words: list[TWord]


@dataclass
class Transcript:
    duration: float
    language: str
    segments: list[TSegment]

    @property
    def full_text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments)


def _get_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel
                logger.info("Loading faster-whisper model '%s' (first use only)...", MODEL_SIZE)
                _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model


GROQ_STT_MODEL = "whisper-large-v3-turbo"
_GROQ_MAX_BYTES = 24 * 1024 * 1024  # Groq's free tier rejects uploads over 25 MB


def _groq_transcription_url() -> str | None:
    """The Groq transcription endpoint when the configured LLM provider is Groq (same key),
    else None. Honors TRANSCRIPTION_PROVIDER=local to force the on-CPU engine."""
    from ..config import get_settings

    settings = get_settings()
    if settings.TRANSCRIPTION_PROVIDER == "local" or not settings.LLM_API_KEY:
        return None
    if "groq.com" not in settings.LLM_BASE_URL:
        return None
    return f"{settings.LLM_BASE_URL.rstrip('/')}/audio/transcriptions"


def _transcribe_groq(path: Path, url: str) -> Transcript:
    """Hosted Whisper large-v3-turbo: far faster than local CPU `small.en` and multilingual
    (the local model is English-only). Audio is extracted to a small mono 16 kHz MP3 first so
    even long videos fit the upload limit. Raises on any problem -- the caller falls back."""
    import subprocess
    import tempfile

    import httpx

    from ..config import get_settings

    settings = get_settings()
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp) / "speech.mp3"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(audio)],
            check=True,
        )
        if audio.stat().st_size > _GROQ_MAX_BYTES:
            raise ValueError("audio too large for hosted transcription")
        with audio.open("rb") as fh:
            resp = httpx.post(
                url,
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                files={"file": ("speech.mp3", fh, "audio/mpeg")},
                data={
                    "model": GROQ_STT_MODEL, "response_format": "verbose_json",
                    "timestamp_granularities[]": ["word", "segment"],
                },
                timeout=300,
            )
    resp.raise_for_status()
    data = resp.json()

    all_words = [TWord(word=w["word"].strip(), start=float(w["start"]), end=float(w["end"]))
                 for w in data.get("words", []) if w.get("word", "").strip()]
    segments: list[TSegment] = []
    for seg in data.get("segments", []):
        start, end = float(seg["start"]), float(seg["end"])
        words = [w for w in all_words if w.start >= start - 0.05 and w.start < end + 0.05]
        if words:
            segments.append(TSegment(start=start, end=end, text=seg["text"].strip(), words=words))
    if not segments:
        raise ValueError("hosted transcription returned no speech")
    return Transcript(duration=float(data.get("duration", segments[-1].end)), language=str(data.get("language", "en")), segments=segments)


def transcribe(audio_or_video_path: Path) -> Transcript:
    url = _groq_transcription_url()
    if url:
        try:
            return _transcribe_groq(Path(audio_or_video_path), url)
        except Exception:
            logger.exception("Hosted transcription failed, falling back to local faster-whisper")
    return _transcribe_local(audio_or_video_path)


def _transcribe_local(audio_or_video_path: Path) -> Transcript:
    model = _get_model()
    segments_iter, info = model.transcribe(
        str(audio_or_video_path),
        word_timestamps=True,
        vad_filter=True,  # skips silence, keeps segments tightly around actual speech
    )

    segments: list[TSegment] = []
    for seg in segments_iter:
        words = [TWord(word=w.word.strip(), start=w.start, end=w.end) for w in (seg.words or []) if w.word.strip()]
        if not words:
            continue
        segments.append(TSegment(start=seg.start, end=seg.end, text=seg.text.strip(), words=words))

    return Transcript(duration=info.duration, language=info.language, segments=segments)
