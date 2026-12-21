"""
render3d/meshes.py
------------------
Builds every micro-voxel model as an *instance list*: one row per tiny cube.

Row layout (12 float32s), matching the vertex shader's per-instance inputs:
    0-2  position          (fish: local voxel units; everything else: world units)
    3    size              (cube edge length; 1 for the fish, whose model matrix scales it)
    4-7  colour rgba       (alpha < 1 = translucent, drawn in the transparent pass)
    8    wave / sway       (fish: undulation weight 0 head .. 1 tail; plants: sway weight)
    9    fin flutter       (fish fins ripple a little extra)
    10   emissive          (>0 glows and feeds the bloom pass, e.g. fin tips)
    11   baked AO          (0.5 .. 1, from how many neighbours surround the cube)

Only "shell" voxels (with at least one empty neighbour) are kept, so solid shapes
cost a fraction of their volume. Tweak the shapes and colours freely; the counts are
printed at startup.
"""

from __future__ import annotations

import math

import numpy as np

ROW = 12
FISH_VOXEL = 2.5            # world units per fish voxel (the fish is ~180 units long)

# World layout (units = canvas pixels on the z=0 plane).
TANK_W = 960.0
FLOOR_Y = 80.0              # top of the gravel (canvas y 460 -> world 540-460)
SURFACE_Y = 480.0           # water surface (canvas y 60)
BACK_Z, FRONT_Z = -260.0, 60.0


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _shell(filled: np.ndarray) -> np.ndarray:
    """Cells that are filled and touch at least one empty cell (6-neighbourhood)."""
    p = np.pad(filled, 1)
    interior = (p[2:, 1:-1, 1:-1] & p[:-2, 1:-1, 1:-1] & p[1:-1, 2:, 1:-1] &
                p[1:-1, :-2, 1:-1] & p[1:-1, 1:-1, 2:] & p[1:-1, 1:-1, :-2])
    return filled & ~interior


def _baked_ao(filled: np.ndarray, idx: tuple) -> np.ndarray:
    """0.5..1 occlusion from the 26 neighbours of each cell in idx."""
    p = np.pad(filled, 1).astype(np.int8)
    count = np.zeros(len(idx[0]))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if dx or dy or dz:
                    count += p[idx[0] + 1 + dx, idx[1] + 1 + dy, idx[2] + 1 + dz]
    # Cells open above are lit more; sides/bottom crevices get darker.
    return np.clip(1.0 - 0.028 * count, 0.5, 1.0)


def grid_to_rows(colour: np.ndarray, alpha: np.ndarray | None, filled: np.ndarray,
                 origin, size: float, wave=None, fin=None, emissive=None) -> np.ndarray:
    """Convert dense per-cell arrays into instance rows (shell cells only).

    colour: (X, Y, Z, 3) floats 0..1;  alpha/wave/fin/emissive: (X, Y, Z) or None.
    origin: world (or local) position of cell (0, 0, 0)'s centre.
    """
    keep = _shell(filled)
    idx = np.nonzero(keep)
    n = len(idx[0])
    rows = np.zeros((n, ROW), np.float32)
    rows[:, 0] = origin[0] + idx[0] * size
    rows[:, 1] = origin[1] + idx[1] * size
    rows[:, 2] = origin[2] + idx[2] * size
    rows[:, 3] = size
    rows[:, 4:7] = colour[idx]
    rows[:, 7] = 1.0 if alpha is None else alpha[idx]
    if wave is not None:
        rows[:, 8] = wave[idx]
    if fin is not None:
        rows[:, 9] = fin[idx]
    if emissive is not None:
        rows[:, 10] = emissive[idx]
    rows[:, 11] = _baked_ao(filled, idx)
    return rows


