"""
voxel/art.py
------------
Pre-renders every voxel sprite the tank needs, once, at startup:

  Finley   13 turn angles (0 = facing right, 90 = facing you, 180 = facing left)
           x 8 tail-wave frames
  decor    each unlocked item (the plant gets 4 sway frames)
  pellet, gravel floor

Where the sprites come from, in order of preference:
  1. A sprite sheet in assets/sprites/<name>_sheet.png + .json, e.g. the
     path-traced ones made with Froxel by tools/froxel_sprites.py.
  2. Otherwise the built-in renderer (voxel/renderer.py) draws them from
     assets/voxels/<name>.vox. No extra software needed.

Edit a .vox file (MagicaVoxel / Goxel / Froxel), delete the matching
assets/sprites/<name>_sheet.* if there is one, and restart to see your change.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pygame

from voxel.models import (FISH_BODY_CENTRE, FISH_BODY_RADII, FISH_TAIL_START, VOXEL_DIR,
                          ensure_models)
from voxel.renderer import render
from voxel.vox_io import load_vox

from core.paths import APP_ROOT  # noqa: E402

SPRITE_DIR = APP_ROOT / "assets" / "sprites"

PITCH = 20               # camera looks slightly down, the classic voxel "diorama" angle
FISH_PX = 4              # screen pixels per voxel
DECOR_PX = 5
FISH_YAWS = list(range(0, 181, 15))
FISH_FRAMES = 8
PLANT_FRAMES = 4


# ---------------------------------------------------------------------------
# Animation by deforming the voxel grid (keeps everything perfectly blocky)
# ---------------------------------------------------------------------------
def _shifted(grid: np.ndarray, shift_fn, pad: int = 3) -> np.ndarray:
    """Move each voxel by shift_fn(x, y, z) -> (dx, dy, dz) into a padded grid."""
    out = np.zeros(tuple(s + 2 * pad for s in grid.shape), np.uint8)
    xs, ys, zs = np.nonzero(grid)
    dx, dy, dz = shift_fn(xs, ys, zs)
    out[xs + dx + pad, ys + dy + pad, zs + dz + pad] = grid[xs, ys, zs]
    return out


def fish_frame(grid: np.ndarray, frame: int) -> np.ndarray:
    """Tail and fins ripple in a travelling wave; pectoral fins flap."""
    phase = 2 * math.pi * frame / FISH_FRAMES
    cx, cy, cz = FISH_BODY_CENTRE
    ry = FISH_BODY_RADII[1]

    def shift(xs, ys, zs):
        tail_w = np.clip((FISH_TAIL_START - xs) / FISH_TAIL_START, 0, 1)
        wave = np.sin(phase - xs * 0.35)
        dy = np.rint(2.6 * tail_w ** 1.3 * wave).astype(int)
        dz = np.rint(1.4 * tail_w * np.sin(phase - xs * 0.35 + 1.2)).astype(int)
        # Dorsal / anal fins sway front-to-back the further they are from the body.
        fin_w = np.clip((np.abs(ys - cy) - ry - 1) / 6, 0, 1) * (xs >= FISH_TAIL_START)
        dx = np.rint(1.3 * fin_w * np.sin(phase * 1 + np.abs(ys - cy) * 0.5)).astype(int)
        # Pectoral fins (the paddles sticking out sideways) flap up and down.
        pect = (np.abs(zs - cz) >= 5) & (xs >= 31) & (xs <= 36)
        dy = dy + np.where(pect, np.rint(np.sin(phase * 2)).astype(int), 0)
        return dx, dy, dz

    return _shifted(grid, shift)


def plant_frame(grid: np.ndarray, frame: int) -> np.ndarray:
    phase = 2 * math.pi * frame / PLANT_FRAMES
    h = grid.shape[1]

    def shift(xs, ys, zs):
        dx = np.rint(2.2 * (ys / h) ** 1.5 * np.sin(phase + xs * 0.4)).astype(int)
        return dx, np.zeros_like(ys), np.zeros_like(zs)

    return _shifted(grid, shift)


# ---------------------------------------------------------------------------
# Sprite sheets (pre-rendered, e.g. path-traced with Froxel)
# ---------------------------------------------------------------------------
def load_sheet(name: str):
    """Return {(yaw, frame): (surface, anchor)} from assets/sprites/<name>_sheet.*, or None."""
    png, meta = SPRITE_DIR / f"{name}_sheet.png", SPRITE_DIR / f"{name}_sheet.json"
    if not (png.exists() and meta.exists()):
        return None
    vox = VOXEL_DIR / f"{name}.vox"
    if vox.exists() and vox.stat().st_mtime > png.stat().st_mtime + 1:
        print(f"[voxel] {vox.name} was edited after {png.name}; drawing it with the built-in renderer "
              f"(run tools/froxel_sprites.py {name} to path-trace it again)")
        return None
    try:
        sheet = pygame.image.load(str(png))
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()
        cells = {}
        for c in json.loads(meta.read_text())["cells"]:
            sub = sheet.subsurface(pygame.Rect(c["x"], c["y"], c["w"], c["h"])).copy()
            cells[(c["yaw"], c["frame"])] = (sub, (c["ax"], c["ay"]))
        print(f"[voxel] using sprite sheet {png.name} ({len(cells)} frames)")
        return cells
    except Exception as exc:
        print(f"[voxel] ignoring broken sheet {png.name}: {exc}")
        return None


# ---------------------------------------------------------------------------
class VoxelArt:
    def __init__(self, progress=None):
        """progress(fraction, label) is called while rendering (for a loading screen)."""
        ensure_models()
        self.progress = progress or (lambda f, label: None)
        self.fish = load_sheet("fish") or self._render_fish()
        self.fish_yaws = sorted({yaw for yaw, _ in self.fish})
        self.fish_frames = 1 + max(f for _, f in self.fish)
        self.decor: dict[str, list] = {}
        self._decor_names = ["plant", "rock", "moss_ball", "castle", "driftwood"]
        for i, name in enumerate(self._decor_names):
            self.progress(0.85 + 0.1 * i / len(self._decor_names), f"Placing {name.replace('_', ' ')}")
            self.decor[name] = self._load_decor(name)
        grid, pal = load_vox(VOXEL_DIR / "pellet.vox")
        self.pellet = render(grid, pal, 30, PITCH, 3)
        grid, pal = load_vox(VOXEL_DIR / "gravel.vox")
        self.gravel = render(grid, pal, 0, 28, 6, anchor=(0, grid.shape[1] - 1, 0), jitter=0.12)
        self.progress(1.0, "Done")

    def _render_fish(self):
        grid, pal = load_vox(VOXEL_DIR / "fish.vox")
        anchor = tuple(c + 3 for c in FISH_BODY_CENTRE)          # +3 = padding added by _shifted
        sprites = {}
        total = FISH_FRAMES * len(FISH_YAWS)
        for f in range(FISH_FRAMES):
            g = fish_frame(grid, f)
            for yaw in FISH_YAWS:
                sprites[(yaw, f)] = render(g, pal, yaw, PITCH, FISH_PX, anchor=anchor, seed=7)
                self.progress(0.85 * len(sprites) / total, "Sculpting Finley")
        return sprites

    def _load_decor(self, name):
        sheet = load_sheet(name)
        if sheet:
            return [sheet[k] for k in sorted(sheet)]
        grid, pal = load_vox(VOXEL_DIR / f"{name}.vox")
        # Anchor = bottom-centre-front of the model, so it sits on the gravel.
        anchor = (grid.shape[0] / 2, 0, grid.shape[2] / 2)
        if name == "plant":
            a = (anchor[0] + 3, 3, anchor[2] + 3)
            return [render(plant_frame(grid, f), pal, 0, PITCH, DECOR_PX, anchor=a) for f in range(PLANT_FRAMES)]
        return [render(grid, pal, 0, PITCH, DECOR_PX, anchor=anchor)]

    # ---- lookups used by main.py every frame -------------------------------------
    def fish_sprite(self, facing: float, anim_t: float):
        """facing: 1 right .. 0 toward you .. -1 left.  anim_t: Fish.t animation clock."""
        yaw = math.degrees(math.acos(max(-1.0, min(1.0, facing))))
        yaw = min(self.fish_yaws, key=lambda y: abs(y - yaw))
        frame = int(anim_t * 4 / (2 * math.pi) * self.fish_frames) % self.fish_frames
        return self.fish[(yaw, frame)]

    def decor_sprite(self, name: str, t: float):
        frames = self.decor.get(name)
        if not frames:
            return None
        return frames[int(t * 2.5) % len(frames)]
