"""
What a job costs in credits, for the features whose real cost depends on length or on options.

Flat per-feature prices live in the `credit_costs` table (admin-editable) and are charged by
`check_and_deduct_credits`. Three features cost us more the longer or fancier they get, so their
price is built here instead:

  video         base + (premium-voice rate x minutes) + (price per AI scene image x images)
  script audio  minutes x (free-voice rate, or the premium-voice rate)
  translation   minutes of source video x (free-voice or premium-voice rate)

The same functions produce the quote shown next to the button and the amount actually charged,
so the two can never disagree. Free voices (edge-tts), stock footage and our own rendering cost
us almost nothing; a paid ElevenLabs voice and Stability images are what cost real money.

Every account also gets a small pool of free credits each day. It can only pay for the tools that cost
us nothing (a quote's `free_eligible`): Basic videos, slideshows, standard-voice audio, shorts and
standard-voice translation. It covers what it can and the rest comes from the credit balance.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from typing import Optional

from ..config import Settings
from ..db import credit_store
from .ai_music import AI_MUSIC_STYLE
from .media_sourcing import MediaSourcer

logger = logging.getLogger("app.pricing")

# ElevenLabs narration runs ~900 characters per minute, which is also how we turn a pasted script
# into minutes before it has been synthesized.
CHARS_PER_SECOND = 15
# A scene lasts roughly 10 seconds, so a video needs about one image per 10 seconds of narration.
SECONDS_PER_SCENE = 10
_VISUAL_TAG = re.compile(r"^[ \t]*\[visual:\s*(.+?)\][ \t]*$", re.IGNORECASE | re.MULTILINE)


@dataclass
class Quote:
    credits: int
    lines: list[dict] = field(default_factory=list)  # what the total is made of, for the UI
    free_eligible: bool = False  # free-for-us: may be paid from the free daily credits
    seconds: int = 0
    premium_voice: bool = False

    def as_dict(self) -> dict:
        return {"credits": self.credits, "lines": self.lines, "free_eligible": self.free_eligible, "seconds": self.seconds, "premium_voice": self.premium_voice}


def _cost(key: str) -> int:
    try:
        return credit_store.get_cost(key)
    except ValueError:
        logger.error("No credit cost configured for '%s' -- treating it as free", key)
        return 0


def is_charged(settings: Settings, user: dict) -> bool:
    """Same exemptions as check_and_deduct_credits: billing off, local user and admins pay nothing."""
    return bool(settings.billing_configured and user["id"] != "local" and not user.get("is_admin"))


def uses_premium_voice(settings: Settings, voice: Optional[str]) -> bool:
    """True when the narration will come from (paid) ElevenLabs. A chosen free voice is honored;
    "auto" means the best available voice, which is ElevenLabs whenever it's configured."""
    if not settings.elevenlabs_configured:
        return False
    voice = voice or "auto"
    return voice == "auto" or voice.startswith("elevenlabs:")


def _length_label(seconds: float) -> str:
    """"45 s", "2 min", "2.5 min" -- for the itemised price lines."""
    if seconds < 60:
        return f"{round(seconds)} s"
    return f"{round(seconds / 60, 1):g} min"


def _per_minute(rate: int, seconds: float) -> int:
    return math.ceil(rate * seconds / 60) if rate > 0 else 0


def video_seconds(req: dict) -> float:
    if req.get("mode") == "script" and req.get("script"):
        text = _VISUAL_TAG.sub("", req["script"]).strip()
        return max(5.0, len(text) / CHARS_PER_SECOND)
    return float(req.get("target_duration_seconds") or 60)


def _ai_image_count(settings: Settings, req: dict, seconds: float) -> int:
    """Upper bound of AI scene images: every scene when the user asks for AI visuals, and the
    illustration-first video types on auto. Needs a Stability key; without one nothing is generated."""
    if not settings.STABILITY_API_KEY:
        return 0
    source = str(getattr(req.get("visual_source"), "value", req.get("visual_source")) or "auto")
    video_type = str(getattr(req.get("video_type"), "value", req.get("video_type")) or "")
    if source == "ai" or (source == "auto" and video_type in MediaSourcer._PREFER_ILLUSTRATION_FOR):
        return math.ceil(seconds / SECONDS_PER_SCENE)
    return 0


def _ai_clip_count(settings: Settings, req: dict, seconds: float) -> int:
    """"AI-generated video clips" visuals make one paid AI clip per scene (a Stability still that is then
    animated), priced like a standalone clip. Needs an AI-video provider; without one it falls back to stock."""
    source = str(getattr(req.get("visual_source"), "value", req.get("visual_source")) or "auto")
    if source == "ai_video" and settings.ai_video_provider_configured:
        return math.ceil(seconds / SECONDS_PER_SCENE)
    return 0


