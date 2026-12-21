"""
voxel/models.py
---------------
Builds the starter voxel models in code and saves them to assets/voxels/*.vox.

You only need this file if you want to regenerate the models:
    python -m voxel.models            # writes any missing .vox files
    python -m voxel.models --force    # overwrites them (undoes your edits!)

Easier: open the .vox files in MagicaVoxel or Goxel and paint/sculpt them by hand.
For the fish, keep the same layout (head toward +x, tail on the left, body centre
around FISH_BODY_CENTRE) so the tail-wave animation in art.py still lines up.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

from voxel.vox_io import save_vox

from core.paths import APP_ROOT  # noqa: E402

VOXEL_DIR = APP_ROOT / "assets" / "voxels"

# ---- Fish layout constants (art.py's animation reads these) -------------------
FISH_SIZE = (48, 42, 13)            # x (length), y (height), z (thickness)
FISH_BODY_CENTRE = (31, 21, 6)
FISH_BODY_RADII = (11.5, 6.5, 4.2)
FISH_TAIL_START = 20                # voxels with x < this are tail fin


def _palette(colours: dict[int, tuple[int, int, int]]) -> np.ndarray:
    pal = np.zeros((256, 3), np.uint8)
    for i, c in colours.items():
        pal[i] = c
    return pal


# Palette slots for the fish (repaint these in MagicaVoxel to recolour Finley).
FISH_COLOURS = {
    1: (205, 30, 62),    # body
    2: (238, 78, 104),   # belly (lighter)
    3: (150, 22, 52),    # back (darker)
    4: (232, 52, 92),    # fin near body
    5: (222, 70, 150),   # fin middle (magenta)
    6: (168, 80, 226),   # fin outer (purple)
    7: (110, 120, 250),  # fin tips (blue)
    8: (150, 34, 100),   # fin rays
    9: (18, 18, 28),     # eye
    10: (250, 250, 250), # eye highlight
    11: (110, 12, 42),   # mouth
    12: (95, 125, 245),  # iridescent scales
}


def build_fish() -> tuple[np.ndarray, np.ndarray]:
    sx, sy, sz = FISH_SIZE
    g = np.zeros(FISH_SIZE, np.uint8)
    cx, cy, cz = FISH_BODY_CENTRE
    rx, ry, rz = FISH_BODY_RADII
    rng = np.random.default_rng(7)

    def fin_colour(t: float) -> int:          # t: 0 near body .. 1 at the tip
        return 4 if t < 0.45 else 5 if t < 0.72 else 6 if t < 0.9 else 7

    # Tail: a big scalloped fan, one voxel thick (three near the body).
    ox = FISH_TAIL_START
    for x in range(1, ox + 1):
        for y in range(sy):
            dx, dy = ox - x, (y - cy)
            ang = math.degrees(math.atan2(dy, max(dx, 0.01)))
            if abs(ang) > 62:
                continue
            d = math.hypot(dx, dy * 0.8)
            radius = 17.5 + 1.6 * math.sin(math.radians(ang) * 9)
            if d > radius:
                continue
            col = 8 if (ang % 13 < 2.2 and d > 4) else fin_colour(d / radius)
            g[x, y, cz] = col
            if d < 5:
                g[x, y, cz - 1] = g[x, y, cz + 1] = col

    # Body: an ellipsoid, darker back / lighter belly / a few shiny blue scales.
    for x in range(sx):
        for y in range(sy):
            for z in range(sz):
                e = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + ((z - cz) / rz) ** 2
                if e <= 1:
                    col = 3 if y > cy + 3 else 2 if y < cy - 3 else 1
                    if y >= cy and rng.random() < 0.09:
                        col = 12
                    g[x, y, z] = col

    def body_top(x):
        t = 1 - ((x - cx) / rx) ** 2
        return cy + int(ry * math.sqrt(max(0, t)))

    def body_bottom(x):
        t = 1 - ((x - cx) / rx) ** 2
        return cy - int(ry * math.sqrt(max(0, t)))

    # Dorsal fin (top): tall at the back, scalloped edge.
    for x in range(21, 35):
        h = 13 - (x - 21) * 0.6 + 1.2 * math.sin(x * 1.3)
        top = body_top(x)
        for k in range(1, int(h) + 1):
            g[x, min(sy - 1, top + k), cz] = 8 if x % 3 == 0 and k > 1 else fin_colour(k / h)

    # Anal fin (bottom): long and flowing toward the tail.
    for x in range(14, 34):
        h = 6 + (34 - x) * 0.4 + 1.0 * math.sin(x * 1.1)
        bottom = body_bottom(max(x, int(cx - rx) + 1))
        for k in range(1, int(h) + 1):
            g[x, max(0, bottom - k), cz] = 8 if x % 3 == 1 and k > 1 else fin_colour(k / h)

    # Pectoral fins: small paddles on each side.
    for z in (cz - 5, cz + 5):
        for x in range(32, 36):
            for y in range(cy - 3, cy):
                g[x, y, z] = 4

    # Eyes and mouth go on the outermost body voxel.
    for side in (+1, -1):
        for (x, y, col) in ((38, cy + 2, 9), (39, cy + 2, 9), (38, cy + 3, 10)):
            zs = [z for z in range(sz) if g[x, y, z] in (1, 2, 3, 12)]
            if zs:
                g[x, y, max(zs) if side > 0 else min(zs)] = col
    xs = [x for x in range(sx) if g[x, cy - 1, cz]]
    g[max(xs), cy - 1, cz] = 11
    return g, _palette(FISH_COLOURS)


def build_plant() -> tuple[np.ndarray, np.ndarray]:
    g = np.zeros((22, 34, 9), np.uint8)
    pal = _palette({1: (40, 150, 70), 2: (65, 180, 85), 3: (30, 115, 55), 4: (95, 205, 110)})
    stalks = [(6, 32, 3), (10, 25, 5), (14, 29, 2), (17, 18, 4), (4, 15, 6)]
    for i, (x, h, z) in enumerate(stalks):
        for y in range(h):
            col = 1 + (i + y // 6) % 3
            g[x, y, z] = g[x, y, z + 1] = col
            if y < h * 0.7:
                g[x + 1, y, z] = col                 # thicker at the base
            if y % 4 == 2 and y < h - 2:           # leaves alternate sides
                side = 1 if (y // 4 + i) % 2 else -1
                for k in (1, 2, 3):
                    if 0 <= x + side * k < g.shape[0]:
                        g[x + side * k, y + (k - 1), z] = g[x + side * k, y + (k - 1), z + 1] = 4
    return g, pal


def build_rock() -> tuple[np.ndarray, np.ndarray]:
    g = np.zeros((22, 11, 12), np.uint8)
    pal = _palette({1: (110, 110, 120), 2: (135, 135, 145), 3: (85, 86, 98), 4: (150, 150, 158)})
    rng = np.random.default_rng(3)
    for x in range(22):
        for y in range(11):
            for z in range(12):
                for (bx, by, bz, r) in ((8, 0, 6, 8.5), (16, 0, 5, 6.0)):
                    d = math.sqrt(((x - bx) / r) ** 2 + ((y - by) / (r * 0.95)) ** 2 + ((z - bz) / (r * 0.7)) ** 2)
                    if d <= 1 + rng.uniform(-0.08, 0.08):
                        g[x, y, z] = 4 if y > 6 else rng.choice([1, 2, 3])
    return g, pal


def build_moss_ball() -> tuple[np.ndarray, np.ndarray]:
    g = np.zeros((11, 10, 11), np.uint8)
    pal = _palette({1: (45, 115, 50), 2: (70, 150, 70), 3: (35, 95, 40)})
    rng = np.random.default_rng(5)
    for x in range(11):
        for y in range(10):
            for z in range(11):
                if (x - 5) ** 2 + (y - 4.5) ** 2 + (z - 5) ** 2 <= 4.8 ** 2 + rng.uniform(-3, 3):
                    g[x, y, z] = rng.choice([1, 2, 3])
    return g, pal


def build_castle() -> tuple[np.ndarray, np.ndarray]:
    g = np.zeros((30, 28, 12), np.uint8)
    pal = _palette({1: (160, 150, 132), 2: (138, 128, 112), 3: (182, 172, 152), 4: (40, 34, 34), 5: (200, 60, 60)})
    rng = np.random.default_rng(9)

    def block(x0, x1, y0, y1, z0, z1):
        for x in range(x0, x1):
            for y in range(y0, y1):
                for z in range(z0, z1):
                    g[x, y, z] = 3 if (y % 3 == 0 and x % 4 == 0) else rng.choice([1, 1, 2])

    block(5, 25, 0, 16, 2, 10)                      # keep
    for x in range(5, 25, 3):                       # battlements
        block(x, x + 2, 16, 18, 2, 10)
    for tx in (0, 22):                              # towers
        block(tx, tx + 8, 0, 23, 1, 11)
        for x in range(tx, tx + 8, 3):
            block(x, x + 2, 23, 25, 1, 11)
        g[tx + 3:tx + 5, 15:18, 11 - 1] = 4         # windows
    g[13:17, 0:8, 9] = 4                            # door
    g[14:16, 8, 9] = 4
    for y in range(25, 28):                         # flag on the left tower
        g[4, y, 6] = 2
    g[5:8, 26:28, 6] = 5
    return g, pal


def build_driftwood() -> tuple[np.ndarray, np.ndarray]:
    g = np.zeros((40, 18, 8), np.uint8)
    pal = _palette({1: (112, 74, 42), 2: (90, 58, 32), 3: (134, 92, 56)})
    rng = np.random.default_rng(11)

    def branch(p0, p1, thick):
        steps = int(max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1])) * 2) + 1
        for i in range(steps + 1):
            t = i / steps
            x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
            for dx in range(-thick, thick + 1):
                for dy in range(-thick, thick + 1):
                    xi, yi = int(x + dx), int(y + dy)
                    if 0 <= xi < 40 and 0 <= yi < 18:
                        for z in range(4 - thick, 4 + thick + 1):
                            g[xi, yi, z] = rng.choice([1, 2, 3])

    branch((1, 1), (38, 2), 1)
    branch((18, 2), (26, 15), 1)
    branch((24, 11), (31, 16), 0)
    branch((8, 2), (4, 8), 0)
    return g, pal


def build_pellet() -> tuple[np.ndarray, np.ndarray]:
    g = np.ones((2, 2, 2), np.uint8)
    g[1, 1, 1] = 2
    return g, _palette({1: (135, 80, 38), 2: (180, 120, 60)})


def build_gravel(width: int = 162, depth: int = 9) -> tuple[np.ndarray, np.ndarray]:
    g = np.zeros((width, 4, depth), np.uint8)
    pal = _palette({1: (150, 130, 105), 2: (120, 105, 85), 3: (182, 166, 140), 4: (96, 86, 76),
                    5: (204, 194, 172), 6: (80, 70, 60)})
    rng = np.random.default_rng(42)
    g[:, 0:2, :] = rng.choice([1, 2, 4, 6], size=(width, 2, depth))
    bumps = rng.random((width, depth)) < 0.45
    g[:, 2, :] = np.where(bumps, rng.choice([1, 2, 3, 5], size=(width, depth)), 0)
    g[:, 3, :] = np.where(bumps & (rng.random((width, depth)) < 0.25), rng.choice([3, 5], size=(width, depth)), 0)
    return g, pal


BUILDERS = {
    "fish": build_fish,
    "plant": build_plant,
    "rock": build_rock,
    "moss_ball": build_moss_ball,
    "castle": build_castle,
    "driftwood": build_driftwood,
    "pellet": build_pellet,
    "gravel": build_gravel,
}


def ensure_models(force: bool = False) -> None:
    """Write any missing .vox files (all of them with force=True)."""
    VOXEL_DIR.mkdir(parents=True, exist_ok=True)
    for name, builder in BUILDERS.items():
        path = VOXEL_DIR / f"{name}.vox"
        if force or not path.exists():
            grid, palette = builder()
            save_vox(path, grid, palette)
            print(f"[voxel] wrote {path.name} ({int((grid > 0).sum())} voxels)")


if __name__ == "__main__":
    ensure_models(force="--force" in sys.argv)
