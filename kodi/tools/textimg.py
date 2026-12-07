"""Text-to-PNG rendering with Big Shoulders Display, used at build time only.

Kodi script add-ons can only use the active skin's fonts, so display type is
rendered here as white images and tinted in the skin with colordiffuse.

Every image follows one vertical convention so the skin generator can place it
without guessing: the cap height of the first line starts PAD_TOP(size) pixels
from the top, and line i's baseline is at cap_top + cap_height + i * line_height.
"""

import math
import os
from functools import lru_cache
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "..", "fonts")
FONTS = {
    700: os.path.join(FONT_DIR, "big-shoulders-display-latin-700-normal.woff2"),
    800: os.path.join(FONT_DIR, "big-shoulders-display-latin-800-normal.woff2"),
}

WHITE = (255, 255, 255, 255)


@lru_cache(maxsize=None)
def font(weight: int, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS[weight], size)


@lru_cache(maxsize=None)
def cap_metrics(weight: int, size: int) -> Tuple[int, int]:
    """(cap top offset from the draw origin, cap height) measured on 'H'."""
    _, top, _, bottom = font(weight, size).getbbox("H")
    return top, bottom - top


def pad_top(size: int) -> int:
    return int(math.ceil(size * 0.12))


def descent(size: int) -> int:
    return int(math.ceil(size * 0.26))


def line_width(text: str, weight: int, size: int, tracking: float) -> float:
    """Advance width including CSS-style letter spacing after every character."""
    f = font(weight, size)
    return f.getlength(text) + len(text) * tracking * size


def draw_line(draw: ImageDraw.ImageDraw, x: float, baseline: float, text: str, weight: int, size: int,
              tracking: float, fill=WHITE) -> None:
    f = font(weight, size)
    top, cap_h = cap_metrics(weight, size)
    y = baseline - cap_h - top
    if not tracking:
        draw.text((x, y), text, font=f, fill=fill)
        return
    # Kerning-aware positions: the prefix length includes kerning pairs.
    for i, ch in enumerate(text):
        cx = x + f.getlength(text[:i]) + i * tracking * size
        draw.text((cx, y), ch, font=f, fill=fill)


class Rendered:
    def __init__(self, image: Image.Image, cap_top: int, cap_h: int, line_h: int, lines: int):
        self.image = image
        self.cap_top = cap_top
        self.cap_h = cap_h
        self.line_h = line_h
        self.lines = lines

    @property
    def size(self) -> Tuple[int, int]:
        return self.image.size


def render(lines: Sequence[str], size: int, weight: int = 800, tracking: float = 0.0,
           line_height: Optional[int] = None, align: str = "left", width: Optional[int] = None,
           height: Optional[int] = None, valign: str = "top", fill=WHITE,
           runs: Optional[Sequence[Sequence[Tuple[str, Tuple[int, int, int, int]]]]] = None) -> Rendered:
    """Render one or more lines.

    width: canvas width (lines aligned inside it); default fits the widest line.
    height/valign: optional fixed canvas height, text block aligned top or bottom.
    runs: optional per-line list of (text, colour) runs for multi-colour lines.
    """
    if isinstance(lines, str):
        lines = [lines]
    lh = line_height or size
    top, cap_h = cap_metrics(weight, size)
    widths = [line_width(l, weight, size, tracking) for l in lines]
    w = int(math.ceil(max(widths) if widths else 1)) + 2
    W = width or w
    block_h = pad_top(size) + cap_h + (len(lines) - 1) * lh + descent(size)
    H = height or block_h
    y0 = 0 if valign == "top" else H - block_h
    img = Image.new("RGBA", (max(1, W), max(1, H)), (255, 255, 255, 0))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        lw = widths[i]
        if align == "right":
            x = W - lw - 1
        elif align == "center":
            x = (W - lw) / 2.0
        else:
            x = 1
        baseline = y0 + pad_top(size) + cap_h + i * lh
        if runs:
            for text, colour in runs[i]:
                draw_line(d, x, baseline, text, weight, size, tracking, colour)
                x += line_width(text, weight, size, tracking)
        else:
            draw_line(d, x, baseline, line, weight, size, tracking, fill)
    return Rendered(img, y0 + pad_top(size), cap_h, lh, len(lines))


def fit_lines(text: str, weight: int, size: int, tracking: float, max_w: int, max_lines: int) -> Optional[List[str]]:
    """Greedy word wrap by pixel width; None if it needs more than max_lines."""
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if line_width(trial, weight, size, tracking) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines or any(line_width(l, weight, size, tracking) > max_w for l in lines):
        return None
    return lines


def balanced(text: str, weight: int, size: int, tracking: float, max_w: int, max_lines: int) -> Optional[List[str]]:
    """Like CSS text-wrap: balance: the fewest lines, then the most even widths."""
    words = text.split()
    best = None
    for n in range(1, max_lines + 1):
        if n > len(words):
            break
        # Try every split into n lines (titles are short, so brute force is fine).
        def splits(ws, k):
            if k == 1:
                yield [" ".join(ws)]
                return
            for i in range(1, len(ws) - k + 2):
                for rest in splits(ws[i:], k - 1):
                    yield [" ".join(ws[:i])] + rest
        for cand in splits(words, n):
            ws = [line_width(l, weight, size, tracking) for l in cand]
            if max(ws) > max_w:
                continue
            score = max(ws) - min(ws)
            if best is None or score < best[0]:
                best = (score, cand)
        if best:
            return best[1]
    return None


def save(img: Image.Image, path: str, quantize: bool = True) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if quantize and img.mode == "RGBA":
        # 8-bit palette PNG with alpha keeps text sharp and files small.
        q = img.quantize(colors=64, method=Image.Quantize.FASTOCTREE)
        q.save(path, optimize=True)
    else:
        img.save(path, optimize=True)