def video_quote(settings: Settings, req: dict) -> Quote:
    seconds = video_seconds(req)
    lines = [{"label": "Video", "credits": _cost("video")}]
    total = _cost("video")

    premium = uses_premium_voice(settings, req.get("voice"))
    if premium:
        quality = str(req.get("narration_quality") or "best")
        rate = _cost("narration_fast" if quality == "fast" else "narration_best")
        narration = _per_minute(rate, seconds)
        lines.append({"label": f"Premium voice ({'Fast' if quality == 'fast' else 'Best'}, {_length_label(seconds)})", "credits": narration})
        total += narration

    images = _ai_image_count(settings, req, seconds)
    if images:
        cost = images * _cost("video_ai_image")
        lines.append({"label": f"AI images (up to {images})", "credits": cost})
        total += cost

    clips = _ai_clip_count(settings, req, seconds)
    if clips:
        cost = clips * _cost("ai_video")
        lines.append({"label": f"AI video clips (up to {clips})", "credits": cost})
        total += cost

    # "AI-composed" background music is generated by ElevenLabs Music (billed per minute, capped at 5 min).
    ai_music = bool(req.get("music", True) and req.get("music_style") == AI_MUSIC_STYLE and settings.elevenlabs_configured)
    if ai_music:
        cost = _per_minute(_cost("music_ai"), min(seconds, 300))
        lines.append({"label": f"AI-composed music ({_length_label(min(seconds, 300))})", "credits": cost})
        total += cost

    free_ok = (
        not premium and images == 0 and clips == 0 and not ai_music
        and seconds <= credit_store.get_config_int("free_basic_max_seconds", 60)
    )
    return Quote(credits=total, lines=lines, free_eligible=free_ok, seconds=round(seconds), premium_voice=premium)


def audio_quote(settings: Settings, script: str, voice: Optional[str]) -> Quote:
    seconds = max(5.0, len(script.strip()) / CHARS_PER_SECOND)
    premium = uses_premium_voice(settings, voice)
    rate = _cost("narration_best") if premium else _cost("audio")
    credits = max(1, _per_minute(rate, seconds)) if rate > 0 else 0
    label = f"{'Premium' if premium else 'Free'} voice, {_length_label(seconds)}"
    return Quote(credits=credits, lines=[{"label": label, "credits": credits}], seconds=round(seconds),
                 free_eligible=not premium, premium_voice=premium)


def translation_quote(settings: Settings, source_seconds: float, voice: Optional[str]) -> Quote:
    seconds = max(5.0, float(source_seconds or 60))
    premium = uses_premium_voice(settings, voice)
    rate = _cost("translation" if premium else "translation_basic")
    credits = max(1, _per_minute(rate, seconds)) if rate > 0 else 0
    label = f"{'Premium' if premium else 'Free'} voice, {_length_label(seconds)} of video"
    return Quote(credits=credits, lines=[{"label": label, "credits": credits}], seconds=round(seconds),
                 free_eligible=not premium, premium_voice=premium)


def audio_tool_quote(feature_key: str, seconds: float) -> Quote:
    """Noise removal and the voice changer both run on ElevenLabs, which bills them per minute of audio."""
    seconds = max(1.0, float(seconds or 60))
    credits = max(1, _per_minute(_cost(feature_key), seconds))
    return Quote(credits=credits, lines=[{"label": f"{_length_label(seconds)} of audio", "credits": credits}], seconds=round(seconds))


def slideshow_quote() -> Quote:
    credits = _cost("slideshow")
    return Quote(credits=credits, lines=[{"label": "Slideshow", "credits": credits}], free_eligible=True)


def repurpose_quote(num_shorts: int) -> Quote:
    n = max(1, int(num_shorts))
    credits = n * _cost("repurpose")
    return Quote(credits=credits, lines=[{"label": f"{n} short{'s' if n != 1 else ''}", "credits": credits}], free_eligible=True)


def pool_size() -> int:
    return credit_store.get_config_int("free_daily_credits", 0)


def free_pool_status(user: dict) -> dict:
    """The user's free daily credits, for the UI."""
    per_day = pool_size()
    left = credit_store.free_pool_left(user["id"], per_day) if user["id"] != "local" else per_day
    return {"per_day": per_day, "left": left, "max_seconds": credit_store.get_config_int("free_basic_max_seconds", 60)}


def charge(
    settings: Settings, user: dict, feature_key: str, credits: int, eligible: bool, created: Optional[list[dict]] = None,
) -> tuple[int, Optional[int]]:
    """Takes payment for one job before it starts. A free-for-us job (`eligible`) is paid from the account's
    free daily credits first, and only the rest comes out of the credit balance -- so a poor user can keep
    using the free tools without ever buying anything. Returns (credits taken from the balance, free-pool
    reservation id or None); attach the reservation to the job with credit_store.attach_free_pool(...) once
    it exists. `created` = earlier jobs of a batch, cancelled (and refunded) if this one can't be afforded."""
    from .auth import check_and_deduct_credits, check_and_deduct_credits_for_batch  # auth also imports db; keep it lazy

    if not is_charged(settings, user):
        return 0, None
    covered, reservation = (0, None)
    if eligible and credits > 0:
        covered, reservation = credit_store.take_free_pool(user["id"], credits, pool_size())
    to_pay = credits - covered
    try:
        if created is None:
            paid = check_and_deduct_credits(settings, user, feature_key, amount=to_pay)
        else:
            paid = check_and_deduct_credits_for_batch(settings, user, feature_key, created, amount=to_pay)
    except Exception:
        if reservation is not None:
            credit_store.release_free_pool(reservation_id=reservation)  # nothing was bought, so nothing is used up
        raise
    return paid, reservation


def charge_video(settings: Settings, user: dict, req: dict, created: Optional[list[dict]] = None) -> tuple[int, Optional[int]]:
    quote = video_quote(settings, req)
    return charge(settings, user, "video", quote.credits, quote.free_eligible, created)
