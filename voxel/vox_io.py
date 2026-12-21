"""
voxel/vox_io.py
---------------
Tiny reader/writer for MagicaVoxel .vox files (spec: github.com/ephtracy/voxel-model).

Inside the tank, a model is a numpy array `grid[x, y, z]` of palette indices
(0 = empty) plus a palette array `(256, 3)` of RGB colors, where:
    x = left -> right (Finley's head points to +x)
    y = bottom -> top
    z = back -> front (toward the viewer)

MagicaVoxel uses z as "up", so we swap y and z when reading/writing.
Only the first model in a file is used; extra chunks (materials, scene graph) are skipped.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np


def _fallback_palette() -> np.ndarray:
    """Used only if a file has no palette chunk: a simple rainbow-ish ramp."""
    import colorsys
    pal = np.zeros((256, 3), np.uint8)
    for i in range(1, 256):
        r, g, b = colorsys.hsv_to_rgb((i % 32) / 32, 0.6, 0.35 + 0.65 * (i // 32) / 7)
        pal[i] = (int(r * 255), int(g * 255), int(b * 255))
    return pal


def load_vox(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Return (grid[x, y, z] uint8, palette[256, 3] uint8)."""
    data = Path(path).read_bytes()
    if data[:4] != b"VOX ":
        raise ValueError(f"{path} is not a MagicaVoxel .vox file")
    pos = 8                       # skip "VOX " + version
    size = voxels = palette = None
    while pos + 12 <= len(data):
        cid, content_len, children_len = struct.unpack_from("<4sii", data, pos)
        pos += 12
        if cid == b"MAIN":
            continue              # children follow directly
        content = data[pos:pos + content_len]
        if cid == b"SIZE" and size is None:
            size = struct.unpack_from("<iii", content)
        elif cid == b"XYZI" and voxels is None:
            n = struct.unpack_from("<i", content)[0]
            voxels = np.frombuffer(content, np.uint8, n * 4, 4).reshape(n, 4)
        elif cid == b"RGBA":
            rgba = np.frombuffer(content, np.uint8, 256 * 4).reshape(256, 4)
            palette = np.zeros((256, 3), np.uint8)
            palette[1:] = rgba[:255, :3]      # file entry k is color index k+1
        pos += content_len + children_len
    if size is None or voxels is None:
        raise ValueError(f"{path} contains no voxel model")

    sx, sy, sz = size
    grid = np.zeros((sx, sz, sy), np.uint8)                     # our (x, y=up, z=depth)
    vx, vy, vz, ci = (voxels[:, i].astype(int) for i in range(4))
    grid[vx, vz, sy - 1 - vy] = ci                               # vox +y is "away" -> our -z
    return grid, (palette if palette is not None else _fallback_palette())


def save_vox(path: str | Path, grid: np.ndarray, palette: np.ndarray) -> None:
    """Write grid[x, y, z] + palette to a .vox file MagicaVoxel/Goxel can open."""
    sx, sy, sz = grid.shape
    xs, ys, zs = np.nonzero(grid)
    vox_xyzi = np.stack([xs, sz - 1 - zs, ys, grid[xs, ys, zs]], axis=1).astype(np.uint8)

    def chunk(cid: bytes, content: bytes, children: bytes = b"") -> bytes:
        return struct.pack("<4sii", cid, len(content), len(children)) + content + children

    rgba = np.zeros((256, 4), np.uint8)
    rgba[:255, :3] = palette[1:256]
    rgba[:, 3] = 255
    children = (chunk(b"SIZE", struct.pack("<iii", sx, sz, sy))
                + chunk(b"XYZI", struct.pack("<i", len(vox_xyzi)) + vox_xyzi.tobytes())
                + chunk(b"RGBA", rgba.tobytes()))
    Path(path).write_bytes(b"VOX " + struct.pack("<i", 150) + chunk(b"MAIN", b"", children))
