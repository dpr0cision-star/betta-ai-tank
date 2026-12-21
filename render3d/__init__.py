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


def current_gl_version():
    """(major, minor, renderer) of the OpenGL context that is current right now, or None.

    Asked straight from the system OpenGL library *before* ModernGL touches the context,
    because some ancient software drivers (e.g. Windows' "GDI Generic" OpenGL 1.1) crash
    ModernGL instead of raising an error.
    """
    import ctypes
    import ctypes.util
    import re
    import sys
    try:
        if sys.platform == "win32":
            lib = ctypes.windll.opengl32
        elif sys.platform == "darwin":
            lib = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
        else:
            lib = ctypes.CDLL(ctypes.util.find_library("GL") or "libGL.so.1")
        lib.glGetString.restype = ctypes.c_char_p
        lib.glGetString.argtypes = [ctypes.c_uint]
        version = (lib.glGetString(0x1F02) or b"").decode(errors="replace")    # GL_VERSION
        renderer = (lib.glGetString(0x1F01) or b"").decode(errors="replace")   # GL_RENDERER
        m = re.match(r"(\d+)\.(\d+)", version)
        return (int(m.group(1)), int(m.group(2)), renderer) if m else None
    except Exception:
        return None
