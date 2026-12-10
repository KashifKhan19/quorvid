"""
Guaranteed-to-succeed visual fallback: a procedurally generated abstract
gradient-mesh background (no network, no API key). Used when no stock
footage/photo matches a scene's query and no AI image provider is
configured -- keeps the render pipeline from ever getting stuck.
"""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

PALETTES = [
    ((15, 23, 42), (79, 70, 229), (236, 72, 153)),    # slate -> indigo -> pink
    ((12, 10, 30), (30, 64, 175), (14, 165, 233)),     # deep navy -> blue -> cyan
    ((20, 10, 30), (109, 40, 217), (244, 63, 94)),      # violet -> rose
    ((5, 20, 15), (5, 150, 105), (163, 230, 53)),        # emerald -> lime
    ((25, 10, 5), (194, 65, 12), (250, 204, 21)),         # burnt orange -> gold
    ((10, 12, 30), (30, 41, 59), (99, 102, 241)),          # dark slate -> indigo
]


def generate_gradient_card(seed_text: str, width: int, height: int, out_path: Path) -> Path:
    seed = int(hashlib.sha1(seed_text.encode()).hexdigest(), 16)
    rng = random.Random(seed)
    base, mid, accent = rng.choice(PALETTES)

    img = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(img)

    # Diagonal base gradient
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(base[0] + (mid[0] - base[0]) * t)
        g = int(base[1] + (mid[1] - base[1]) * t)
        b = int(base[2] + (mid[2] - base[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Soft blurred accent blobs for a "mesh gradient" look
    overlay = Image.new("RGB", (width, height), (0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for _ in range(4):
        cx, cy = rng.randint(0, width), rng.randint(0, height)
        r = rng.randint(int(width * 0.25), int(width * 0.55))
        color = accent if rng.random() > 0.5 else mid
        odraw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=width // 8))
    img = Image.blend(img, overlay, alpha=0.45)

    # Subtle vignette so captions stay readable over any part of the frame
    vignette = Image.new("L", (width, height), 0)
    vdraw = ImageDraw.Draw(vignette)
    vdraw.rectangle([0, int(height * 0.65), width, height], fill=140)
    vdraw.rectangle([0, 0, width, int(height * 0.15)], fill=90)
    black = Image.new("RGB", (width, height), (0, 0, 0))
    img = Image.composite(black, img, vignette.point(lambda p: int(p * 0.55)))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=92)
    return out_path
