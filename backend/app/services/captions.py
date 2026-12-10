"""
Builds an .ass subtitle file with word-by-word karaoke-style highlighting
(the "TikTok captions" look) from a global, time-offset-adjusted list of
word timings, burned into the video via ffmpeg's `ass` filter (libass).

RTL scripts (Arabic, Urdu, Hebrew, ...) get a different, PLAIN rendering
path -- no per-word karaoke tags. libass's bidi/shaping algorithm expects
to reorder and contextually shape a whole line as one run; splitting a
line into several `{\\kf...}word` runs breaks that (confirmed by direct
testing: an Urdu translation rendered as visibly disconnected/reordered
glyphs, with fragments that looked like stray Latin letters, even though
the underlying .ass data was verified byte-correct). Losing the word-by-
word highlight for RTL lines is a worthwhile trade for actually-readable
text. A different system font is used too -- "Arial Black" has no
Arabic-script glyphs, and depending on the font-fallback path, mixing
that gap with per-word tags was very likely compounding the corruption.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..models import AspectRatio, ASPECT_RATIO_DIMENSIONS

MAX_WORDS_PER_LINE = 4
MAX_CHARS_PER_LINE = 26

# Hebrew (U+0590-05FF), Arabic (U+0600-06FF), Arabic Supplement (U+0750-077F), and Arabic
# Extended-A (U+08A0-08FF, covers the extra letters Urdu/Sindhi/Pashto add to the Arabic script).
_RTL_PATTERN = re.compile("[֐-׿؀-ۿݐ-ݿࢠ-ࣿ]")


def _is_rtl_text(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    rtl_count = sum(1 for c in letters if _RTL_PATTERN.match(c))
    return rtl_count / len(letters) > 0.4


@dataclass
class GlobalWord:
    word: str
    start: float  # seconds, absolute in the final timeline
    end: float
    scene_index: int = 0  # caption lines never merge words from different scenes/sentences


SENTENCE_PAUSE_GAP = 0.35  # seconds; a gap this large between words also forces a new caption line


@dataclass
class TitleCard:
    text: str
    start: float
    end: float


def _fmt_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def _group_lines(words: list[GlobalWord]) -> list[list[GlobalWord]]:
    lines: list[list[GlobalWord]] = []
    current: list[GlobalWord] = []
    current_chars = 0
    prev_word: GlobalWord | None = None
    for w in words:
        clean = w.word.strip()
        if not clean:
            continue
        would_len = current_chars + len(clean) + 1
        crosses_scene = prev_word is not None and w.scene_index != prev_word.scene_index
        big_pause = prev_word is not None and (w.start - prev_word.end) > SENTENCE_PAUSE_GAP
        if current and (crosses_scene or big_pause or len(current) >= MAX_WORDS_PER_LINE or would_len > MAX_CHARS_PER_LINE):
            lines.append(current)
            current, current_chars = [], 0
        current.append(w)
        current_chars += len(clean) + 1
        prev_word = w
    if current:
        lines.append(current)
    return lines


# Three visual themes for burned-in captions -- same word-timing data, different look.
# "bold" is the original/default: big Arial Black + a yellow karaoke fill-highlight.
# "minimal": smaller, thin outline, a subtler highlight color, sits a little higher.
# "classic": a plain white subtitle bar -- secondary == primary so there's no visible
# per-word highlight at all, closer to a traditional broadcast/Netflix subtitle look.
CAPTION_STYLES = {
    "bold": {
        "font": "Arial Black", "font_scale_vertical": 0.052, "font_scale_wide": 0.062,
        "bold": -1, "primary": "&H00FFFFFF", "secondary": "&H0000D7FF", "outline_color": "&H00101010",
        "outline_divisor": 22, "margin_v_scale": 0.16,
    },
    "minimal": {
        "font": "Arial", "font_scale_vertical": 0.040, "font_scale_wide": 0.048,
        "bold": 0, "primary": "&H00FFFFFF", "secondary": "&H00E6D8B0", "outline_color": "&H00202020",
        "outline_divisor": 32, "margin_v_scale": 0.12,
    },
    "classic": {
        "font": "Verdana", "font_scale_vertical": 0.040, "font_scale_wide": 0.046,
        "bold": 0, "primary": "&H00FFFFFF", "secondary": "&H00FFFFFF", "outline_color": "&H00000000",
        "outline_divisor": 26, "margin_v_scale": 0.10,
    },
}
DEFAULT_CAPTION_STYLE = "bold"


def build_ass(
    words: list[GlobalWord],
    aspect_ratio: AspectRatio,
    out_path: Path,
    title_cards: list[TitleCard] | None = None,
    caption_style: str = DEFAULT_CAPTION_STYLE,
) -> Path:
    width, height = ASPECT_RATIO_DIMENSIONS[aspect_ratio]
    is_vertical = aspect_ratio != AspectRatio.WIDESCREEN
    style = CAPTION_STYLES.get(caption_style, CAPTION_STYLES[DEFAULT_CAPTION_STYLE])
    font_size = int(height * (style["font_scale_vertical"] if is_vertical else style["font_scale_wide"]))
    title_font_size = int(font_size * 1.3)
    margin_v = int(height * style["margin_v_scale"])
    outline = max(3, font_size // style["outline_divisor"])

    header = f"""[Script Info]
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{style["font"]},{font_size},{style["primary"]},{style["secondary"]},{style["outline_color"]},&H00000000,{style["bold"]},0,0,0,100,100,0,0,1,{outline},2,2,60,60,{margin_v},1
Style: CaptionRTL,Tahoma,{font_size},{style["primary"]},{style["secondary"]},{style["outline_color"]},&H00000000,{style["bold"]},0,0,0,100,100,0,0,1,{outline},2,2,60,60,{margin_v},1
Style: Title,Arial Black,{title_font_size},&H00FFFFFF,&H0000D7FF,&H00201040,&H00000000,-1,0,0,0,100,100,0,0,1,{max(3, title_font_size // 20)},3,8,60,60,{int(height * 0.08)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    lines_out = [header]

    for line in _group_lines(words):
        start, end = line[0].start, line[-1].end
        if end <= start:
            continue
        plain_text = " ".join(w.word.strip() for w in line)

        if _is_rtl_text(plain_text):
            # No per-word karaoke tags -- let libass reorder/shape the whole line as one
            # normal run (see the module docstring for why splitting it breaks RTL text).
            lines_out.append(f"Dialogue: 0,{_fmt_time(start)},{_fmt_time(end)},CaptionRTL,,0,0,0,,{plain_text}\n")
            continue

        parts = []
        cursor = start
        for w in line:
            w_start = max(w.start, cursor)
            dur_cs = max(1, int(round((w.end - w_start) * 100)))
            parts.append(f"{{\\kf{dur_cs}}}{w.word.strip()}")
            cursor = w.end
        text = " ".join(parts)
        lines_out.append(f"Dialogue: 0,{_fmt_time(start)},{_fmt_time(end)},Caption,,0,0,0,,{text}\n")

    for card in title_cards or []:
        if card.end <= card.start or not card.text.strip():
            continue
        safe = card.text.strip().replace("\n", "\\N")
        lines_out.append(f"Dialogue: 1,{_fmt_time(card.start)},{_fmt_time(card.end)},Title,,0,0,0,,{safe}\n")

    out_path.write_text("".join(lines_out), encoding="utf-8")
    return out_path


def _fmt_srt_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_vtt_time(t: float) -> str:
    return _fmt_srt_time(t).replace(",", ".")


def build_srt(words: list[GlobalWord], out_path: Path) -> Path:
    """Standard SubRip subtitles -- plain text per line, no karaoke tags (those are an
    .ass-only concept). For platforms that want a native caption file instead of, or
    alongside, captions burned into the video pixels."""
    parts = []
    for i, line in enumerate(_group_lines(words), start=1):
        start, end = line[0].start, line[-1].end
        if end <= start:
            continue
        text = " ".join(w.word.strip() for w in line)
        parts.append(f"{i}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{text}\n\n")
    out_path.write_text("".join(parts), encoding="utf-8")
    return out_path


def build_vtt(words: list[GlobalWord], out_path: Path) -> Path:
    """WebVTT -- same grouping as build_srt, different header/timestamp format."""
    parts = ["WEBVTT\n\n"]
    for line in _group_lines(words):
        start, end = line[0].start, line[-1].end
        if end <= start:
            continue
        text = " ".join(w.word.strip() for w in line)
        parts.append(f"{_fmt_vtt_time(start)} --> {_fmt_vtt_time(end)}\n{text}\n\n")
    out_path.write_text("".join(parts), encoding="utf-8")
    return out_path
