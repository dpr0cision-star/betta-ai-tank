"""
voxel/renderer.py
-----------------
Turns a voxel grid into a crisp, shaded sprite in the style of modern voxel games:

  * orthographic 3/4 camera (slight downward pitch so you see the tops of things)
  * any yaw angle, so Finley can really turn around in 3D
  * per-face directional lighting + ambient occlusion in the corners
  * tiny per-voxel colour jitter so flat areas don't look plastic

It uses numpy for the maths and pygame.draw.polygon for the faces (painter's
algorithm: far faces first). Rendering happens once at startup in art.py, never
per frame, so it can afford to be simple.
"""

from __future__ import annotations

import math

import numpy as np
import pygame

# Light direction in *camera* space (x right, y up, z toward viewer): upper-left-front.
LIGHT = np.array([-0.45, 0.8, 0.55])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
AMBIENT = 0.48
AO_STRENGTH = 0.13          # darkening per occupied neighbour around a face

# The 6 face directions, and two tangent axes for each (to build the square's corners).
_DIRS = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])
_TANGENTS = {
    0: ([0, 1, 0], [0, 0, 1]), 1: ([0, 1, 0], [0, 0, 1]),
    2: ([1, 0, 0], [0, 0, 1]), 3: ([1, 0, 0], [0, 0, 1]),
    4: ([1, 0, 0], [0, 1, 0]), 5: ([1, 0, 0], [0, 1, 0]),
}
_CORNER_SIGNS = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])


def rotation(yaw_deg: float, pitch_deg: float) -> np.ndarray:
    """yaw 0 = model +x points right; yaw 90 = +x points at the viewer; 180 = left."""
    a, p = math.radians(yaw_deg), math.radians(pitch_deg)
    ry = np.array([[math.cos(a), 0, -math.sin(a)],
                   [0, 1, 0],
                   [math.sin(a), 0, math.cos(a)]])
    rx = np.array([[1, 0, 0],
                   [0, math.cos(p), -math.sin(p)],
                   [0, math.sin(p), math.cos(p)]])
    return rx @ ry


def render(grid: np.ndarray, palette: np.ndarray, yaw: float = 0.0, pitch: float = 20.0,
           px: float = 4.0, anchor=None, jitter: float = 0.06, seed: int = 1):
    """Render grid[x, y, z] (palette indices, 0 = empty).

    Returns (surface, anchor_xy): anchor_xy is where the model point `anchor`
    (default: grid centre) landed on the surface, so callers can position sprites
    consistently across angles and animation frames.
    """
    filled = grid > 0
    if not filled.any():
        return pygame.Surface((1, 1), pygame.SRCALPHA), (0, 0)
    centre = np.array(grid.shape, float) / 2 if anchor is None else np.array(anchor, float) + 0.5
    rot = rotation(yaw, pitch)
    padded = np.pad(filled, 2)
    rng = np.random.default_rng(seed)
    vox_jitter = 1 + rng.uniform(-jitter, jitter, grid.shape)

    polys, depths, colours = [], [], []
    for d, n in enumerate(_DIRS):
        n_cam = rot @ n
        if n_cam[2] <= 1e-6:
            continue                                   # faces pointing away from camera
        neighbour = padded[2 + n[0]:padded.shape[0] - 2 + n[0],
                           2 + n[1]:padded.shape[1] - 2 + n[1],
                           2 + n[2]:padded.shape[2] - 2 + n[2]]
        exposed = filled & ~neighbour
        xyz = np.argwhere(exposed)
        if not len(xyz):
            continue

        # Ambient occlusion: count filled cells around the face in the outward layer.
        t1, t2 = (np.array(t) for t in _TANGENTS[d])
        ao_count = np.zeros(len(xyz))
        for off in (t1, -t1, t2, -t2, t1 + t2, t1 - t2, -t1 + t2, -t1 - t2):
            q = xyz + n + off + 2
            weight = 1.0 if np.abs(off).sum() == 1 else 0.5
            ao_count += padded[q[:, 0], q[:, 1], q[:, 2]] * weight
        ao = np.clip(1 - AO_STRENGTH * ao_count, 0.45, 1)

        light = AMBIENT + (1 - AMBIENT) * max(0.0, float(n_cam @ LIGHT))
        base = palette[grid[exposed]].astype(float)
        shade = (light * ao * vox_jitter[exposed])[:, None]
        colours.append(np.clip(base * shade, 0, 255).astype(np.uint8))

        face_centres = xyz + 0.5 + n * 0.5 - centre
        corners = (face_centres[:, None, :]
                   + 0.5 * _CORNER_SIGNS[None, :, 0:1] * t1
                   + 0.5 * _CORNER_SIGNS[None, :, 1:2] * t2)          # (N, 4, 3)
        cam = corners @ rot.T
        polys.append(np.stack([cam[..., 0], -cam[..., 1]], axis=-1) * px)
        # Sort key: depth of the voxel centre, nudged by the face so a cube's own faces order correctly.
        vox_centre_depth = ((xyz + 0.5 - centre) @ rot.T)[:, 2]
        depths.append(vox_centre_depth + 0.01 * n_cam[2])

    polys = np.concatenate(polys)
    depths = np.concatenate(depths)
    colours = np.concatenate(colours)
    order = np.argsort(depths, kind="stable")                # far -> near

    lo = polys.reshape(-1, 2).min(axis=0) - 2
    hi = polys.reshape(-1, 2).max(axis=0) + 2
    surf = pygame.Surface((int(math.ceil(hi[0] - lo[0])), int(math.ceil(hi[1] - lo[1]))), pygame.SRCALPHA)
    polys = polys - lo
    draw = pygame.draw.polygon
    for i in order:
        pts = polys[i].tolist()
        col = colours[i].tolist()
        draw(surf, col, pts)
        draw(surf, col, pts, 1)                               # closes hairline gaps between faces
    return surf, (float(-lo[0]), float(-lo[1]))
