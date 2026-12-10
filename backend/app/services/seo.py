"""
SEO metadata pack for a finished video: 3 title options, a platform
description, and hashtags. Uses the same optional LLM key as script
writing -- no new API/key needed -- and falls back to simple template
generation when no LLM is configured, so this still works in a
from-scratch, zero-key install (same philosophy as the rest of the app).
"""

from __future__ import annotations

import json
import logging
import re

import httpx

from ..config import Settings

logger = logging.getLogger("app.seo")

_HASHTAGS_BY_TYPE = {
    "history": ["history", "didyouknow", "historytok", "education"],
    "story": ["story", "storytime", "shortstory", "fiction"],
    "explainer": ["explained", "howto", "learnontiktok", "education"],
    "motivational": ["motivation", "mindset", "selfimprovement", "inspiration"],
    "listicle": ["top5", "tips", "listicle", "lifehacks"],
    "news": ["news", "breakingnews", "currentevents", "explained"],
    "cartoon": ["cartoon", "animation", "kids", "fun"],
    "movie_explainer": ["movieexplained", "film", "moviereview", "cinema"],
    "game_lore": ["gaming", "gamelore", "videogames", "lore"],
    "custom": ["shorts", "viral", "trending"],
}

_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _template_seo_pack(topic: str, video_type: str) -> dict:
    topic = (topic or "This video").strip().rstrip(".") or "This video"
    base_tags = _HASHTAGS_BY_TYPE.get(video_type, _HASHTAGS_BY_TYPE["custom"])
    hashtags = [f"#{t}" for t in [*base_tags, "shorts"]]
    return {
        "titles": [
            topic[:100],
            f"{topic} — What You Need to Know"[:100],
            f"The Truth About {topic}"[:100],
        ],
        "description": f"{topic}. Watch to the end!\n\n{' '.join(hashtags)}",
        "hashtags": hashtags,
    }


def _parse_llm_json(content: str) -> dict:
    return json.loads(_JSON_FENCE.sub("", content.strip()))


async def generate_seo_pack(script_text: str, topic: str, video_type: str, settings: Settings) -> dict:
    """Returns {"titles": [up to 3], "description": str, "hashtags": [list]}. Never
    raises -- any LLM failure (network, bad JSON, missing key) falls back to the
    template pack so this is safe to call unconditionally in the render pipeline."""
    if not settings.llm_configured:
        return _template_seo_pack(topic, video_type)

    prompt = (
        "You are a social media growth expert. Given this short video's narration script, "
        "write:\n"
        "1. Three punchy, clickable title options (under 80 characters each, no false claims)\n"
        "2. A 2-3 sentence platform description\n"
        "3. 8-10 relevant hashtag words (no # symbol, no spaces within a tag)\n\n"
        f"Video type: {video_type}\n"
        f"Topic: {topic}\n"
        f"Script:\n{script_text[:3000]}\n\n"
        'Respond with ONLY strict JSON, no other text: '
        '{"titles": ["...", "...", "..."], "description": "...", "hashtags": ["...", ...]}'
    )
    payload = {
        "model": settings.LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.8,
        # Generous headroom: reasoning-style models (e.g. Groq's openai/gpt-oss-120b, this
        # app's recommended default) spend a chunk of max_tokens on an internal reasoning
        # trace before ever emitting the actual JSON answer -- confirmed live that a call
        # can come back with finish_reason="length" and a completely EMPTY content string
        # once the reasoning trace alone eats the whole budget. 900 leaves real room for
        # both on top of the ~300-400 tokens a titles+description+hashtags JSON needs.
        "max_tokens": 900,
    }
    last_error: Exception | None = None
    for attempt in range(2):  # one retry -- the empty-content failure mode is non-deterministic (temperature=0.8)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                    json=payload,
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]

            data = _parse_llm_json(content)
            titles = [str(t).strip() for t in data.get("titles", []) if str(t).strip()][:3]
            hashtags = [f"#{str(h).strip().lstrip('#')}" for h in data.get("hashtags", []) if str(h).strip()][:12]
            description = str(data.get("description", "")).strip()
            if not titles or not description:
                raise ValueError("LLM SEO response missing titles or description")
            return {"titles": titles, "description": description, "hashtags": hashtags}
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning("SEO pack generation attempt %d/2 failed: %s", attempt + 1, exc)

    logger.error("SEO pack generation failed after retry, falling back to template: %s", last_error)
    return _template_seo_pack(topic, video_type)
