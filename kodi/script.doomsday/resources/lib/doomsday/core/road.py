"""Map geometry, ported from PathMap.svelte and scaled for a 1920x1080 TV canvas.

Used at build time (to bake the road and place every control) and in tests.
The add-on itself reads the generated layout files, so these numbers live in
one place.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[float, float]

# Canvas and map column (TV values; upstream desktop values in comments).
CANVAS_W = 1920
SAFE_X = 96                # ~5% title-safe margin
CX = CANVAS_W / 2.0
AMP = 340.0                # min(w * 0.26, 270)
TILE_W = 150               # 112
TILE_H = 225               # 168
STEP = 280                 # 206: one stop row
LABEL_GAP = 26             # 18
TILT = 2.5                 # degrees, -2.5 for even route index, +2.5 for odd
NEXT_SCALE = 1.12
FREQ = 0.78                # x = cx + amp * sin(0.78 * i)

# Road strokes (upstream: 34 / 26 / 2.5, dash 12 14, lit 6)
EDGE_W = 40
ROAD_W = 30
DASH_W = 3
DASH = (14, 16)
LIT_W = 7

# Strips are cropped to this horizontal band (the road never leaves it).
STRIP_X0 = int(CX - AMP - 80)
STRIP_X1 = int(CX + AMP + 80)


def stop_x(i: int) -> float:
    return CX + AMP * math.sin(i * FREQ)


def tilt(i: int) -> float:
    return TILT if i % 2 else -TILT


def label_left(i: int) -> bool:
    """Upstream puts the label left of the tile when the tile is right of centre."""
    return stop_x(i) > CX


def label_room(i: int) -> float:
    """Pixels available for the label between the tile and the safe edge."""
    x = stop_x(i)
    if label_left(i):
        return x - TILE_W / 2 - LABEL_GAP - SAFE_X
    return (CANVAS_W - SAFE_X) - (x + TILE_W / 2 + LABEL_GAP)


def wrap(title: str, max_chars: int) -> List[str]:
    """PathMap.svelte wrap(): greedy by characters, at most 3 lines, ellipsis."""
    words = title.split(" ")
    lines: List[str] = []
    line = ""
    for word in words:
        if len((line + " " + word).strip()) > max_chars and line:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        lines.append(line)
    if len(lines) > 3:
        return [lines[0], lines[1], " ".join(lines[2:])[: max_chars - 1] + "…"]
    return lines


def chapter_points(offset: int, count: int, continues: bool) -> Tuple[List[Point], int]:
    """Road control points for one chapter in chapter-local pixels.

    Row k is [k*STEP, (k+1)*STEP) with the stop at its vertical centre. The road
    leads in from the top edge straight above the first stop and, when the road
    continues, leaves through the bottom edge at the x the next index would have.
    Returns (points, height).
    """
    half = STEP / 2.0
    pts = [(stop_x(offset + k), half + k * STEP) for k in range(count)]
    height = count * STEP
    start = (pts[0][0], 0.0)
    out = [start] + pts
    if continues:
        out.append((stop_x(offset + count), float(height)))
    return out, height


def catmull_rom(pts: Sequence[Point], samples: int = 24) -> List[Point]:
    """Sample the same Catmull-Rom-as-Bezier curve upstream draws (tension 1/6)."""
    if len(pts) < 2:
        return list(pts)
    out: List[Point] = [pts[0]]
    for i in range(len(pts) - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(len(pts) - 1, i + 2)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
        for s in range(1, samples + 1):
            t = s / float(samples)
            u = 1 - t
            x = u * u * u * p1[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * p2[0]
            y = u * u * u * p1[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * p2[1]
            out.append((x, y))
    return out
