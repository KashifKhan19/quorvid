"""
Finds "engaging moment" candidate clips within a transcribed long video and
picks the best N non-overlapping ones to turn into shorts.

Two modes, same graceful-degradation pattern as the rest of the app:
  - LLM mode (LLM_API_KEY configured): the full transcript with sentence
    timestamps is handed to the LLM, which picks the N most engaging,
    self-contained, hook-worthy segments. Much smarter -- it actually
    understands the content.
  - Heuristic mode (no key): candidate windows are built from Whisper's
    sentence-level segments and scored on text signals (hooks, numbers,
    questions, contrast words) blended with audio energy (louder/more
    animated delivery), then greedily selected to also spread picks across
    the source video rather than clustering them all in one place.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
from dataclasses import dataclass

import httpx

from ..config import Settings
from .transcription import Transcript, TSegment

logger = logging.getLogger("app.engagement_scoring")

HOOK_PATTERNS = [
    r"\bnever\b", r"\balways\b", r"\bsecret\b", r"\bsurprising\b", r"\bshocking\b",
    r"\bbest\b", r"\bworst\b", r"\bmistake\b", r"\btruth\b", r"\bactually\b",
    r"\bbecause\b", r"\bhere'?s why\b", r"\byou won'?t believe\b", r"\bturns out\b",
    r"\bthe reason\b", r"\bwhat if\b", r"\bimagine\b", r"\bno one\b", r"\beveryone\b",
    r"\d+", r"\?", r"!",
]
_HOOK_RE = re.compile("|".join(HOOK_PATTERNS), re.IGNORECASE)


@dataclass
class ShortCandidate:
    start: float
    end: float
    text: str
    score: float
    reason: str = ""

    @property
    def duration(self) -> float:
        return self.end - self.start


async def select_shorts(
    transcript: Transcript,
    source_path,
    num_shorts: int,
    min_duration: float,
    max_duration: float,
    settings: Settings,
) -> list[ShortCandidate]:
    if settings.llm_configured:
        try:
            picks = await _select_with_llm(transcript, num_shorts, min_duration, max_duration, settings)
            if picks:
                return picks
        except Exception:
            logger.exception("LLM-based short selection failed, falling back to heuristic scoring")

    return await asyncio.to_thread(_select_with_heuristics, transcript, source_path, num_shorts, min_duration, max_duration)


# ---- LLM mode ---------------------------------------------------------------------

async def _select_with_llm(
    transcript: Transcript, num_shorts: int, min_duration: float, max_duration: float, settings: Settings,
) -> list[ShortCandidate]:
    lines = [f"[{s.start:.1f}-{s.end:.1f}] {s.text}" for s in transcript.segments]
    transcript_block = "\n".join(lines)

    system = (
        "You select the most engaging, self-contained short-form clips from a video transcript "
        "(for YouTube Shorts/TikTok). Each pick must make sense on its own without earlier context, "
        "have a hook or payoff, and fall within the requested duration range. Respond with ONLY JSON."
    )
    user = (
        f"Pick the {num_shorts} best non-overlapping clips, each between {min_duration:.0f} and "
        f"{max_duration:.0f} seconds long, snapped to the sentence timestamps below. "
        f"Respond as JSON: {{\"clips\": [{{\"start\": 12.3, \"end\": 45.6, \"reason\": \"...\"}}]}}\n\n"
        f"Transcript (timestamps in seconds):\n{transcript_block}"
    )

    payload = {
        "model": settings.LLM_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
        # See script_writer.py's identical comment: reasoning models need an explicit budget
        # or they can burn it all on hidden reasoning and return nothing.
        "max_tokens": 4000,
    }

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json=payload,
        )
        if resp.status_code == 429:
            from .script_writer import _parse_retry_after
            wait_s = _parse_retry_after(resp) or 5.0
            logger.info("LLM rate-limited during short selection, retrying once after %.1fs", wait_s)
            await asyncio.sleep(wait_s)
            resp = await client.post(
                f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                json=payload,
            )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

    data = json.loads(content)
    picks = []
    for c in data.get("clips", []):
        start, end = float(c["start"]), float(c["end"])
        if end <= start:
            continue
        dur = end - start
        if dur < min_duration * 0.6 or dur > max_duration * 1.4:
            continue  # LLM ignored the constraint too badly, skip rather than trust it
        text = _text_in_range(transcript, start, end)
        picks.append(ShortCandidate(start=start, end=end, text=text, score=1.0, reason=c.get("reason", "")))

    return _dedupe_overlaps(sorted(picks, key=lambda p: p.start))[:num_shorts]


# ---- Heuristic mode -------------------------------------------------------------------

def _select_with_heuristics(
    transcript: Transcript, source_path, num_shorts: int, min_duration: float, max_duration: float,
) -> list[ShortCandidate]:
    segments = transcript.segments
    candidates: list[ShortCandidate] = []

    # Build candidates: every contiguous run of segments starting at each index,
    # kept once its total duration lands inside [min_duration, max_duration].
    for i in range(len(segments)):
        acc_text = []
        start = segments[i].start
        for j in range(i, len(segments)):
            acc_text.append(segments[j].text)
            end = segments[j].end
            dur = end - start
            if dur > max_duration:
                break
            if dur >= min_duration:
                text = " ".join(acc_text)
                candidates.append(ShortCandidate(start=start, end=end, text=text, score=_text_score(text)))
        if len(candidates) > 400:  # sanity cap for very long sources
            break

    if not candidates:
        # source too short/choppy for the requested duration range -- fall back to
        # just using the whole thing (or as much as fits) as a single candidate.
        total = min(transcript.duration, max_duration)
        return [ShortCandidate(start=0, end=total, text=transcript.full_text, score=1.0, reason="fallback: full clip")]

    # Blend in audio energy for a shortlist only (energy probing is one ffmpeg
    # subprocess per candidate -- keep it cheap by only scoring the top text
    # candidates, then re-ranking that shortlist).
    candidates.sort(key=lambda c: c.score, reverse=True)
    shortlist = candidates[: max(20, num_shorts * 8)]
    for c in shortlist:
        c.score = 0.65 * c.score + 0.35 * _energy_score(source_path, c.start, c.duration)

    shortlist.sort(key=lambda c: c.score, reverse=True)
    return _select_spread_out(shortlist, num_shorts, transcript.duration)


def _text_score(text: str) -> float:
    hits = len(_HOOK_RE.findall(text))
    words = max(1, len(text.split()))
    density = hits / words
    length_bonus = min(1.0, words / 40)  # mild preference for substantial (not one-liner) segments
    return round(density * 3 + length_bonus, 4)


def _energy_score(source_path, start: float, duration: float) -> float:
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(source_path),
                "-af", "volumedetect", "-f", "null", "-",
            ],
            # encoding="utf-8": without it, this decodes ffmpeg's stderr using
            # locale.getpreferredencoding(False), which is cp1252 on Windows -- see the
            # matching comment on renderer.py's _run() for the confirmed corruption this
            # causes with real UTF-8 ffmpeg output.
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace",
        )
        match = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", proc.stderr)
        if not match:
            return 0.5
        mean_db = float(match.group(1))
        # -35dB (quiet) -> 0.0, -5dB (loud/animated) -> 1.0, clamped
        return max(0.0, min(1.0, (mean_db + 35) / 30))
    except Exception:  # noqa: BLE001
        return 0.5


def _select_spread_out(ranked: list[ShortCandidate], num_shorts: int, total_duration: float) -> list[ShortCandidate]:
    min_gap = max(5.0, total_duration / max(4, num_shorts * 3))
    selected: list[ShortCandidate] = []
    for c in ranked:
        if len(selected) >= num_shorts:
            break
        overlaps = any(not (c.end <= s.start - min_gap or c.start >= s.end + min_gap) for s in selected)
        if not overlaps:
            selected.append(c)
    # if the spread-out constraint left us short, backfill from remaining ranked candidates
    if len(selected) < num_shorts:
        for c in ranked:
            if len(selected) >= num_shorts:
                break
            if c in selected:
                continue
            overlaps = any(not (c.end <= s.start or c.start >= s.end) for s in selected)
            if not overlaps:
                selected.append(c)
    return sorted(selected, key=lambda c: c.start)


def _dedupe_overlaps(picks: list[ShortCandidate]) -> list[ShortCandidate]:
    result: list[ShortCandidate] = []
    for c in picks:
        if not any(not (c.end <= s.start or c.start >= s.end) for s in result):
            result.append(c)
    return result


def _text_in_range(transcript: Transcript, start: float, end: float) -> str:
    parts = [s.text for s in transcript.segments if s.start >= start - 0.5 and s.end <= end + 0.5]
    return " ".join(parts)
