"""
voxel/
------
Voxel-art graphics for the tank (the default look; run with --style classic for the
original flat drawing).

  vox_io.py    read/write MagicaVoxel .vox files (the standard format of modern voxel games)
  models.py    builds the starter models (Finley, decor, pellet, gravel) as .vox files
  renderer.py  turns a voxel model into a shaded sprite: lighting, ambient occlusion, 3/4 camera
  art.py       pre-renders every sprite the tank needs (turn angles x tail-wave frames)

The models live in assets/voxels/*.vox. Open them in the free editors MagicaVoxel
(https://ephtracy.github.io) or Goxel (https://github.com/guillaumechereau/goxel, open source),
repaint or reshape them, save, and restart the tank.
"""
