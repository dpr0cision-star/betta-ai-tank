"""
tools/froxel_sprites.py
-----------------------
Re-render Finley and the decor with Froxel's path tracer (soft shadows, bounce light)
and save them as sprite sheets the tank uses automatically.

The zip already ships these sheets. Run this after you edit a .vox model if you
want your edit to get the fancy path-traced look too (otherwise the tank's
built-in renderer draws your edited model, which also works fine).

    1. Install Froxel (free): https://github.com/theromis/Froxel#install
    2. python tools/froxel_sprites.py                  (all models, ~3 minutes)
       python tools/froxel_sprites.py fish castle      (just some)
       python tools/froxel_sprites.py --froxel "C:\\path\\to\\froxel.exe"   (if it isn't found)

How it works: for every angle and animation frame the tank needs, it asks
`froxel run render` for a path-traced image plus an albedo pass (used as the
transparency mask), then lines each image up with the built-in renderer's sprite
so Finley sits exactly where the game expects him.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from voxel import art as A  # noqa: E402
from voxel.models import VOXEL_DIR, ensure_models  # noqa: E402
from voxel.renderer import render  # noqa: E402
from voxel.vox_io import load_vox, save_vox  # noqa: E402

SUPERSAMPLE = 1        # 1 = crisp voxel edges; 2 = trace bigger and scale down (softer)


def find_froxel(given: str | None) -> str:
    candidates = [given] if given else []
    candidates += [shutil.which("froxel"),
                   "/Applications/Froxel.app/Contents/MacOS/froxel",
                   os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\froxel.exe")]
    for c in candidates:
        if c and Path(c).exists():
            return c
    sys.exit("Froxel not found. Install it (https://github.com/theromis/Froxel#install) "
             "or pass --froxel PATH_TO_FROXEL.")


def mask_bbox(alpha):
    """alpha is a pygame surfarray-style array indexed [x, y]."""
    import numpy as np
    xs, ys = np.nonzero(alpha)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def froxel_sprite(froxel, grid, palette, yaw, pitch, px, anchor, samples, tmp: Path, jitter=0.06):
    """Path-trace one view and align it to the built-in sprite. Returns (surface, anchor_xy)."""
    import numpy as np

    ours, (ax, ay) = render(grid, palette, yaw, pitch, px, anchor=anchor, jitter=jitter)
    our_alpha = pygame.surfarray.array_alpha(ours)
    ox0, oy0, ox1, oy1 = mask_bbox(our_alpha > 0)

    vox, img, alb = tmp / "m.vox", tmp / "img.png", tmp / "alb.png"
    save_vox(vox, grid, palette)
    cmd = [froxel, "run", "render", "--input", str(vox), "--path", str(img), "--albedoPath", str(alb),
           "--width", str((ox1 - ox0) * SUPERSAMPLE + 8), "--height", str((oy1 - oy0) * SUPERSAMPLE + 8),
           "--samples", str(samples), "--yaw", str(yaw - 90), "--pitch", str(pitch),
           "--orthographic", "true", "--margin", "0.01", "--background", "#000000",
           # The sun turns with the camera (upper-left-front, like the built-in renderer),
           # so Finley isn't brighter facing one way than the other.
           "--sunAzimuth", str((yaw - 90 + 360 + 35) % 360), "--sunElevation", "50",
           "--sunIntensity", "1.7", "--sunDisc", "4"]
    subprocess.run(cmd, check=True, capture_output=True)

    colour = pygame.image.load(str(img))
    albedo = pygame.surfarray.array3d(pygame.image.load(str(alb)))
    mask = albedo.max(axis=2) > 6
    fx0, fy0, fx1, fy1 = mask_bbox(mask)

    # Crop the traced image to the model, add alpha, scale it onto the built-in sprite's box.
    rgba = pygame.Surface(colour.get_size(), pygame.SRCALPHA)
    rgba.blit(colour, (0, 0))
    pygame.surfarray.pixels_alpha(rgba)[:] = np.where(mask, 255, 0).astype(np.uint8)
    crop = rgba.subsurface((fx0, fy0, fx1 - fx0, fy1 - fy0)).copy()
    crop = pygame.transform.smoothscale(crop, (ox1 - ox0, oy1 - oy0))
    return crop, (ax - ox0, ay - oy0)


def write_sheet(name, cells):
    """cells: {(yaw, frame): (surface, anchor)} -> assets/sprites/<name>_sheet.png/.json"""
    A.SPRITE_DIR.mkdir(parents=True, exist_ok=True)
    width = sum(s.get_width() for s, _ in cells.values())
    height = max(s.get_height() for s, _ in cells.values())
    sheet = pygame.Surface((width, height), pygame.SRCALPHA)
    meta, x = [], 0
    for (yaw, frame), (surf, (ax, ay)) in sorted(cells.items()):
        sheet.blit(surf, (x, 0))
        meta.append({"yaw": yaw, "frame": frame, "x": x, "y": 0, "w": surf.get_width(),
                     "h": surf.get_height(), "ax": round(ax, 2), "ay": round(ay, 2)})
        x += surf.get_width()
    pygame.image.save(sheet, str(A.SPRITE_DIR / f"{name}_sheet.png"))
    (A.SPRITE_DIR / f"{name}_sheet.json").write_text(json.dumps({"source": f"{name}.vox", "cells": meta}, indent=1))
    print(f"  wrote assets/sprites/{name}_sheet.png ({len(cells)} sprites)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="*", default=["fish", "plant", "rock", "moss_ball", "castle", "driftwood"])
    ap.add_argument("--froxel", help="path to the froxel executable")
    ap.add_argument("--samples", type=int, default=96, help="path-tracing samples per pixel (more = cleaner, slower)")
    args = ap.parse_args()

    froxel = find_froxel(args.froxel)
    pygame.init()
    ensure_models()
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name in args.models:
            grid, pal = load_vox(VOXEL_DIR / f"{name}.vox")
            cells = {}
            if name == "fish":
                anchor = tuple(c + 3 for c in A.FISH_BODY_CENTRE)
                for f in range(A.FISH_FRAMES):
                    g = A.fish_frame(grid, f)
                    for yaw in A.FISH_YAWS:
                        cells[(yaw, f)] = froxel_sprite(froxel, g, pal, yaw, A.PITCH, A.FISH_PX, anchor,
                                                        args.samples, tmp)
                    print(f"  fish frame {f + 1}/{A.FISH_FRAMES}")
            elif name == "plant":
                a = (grid.shape[0] / 2 + 3, 3, grid.shape[2] / 2 + 3)
                for f in range(A.PLANT_FRAMES):
                    cells[(0, f)] = froxel_sprite(froxel, A.plant_frame(grid, f), pal, 0, A.PITCH, A.DECOR_PX, a,
                                                  args.samples, tmp)
            else:
                a = (grid.shape[0] / 2, 0, grid.shape[2] / 2)
                cells[(0, 0)] = froxel_sprite(froxel, grid, pal, 0, A.PITCH, A.DECOR_PX, a, args.samples, tmp)
            write_sheet(name, cells)
    print("Done. Restart the tank to see the new sprites.")


if __name__ == "__main__":
    main()
