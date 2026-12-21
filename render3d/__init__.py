"""
render3d/
---------
Real-time micro-voxel renderer (the default look) built on ModernGL (OpenGL 3.3).

  meshes.py   builds the micro-voxel models as instance lists (thousands of tiny cubes)
  shaders.py  GLSL: instanced cubes with fish undulation + plant sway, soft spotlight
              shadows (PCF), rim light, Voronoi caustics, water fog, SSAO, bloom, glass, ACES
  engine.py   Renderer3D: owns the GPU buffers and runs the passes each frame

main.py keeps all game logic in 2D "canvas" coordinates (960x540). The renderer maps
that onto a 3D tank: canvas x -> world x, canvas y -> world height, and the fish swims
on the z = 0 plane, which the camera sees at exactly canvas scale. That's why the 2D HUD,
chat bar and speech bubble still line up perfectly when drawn on top.

If OpenGL 3.3 isn't available, main.py falls back to the sprite-based voxel look (voxel/).
"""