def _mix(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def _noise3(shape, seed, scale=1.0):
    """Cheap smooth-ish value noise in -1..1 (sum of a few random sines)."""
    rng = np.random.default_rng(seed)
    x, y, z = np.meshgrid(*[np.arange(s) for s in shape], indexing="ij")
    out = np.zeros(shape)
    for _ in range(4):
        f = rng.uniform(0.15, 0.6, 3) * scale
        out += np.sin(x * f[0] + y * f[1] + z * f[2] + rng.uniform(0, 6.28))
    return out / 4


# ---------------------------------------------------------------------------
# Finley: blue-bodied, red halfmoon betta, ~7,000 micro-voxels
# ---------------------------------------------------------------------------
BLUE_DEEP = (0.03, 0.16, 0.62)
BLUE = (0.08, 0.42, 0.95)
BLUE_BRIGHT = (0.38, 0.85, 1.00)
NAVY = (0.03, 0.08, 0.32)
RED_DEEP = (0.42, 0.01, 0.04)
RED = (0.88, 0.05, 0.08)
RED_BRIGHT = (1.00, 0.30, 0.26)
FIN_BLUE = (0.10, 0.40, 1.00)


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def build_fish() -> tuple[np.ndarray, np.ndarray]:
    """Returns (opaque_rows, translucent_rows) in local voxel units centred on the body.

    Head points to +x. The body is an iridescent blue; the dorsal, tail and anal fins form
    one big red "halfmoon" fan with blue streaks at the base, like a show betta.
    """
    X0, X1, Y0, Y1, Z0, Z1 = -54, 36, -44, 44, -11, 12
    xs, ys, zs = np.meshgrid(np.arange(X0, X1), np.arange(Y0, Y1), np.arange(Z0, Z1), indexing="ij")
    shape = xs.shape
    colour = np.zeros(shape + (3,))
    alpha = np.ones(shape)
    emissive = np.zeros(shape)
    fin = np.zeros(shape)
    rng = np.random.default_rng(7)
    speck = rng.random(shape)

    # ---- body: slim tapered ellipsoid, head at +x ----
    bx = xs - 6
    taper = np.where(bx < 0, 1 - np.clip(-bx / 40, 0, 1) * 0.45, 1 - np.clip(bx / 30, 0, 1) ** 2 * 0.25)
    ry, rz = 10.0 * taper, 6.6 * taper
    body = (bx / 25.0) ** 2 + (ys / ry) ** 2 + (zs / rz) ** 2 <= 1.0
    body &= xs > -20

    # Glittering blue scales: speckled bright/dark cells in a staggered scale pattern,
    # darker navy towards the head and the belly.
    scale_pat = (np.sin(xs * 0.95 + (ys % 2) * 1.6) * np.sin(ys * 0.95)) > 0.1
    glitter = np.clip(0.35 + 0.45 * scale_pat + 0.5 * (speck - 0.5) + 0.25 * _noise3(shape, 3, 0.6), 0, 1)
    body_col = _mix(BLUE, BLUE_BRIGHT, glitter * 0.85 + _smooth(-4, 6, ys) * 0.25)
    body_col = _mix(body_col, BLUE_DEEP, (speck < 0.10) * 0.6)
    body_col = _mix(body_col, NAVY, _smooth(16, 30, xs) * 0.75)            # dark face
    body_col = _mix(body_col, BLUE_DEEP, _smooth(-2, -9, ys) * 0.5)        # belly shade
    colour[body] = body_col[body]
    sparkle = body & (speck > 0.93) & (np.abs(zs) >= 3)
    colour[sparkle] = (0.70, 0.95, 1.0)
    emissive[sparkle] = 0.35

    # Eyes (both sides): black with a thin blue ring and a glint.
    for side in (-1, 1):
        d2 = (xs - 23) ** 2 + (ys - 2) ** 2
        surf = body & (np.sign(zs) == side) & (np.abs(zs) >= 3)
        colour[surf & (d2 <= 9) & (d2 > 5)] = (0.15, 0.45, 0.85)
        colour[surf & (d2 <= 5)] = (0.01, 0.01, 0.02)
        glint = surf & (xs == 24) & (ys == 3)
        colour[glint] = (1.0, 1.0, 1.0)
        emissive[glint] = 0.6
    mouth = body & (xs >= 29) & (np.abs(ys + 1) <= 1) & (np.abs(zs) <= 2)
    colour[mouth] = (0.02, 0.04, 0.14)

    # ---- the halfmoon fan: dorsal + caudal + anal, all around a point inside the body ----
    cx, cy = 3.0, 0.0
    dx, dy = xs - cx, ys - cy
    r = np.hypot(dx, dy)
    phi = np.degrees(np.arctan2(dy, dx)) % 360          # 90 = up, 180 = straight back, 270 = down
    rad = np.radians(phi)
    # Outline: biggest straight back, the anal side droops lower, soft scalloped edge,
    # and ragged rays hanging off the bottom like the photo.
    R = 36 + 14 * np.exp(-((phi - 182) / 48) ** 2) + 4 * _smooth(200, 250, phi)
    R = R + 1.6 * np.sin(rad * 23) + 1.2 * _noise3(shape, 11, 0.5)
    ragged = (phi > 215) & (phi < 285) & ((np.sin(rad * 61) + 0.6 * _noise3(shape, 5, 0.8)) > 0.55)
    R = np.where(ragged, R + 5, R)
    fan = (phi > 96) & (phi < 282) & (r <= R) & ~body
    # Body radius along each direction, so colour runs base -> tip along the fin.
    body_r = np.zeros(360)
    bz = body[:, :, -Z0]
    np.maximum.at(body_r, phi[:, :, -Z0][bz].astype(int), r[:, :, -Z0][bz])
    body_r = np.maximum(body_r, np.roll(body_r, 1))
    body_r = np.maximum(body_r, np.roll(body_r, -1))
    br = body_r[phi.astype(int)]
    t = np.clip((r - br) / np.maximum(R - br, 1), 0, 1)

    # Thin sheet with soft ruffled folds that grow towards the edge.
    fold = 3.0 * t ** 1.3 * np.sin(rad * 9 + 0.7) + 0.6 * t * np.sin(rad * 23)
    thick = np.where(t < 0.12, 1.25, 0.75)
    fan &= np.abs(zs - fold) <= thick

    # Colour: deep red webbing with bright red rays; blue at the base that streaks out
    # along the rays of the dorsal and anal fins.
    ray = 0.5 + 0.5 * np.cos(rad * 64 + 0.3 * np.sin(r * 0.25))
    c = _mix(RED_DEEP, RED, ray ** 1.2 * 0.8 + 0.3 * t)
    c = _mix(c, RED_BRIGHT, (ray > 0.85) * _smooth(0.45, 0.95, t) * 0.45)
    side_fin = (phi < 150) | (phi > 214)
    streak = (ray > 0.62) & (speck > 0.25)
    blue_amt = np.maximum(_smooth(0.30, 0.02, t) * np.where(side_fin, 1.0, 0.6),
                          side_fin * streak * _smooth(0.62, 0.2, t))
    blue_amt = _smooth(0.35, 0.65, blue_amt + 0.15 * (speck - 0.5))   # crisp streaks, not purple
    c = _mix(c, _mix(FIN_BLUE, BLUE_BRIGHT, ray * 0.4), blue_amt)
    colour[fan] = c[fan]
    alpha[fan] = (0.95 - 0.22 * t ** 1.5)[fan]
    emissive[fan] = (0.12 * ray + 0.45 * _smooth(0.85, 1.0, t) * ray)[fan]
    fin[fan] = 1.0

    # ---- ventral fins: two long red streamers under the gills ----
    vent = np.zeros(shape, bool)
    vt = np.zeros(shape)
    for side in (-1, 1):
        for i in range(30):
            s = i / 29
            px = round(15 - 11 * s)
            py = round(-7 - 25 * s)
            w = 1 if s < 0.7 else 0
            m = (np.abs(xs - px) <= w) & (np.abs(ys - py) <= 1) & (zs == side * 3)
            vent |= m
            vt[m] = s
    vent &= ~body
    vc = _mix(FIN_BLUE, RED, _smooth(0.0, 0.3, vt))
    vc = _mix(vc, RED_BRIGHT, _smooth(0.7, 1.0, vt))
    colour[vent] = vc[vent]
    alpha[vent] = 0.9
    emissive[vent] = (0.3 * vt)[vent]
    fin[vent] = 1.0

    # ---- pectoral fins: small clear blue fans behind the gills ----
    for side in (-1, 1):
        pc = ((xs - 13) ** 2 * 0.6 + (ys + 4) ** 2 * 1.8 <= 14) & (xs <= 14) & (zs == side * 7) & ~body
        colour[pc] = (0.45, 0.75, 1.0)
        alpha[pc] = 0.35
        fin[pc] = 1.0

    # Undulation weight: head stiff, tail loose.
    wave = np.clip((10 - xs) / 54.0, 0, 1) ** 1.35

    filled_fins = (fin > 0) & ~body
    origin = (X0, Y0, Z0)
    opaque = grid_to_rows(colour, None, body, origin, 1.0, wave, fin, emissive)
    fins = grid_to_rows(colour, alpha, filled_fins, origin, 1.0, wave, fin, emissive)
    fins[:, 11] = np.maximum(fins[:, 11], 0.85)     # thin fins shouldn't look dirty
    return opaque, fins


# ---------------------------------------------------------------------------
# Diorama
# ---------------------------------------------------------------------------
def build_gravel(size: float = 6.0) -> np.ndarray:
    """Layered substrate: dark sand base, mixed pebbles on top, a few raised stones."""
    nx, nz, ny = int(TANK_W / size) + 2, int((FRONT_Z - BACK_Z) / size), 14
    rng = np.random.default_rng(42)
    h = 10 + np.round(1.2 * _noise3((nx, 1, nz), 8, 0.35)[:, 0, :] + rng.uniform(-0.6, 0.6, (nx, nz))).astype(int)
    h += (rng.random((nx, nz)) < 0.05).astype(int)          # scattered taller pebbles
    yy = np.arange(ny)[None, :, None]
    filled = yy < h[:, None, :]
    pebbles = np.array([(0.66, 0.58, 0.47), (0.52, 0.46, 0.38), (0.78, 0.72, 0.62),
                        (0.40, 0.36, 0.33), (0.86, 0.83, 0.76), (0.55, 0.40, 0.30)])
    colour = pebbles[rng.integers(0, len(pebbles), (nx, ny, nz))]
    depth_from_top = h[:, None, :] - 1 - yy
    sand = _mix((0.33, 0.27, 0.20), (0.48, 0.40, 0.30), rng.random((nx, ny, nz)))
    colour = np.where((depth_from_top >= 2)[..., None], sand, colour)          # lower layer: sand
    colour = np.where((depth_from_top >= 6)[..., None], sand * 0.7, colour)    # deep: darker
    colour *= (0.9 + 0.2 * rng.random((nx, ny, nz)))[..., None]
    top_y = FLOOR_Y - 10 * size + size / 2
    rows = grid_to_rows(colour, None, filled, (-size, top_y, BACK_Z + size / 2), size)
    return rows


def _decor_from_grid(grid, palette, base, size, sway_fn=None):
    """Turn a voxel/models.py grid (palette indices) into rows standing at base (x, y, z)."""
    filled = grid > 0
    colour = palette[grid].astype(float) / 255.0
    rng = np.random.default_rng(int(base[0]))
    colour *= (0.92 + 0.16 * rng.random(grid.shape))[..., None]
    sx, _, sz = grid.shape
    origin = (base[0] - sx * size / 2 + size / 2, base[1] + size / 2, base[2] - sz * size / 2 + size / 2)
    sway = sway_fn(grid.shape) if sway_fn else None
    return grid_to_rows(colour, None, filled, origin, size, wave=sway)


def build_plants(x: float, z: float, seed: int = 1, size: float = 3.0) -> np.ndarray:
    """A cluster of swaying stem plants with alternating leaves (micro-voxel)."""
    nx, ny, nz = 44, 70, 24
    grid = np.zeros((nx, ny, nz), bool)
    colour = np.zeros((nx, ny, nz, 3))
    rng = np.random.default_rng(seed)
    for s in range(7):
        sx, sz = rng.integers(8, nx - 8), rng.integers(5, nz - 5)
        height = rng.integers(32, ny - 2)
        bend = rng.uniform(-0.12, 0.12)
        for y in range(height):
            cx = int(round(sx + bend * y + math.sin(y * 0.15 + s) * 1.5))
            t = y / height
            stem_c = _mix((0.10, 0.32, 0.12), (0.30, 0.68, 0.25), np.array(t))
            grid[cx, y, sz] = True
            colour[cx, y, sz] = stem_c
            if y % 5 == 2 and y > 3:                         # leaf pair
                for side in (-1, 1):
                    length = rng.integers(5, 9)
                    for k in range(1, length):
                        lx = cx + side * k
                        ly = y + int(k * 0.5)
                        lz = sz + int(round(math.sin(k * 0.6 + s) * 1.2))
                        if 0 <= lx < nx and ly < ny and 0 <= lz < nz:
                            grid[lx, ly, lz] = True
                            leaf_t = min(1.0, t + 0.15)
                            colour[lx, ly, lz] = _mix((0.16, 0.45, 0.16), (0.48, 0.86, 0.36), np.array(leaf_t))
                            if k < length - 2 and ly + 1 < ny:
                                grid[lx, ly + 1, lz] = True
                                colour[lx, ly + 1, lz] = colour[lx, ly, lz] * 0.9
    sway = np.broadcast_to((np.arange(ny) / ny)[None, :, None] ** 1.5, grid.shape)
    origin = (x - nx * size / 2, FLOOR_Y - size, z - nz * size / 2)
    return grid_to_rows(colour, None, grid, origin, size, wave=sway)


def build_driftwood(x: float, z: float, size: float = 3.0) -> np.ndarray:
    """Sculpted branching driftwood with bark grain."""
    nx, ny, nz = 80, 46, 28
    grid = np.zeros((nx, ny, nz), bool)
    xs, ys, zs = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")

    def capsule(p0, p1, r0, r1):
        p0, p1 = np.array(p0, float), np.array(p1, float)
        d = p1 - p0
        t = np.clip(((xs - p0[0]) * d[0] + (ys - p0[1]) * d[1] + (zs - p0[2]) * d[2]) / (d @ d), 0, 1)
        px, py, pz = p0[0] + d[0] * t, p0[1] + d[1] * t, p0[2] + d[2] * t
        r = r0 + (r1 - r0) * t
        return (xs - px) ** 2 + (ys - py) ** 2 + (zs - pz) ** 2 <= r ** 2

    grid |= capsule((2, 3, 14), (76, 5, 12), 4.5, 3.0)       # trunk lying on the gravel
    grid |= capsule((34, 5, 13), (52, 38, 10), 3.6, 1.6)     # main upright branch
    grid |= capsule((47, 28, 11), (62, 43, 15), 2.2, 1.0)
    grid |= capsule((14, 5, 14), (6, 22, 18), 2.6, 1.0)
    grid |= capsule((60, 5, 12), (72, 16, 6), 2.4, 1.0)
    grain = np.sin(xs * 0.35 + ys * 0.9 + zs * 0.25) * 0.5 + 0.5
    colour = _mix((0.30, 0.19, 0.11), (0.52, 0.36, 0.22), grain * 0.8 + 0.2 * _noise3(grid.shape, 5))
    origin = (x - nx * size / 2, FLOOR_Y - 2 * size, z - nz * size / 2)
    return grid_to_rows(colour, None, grid, origin, size)


def build_murk(count: int = 500) -> np.ndarray:
    """Floating gunk particles; main.py shows more of them the dirtier the water."""
    rng = np.random.default_rng(13)
    rows = np.zeros((count, ROW), np.float32)
    rows[:, 0] = rng.uniform(0, TANK_W, count)
    rows[:, 1] = rng.uniform(FLOOR_Y + 10, SURFACE_Y - 10, count)
    rows[:, 2] = rng.uniform(BACK_Z + 10, FRONT_Z - 20, count)
    rows[:, 3] = rng.uniform(1.5, 4.0, count)
    rows[:, 4:7] = _mix((0.22, 0.30, 0.10), (0.38, 0.42, 0.18), rng.random(count))
    rows[:, 7] = 1.0
    rows[:, 8] = 0.25                  # gentle drift via the sway path in the shader
    rows[:, 11] = 1.0
    return rows


def build_decor(name: str, x: float, z: float) -> np.ndarray:
    """All unlockable decor. New items: add a builder here (and in core/state.py DECOR_UNLOCKS)."""
    from voxel import models as vm
    if name == "plant":
        return np.concatenate([build_plants(x, z, 1), build_plants(x + 60, z - 60, 2)])
    if name == "driftwood":
        return build_driftwood(x, z)
    builders = {"rock": vm.build_rock, "moss_ball": vm.build_moss_ball, "castle": vm.build_castle}
    if name in builders:
        grid, pal = builders[name]()
        return _decor_from_grid(grid, pal, (x, FLOOR_Y - 3, z), 4.0)
    return np.zeros((0, ROW), np.float32)
