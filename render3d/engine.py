"""
render3d/engine.py
------------------
Renderer3D: owns every GPU resource and draws one frame of the micro-voxel tank.

main.py calls:
    r = Renderer3D(ctx, decor_x)          # once, after creating an OpenGL window
    r.render(viewport, FrameState(...))   # every frame

Quality knobs (env vars):  BETTA_RENDER_SCALE (default 1.0, try 0.75 on weak GPUs),
BETTA_SHADOW_SIZE (default 2048), BETTA_SSAO=0 to switch ambient occlusion off.
"""

from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass, field

import moderngl
import numpy as np

from render3d import meshes as M
from render3d import shaders as S

W, H = 960, 540                    # canvas size the game logic uses
CAM_DIST = 900.0                   # camera distance from the z=0 plane
FOV_Y = 2 * math.degrees(math.atan((H / 2) / CAM_DIST))   # z=0 plane spans exactly the canvas
DECOR_Z = {"plant": -150, "castle": -170, "rock": -70, "moss_ball": -40, "driftwood": -110}

CLEAN_WATER, DIRTY_WATER = np.array([0.10, 0.34, 0.52]), np.array([0.24, 0.32, 0.10])
CLEAN_DEEP, DIRTY_DEEP = np.array([0.01, 0.05, 0.11]), np.array([0.05, 0.08, 0.02])


@dataclass
class FrameState:
    time: float
    fish_pos: tuple            # canvas coords
    fish_facing: float         # -1 .. 1 (see main.Fish)
    fish_vel: tuple
    fish_scale: float
    fish_phase: float          # accumulated undulation phase (speeds up when thinking/speaking)
    dirt: float                # 0 clean .. 1 filthy
    unlocked: list
    pellets: list = field(default_factory=list)     # [(x, y)]
    bubbles: list = field(default_factory=list)     # [(x, y, r, z)]
    ui_rgba: bytes = b""                            # 960x540 RGBA, bottom row first


# ---------------------------------------------------------------------------
# small matrix helpers (numpy row-major; uploaded transposed for GLSL)
# ---------------------------------------------------------------------------
def perspective(fovy_deg, aspect, near, far):
    f = 1 / math.tan(math.radians(fovy_deg) / 2)
    return np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0],
                     [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
                     [0, 0, -1, 0]], np.float32)


def look_at(eye, target, up):
    eye, target, up = (np.array(v, np.float32) for v in (eye, target, up))
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.identity(4, np.float32)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def translate(x, y, z):
    m = np.identity(4, np.float32)
    m[:3, 3] = (x, y, z)
    return m


def rot_y(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], np.float32)


def rot_z(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], np.float32)


def scale(k):
    return np.diag([k, k, k, 1]).astype(np.float32)


def mat_bytes(m):
    return np.ascontiguousarray(m.T, np.float32).tobytes()


def _cube():
    """36 vertices: position (-0.5..0.5) + normal."""
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]
    data = []
    for n, a, b in faces:
        n, a, b = np.array(n, float), np.array(a, float), np.array(b, float)
        c = n * 0.5
        quad = [c - a / 2 - b / 2, c + a / 2 - b / 2, c + a / 2 + b / 2, c - a / 2 + b / 2]
        for i in (0, 1, 2, 0, 2, 3):
            data.extend([*quad[i], *n])
    return np.array(data, np.float32)


# ---------------------------------------------------------------------------
class Renderer3D:
    MAX_DYNAMIC = 600

    def __init__(self, ctx: moderngl.Context, decor_x: dict):
        self.ctx = ctx
        self.render_scale = float(os.environ.get("BETTA_RENDER_SCALE", "1.0"))
        self.ssao_on = os.environ.get("BETTA_SSAO", "1") != "0"
        shadow_size = int(os.environ.get("BETTA_SHADOW_SIZE", "2048"))
        t0 = time.time()

        # Programs
        self.p_opaque = ctx.program(vertex_shader=S.CUBE_VS, fragment_shader=S.OPAQUE_FS)
        self.p_trans = ctx.program(vertex_shader=S.CUBE_VS, fragment_shader=S.TRANSLUCENT_FS)
        self.p_shadow = ctx.program(vertex_shader=S.CUBE_VS, fragment_shader=S.SHADOW_FS)
        self.p_surface = ctx.program(vertex_shader=S.SURFACE_VS, fragment_shader=S.SURFACE_FS)
        quad = lambda fs: ctx.program(vertex_shader=S.QUAD_VS, fragment_shader=fs)  # noqa: E731
        self.p_ssao, self.p_blur_ao = quad(S.SSAO_FS), quad(S.BLUR_AO_FS)
        self.p_resolve, self.p_bright = quad(S.RESOLVE_FS), quad(S.BRIGHT_FS)
        self.p_blur, self.p_final = quad(S.BLUR_FS), quad(S.FINAL_FS)

        # Geometry
        self.cube = ctx.buffer(_cube().tobytes())
        self.quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32).tobytes())
        surf = np.array([[0, M.SURFACE_Y, M.BACK_Z], [M.TANK_W, M.SURFACE_Y, M.BACK_Z],
                         [0, M.SURFACE_Y, M.FRONT_Z], [M.TANK_W, M.SURFACE_Y, M.FRONT_Z]], np.float32)
        self.surface_vao = ctx.vertex_array(self.p_surface, [(ctx.buffer(surf.tobytes()), "3f", "in_pos")])
        self.quad_vaos = {p: ctx.vertex_array(p, [(self.quad, "2f", "in_pos")])
                          for p in (self.p_ssao, self.p_blur_ao, self.p_resolve, self.p_bright,
                                    self.p_blur, self.p_final)}

        # Instance sets: name -> (buffer, count, {program: vao})
        self.sets = {}
        self._add_set("gravel", M.build_gravel())
        for name, x in decor_x.items():
            self._add_set("decor:" + name, M.build_decor(name, x, DECOR_Z.get(name, -100)))
        murk = M.build_murk()
        self.murk_total = len(murk)
        self._add_set("murk", murk)
        fish_body, fish_fins = M.build_fish()
        self._add_set("fish_body", fish_body)
        self._add_set("fish_fins", fish_fins)
        self._add_set("pellets", np.zeros((self.MAX_DYNAMIC, M.ROW), np.float32), dynamic=True)
        self._add_set("bubbles", np.zeros((self.MAX_DYNAMIC, M.ROW), np.float32), dynamic=True)
        counts = {k: v[1] for k, v in self.sets.items() if k not in ("pellets", "bubbles")}
        print(f"[3d] micro-voxels: {counts}  (built in {time.time() - t0:.1f}s)")
        print(f"[3d] GPU: {ctx.info['GL_RENDERER']}  OpenGL {ctx.version_code}")

        # Shadow map
        self.shadow_tex = ctx.depth_texture((shadow_size, shadow_size))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)

        # SSAO kernel
        rng = np.random.default_rng(1)
        k = rng.normal(size=(16, 3))
        k[:, 2] = np.abs(k[:, 2])
        k /= np.linalg.norm(k, axis=1, keepdims=True)
        k *= (0.1 + 0.9 * (np.arange(16) / 16) ** 2)[:, None] * rng.uniform(0.5, 1, (16, 1))
        self.p_ssao["uKernel"].write(k.astype(np.float32).tobytes())

        self.ui_tex = ctx.texture((W, H), 4)
        self.ui_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.size = None

        # Camera & light
        self.cam_pos = np.array([W / 2, H / 2, CAM_DIST], np.float32)
        self.view = look_at(self.cam_pos, (W / 2, H / 2, 0), (0, 1, 0))
        self.proj = perspective(FOV_Y, W / H, 40.0, 3000.0)
        self.view_proj = self.proj @ self.view
        self.light_pos = np.array([W / 2, 980.0, -70.0], np.float32)
        light_target = np.array([W / 2, 0.0, -60.0], np.float32)
        self.light_dir = (light_target - self.light_pos) / np.linalg.norm(light_target - self.light_pos)
        light_view = look_at(self.light_pos, light_target, (0, 0, -1))
        self.light_vp = perspective(26, 2.5, 300.0, 1400.0) @ light_view

    # ---- resources -----------------------------------------------------------
    def _add_set(self, name, rows, dynamic=False):
        rows = np.ascontiguousarray(rows, np.float32)
        buf = self.ctx.buffer(rows.tobytes(), dynamic=dynamic) if len(rows) else None
        vaos = {}
        if buf is not None:
            for p in (self.p_opaque, self.p_trans, self.p_shadow):
                vaos[p] = self.ctx.vertex_array(
                    p, [(self.cube, "3f 3f", "in_vert", "in_norm"),
                        (buf, "3f 1f 4f 4f/i", "i_pos", "i_size", "i_color", "i_params")],
                    skip_errors=True)
        self.sets[name] = [buf, 0 if dynamic else len(rows), vaos]

    def _ensure_targets(self, size):
        if size == self.size:
            return
        self.size = size
        ctx, (w, h) = self.ctx, size
        half, quarter = (max(1, w // 2), max(1, h // 2)), (max(1, w // 4), max(1, h // 4))
        self.color_tex = ctx.texture(size, 4, dtype="f2")
        self.normal_tex = ctx.texture(size, 4)
        self.depth_tex = ctx.depth_texture(size)
        self.depth_tex.compare_func = ""          # sampled as plain depth by SSAO / resolve
        self.gbuffer = ctx.framebuffer([self.color_tex, self.normal_tex], self.depth_tex)
        self.hdr_tex = ctx.texture(size, 4, dtype="f2")
        self.hdr_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.hdr_fbo = ctx.framebuffer([self.hdr_tex], self.depth_tex)
        self.ao_tex = ctx.texture(half, 1, dtype="f1")
        self.ao_fbo = ctx.framebuffer([self.ao_tex])
        self.ao_blur_tex = ctx.texture(half, 1, dtype="f1")
        self.ao_blur_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.ao_blur_fbo = ctx.framebuffer([self.ao_blur_tex])
        self.bloom = []
        for _ in range(2):
            t = ctx.texture(quarter, 4, dtype="f2")
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.bloom.append((t, ctx.framebuffer([t])))

    # ---- per-frame -------------------------------------------------------------
    def _set_uniforms(self, prog, st: FrameState, water, mode=0, model=None, t=None, speed=1.0):
        def put(name, value):
            if name in prog:
                prog[name].value = value
        def put_bytes(name, b):
            if name in prog:
                prog[name].write(b)
        put_bytes("uViewProj", mat_bytes(self.view_proj))
        put_bytes("uView", mat_bytes(self.view))
        put_bytes("uModel", mat_bytes(model if model is not None else np.identity(4, np.float32)))
        put_bytes("uLightVP", mat_bytes(self.light_vp))
        put("uMode", mode)
        put("uTime", st.time if t is None else t)
        put("uSpeed", speed)
        put("uCamPos", tuple(self.cam_pos))
        put("uLightPos", tuple(self.light_pos))
        put("uLightDir", tuple(self.light_dir))
        put("uLightColor", (2.6, 2.45, 2.15))
        put("uFillDir", (-0.35, 0.45, 0.82))
        put("uFillColor", (0.45, 0.55, 0.70))
        put("uAmbient", (0.10, 0.17, 0.26))
        put("uRimColor", (0.95, 0.62, 0.38))
        put("uWaterColor", tuple(water))
        put("uFrontZ", M.FRONT_Z)
        put("uSurfaceY", M.SURFACE_Y)
        put("uShadowMap", 0)

    def _fish_model(self, st: FrameState):
        x, y = st.fish_pos
        yaw = math.degrees(math.acos(max(-1.0, min(1.0, st.fish_facing))))
        tilt = max(-18.0, min(18.0, -st.fish_vel[1] * 0.15))
        tilt *= math.cos(math.radians(yaw))           # tilt follows the heading
        return (translate(x, H - y, 0.0) @ rot_y(-yaw) @ rot_z(tilt)
                @ scale(M.FISH_VOXEL * st.fish_scale))

    def _draw_sets(self, prog, names, st, water, fish_model):
        for name in names:
            buf, count, vaos = self.sets[name]
            if not count or prog not in vaos:
                continue
            if name.startswith("fish"):
                self._set_uniforms(prog, st, water, 1, fish_model, t=st.fish_phase)
            else:
                self._set_uniforms(prog, st, water, 0)
            vaos[prog].render(moderngl.TRIANGLES, instances=count)

    def _update_dynamic(self, st: FrameState):
        n = min(len(st.pellets), self.MAX_DYNAMIC)
        rows = np.zeros((max(n, 1), M.ROW), np.float32)
        for i, (x, y) in enumerate(st.pellets[:n]):
            rows[i] = (x, H - y, 0, 6.0, 0.55, 0.33, 0.16, 1, 0, 0, 0, 1)
        self.sets["pellets"][0].write(rows.tobytes())
        self.sets["pellets"][1] = n

        n = min(len(st.bubbles), self.MAX_DYNAMIC)
        rows = np.zeros((max(n, 1), M.ROW), np.float32)
        for i, (x, y, r, z) in enumerate(st.bubbles[:n]):
            rows[i] = (x, H - y, z, max(2.0, r * 1.6), 0.75, 0.92, 1.0, 0.35, 0, 0, 0.35, 1)
        self.sets["bubbles"][0].write(rows.tobytes())
        self.sets["bubbles"][1] = n

        # More floating gunk the dirtier the water.
        self.sets["murk"][1] = int(self.murk_total * max(0.0, (st.dirt - 0.2) / 0.8))

    def render(self, viewport, st: FrameState, target=None):
        """Draw a frame into viewport (x, y, w, h) of target (default: the window)."""
        ctx = self.ctx
        vx, vy, vw, vh = viewport
        size = (max(16, int(vw * self.render_scale)), max(16, int(vh * self.render_scale)))
        self._ensure_targets(size)
        self._update_dynamic(st)
        water = (CLEAN_WATER * (1 - st.dirt) + DIRTY_WATER * st.dirt) ** 2.2     # to linear light
        deep = (CLEAN_DEEP * (1 - st.dirt) + DIRTY_DEEP * st.dirt) ** 2.2
        fish_model = self._fish_model(st)
        opaque = ["gravel"] + ["decor:" + d for d in st.unlocked if "decor:" + d in self.sets] + \
                 ["murk", "pellets", "fish_body"]

        ctx.disable(moderngl.BLEND | moderngl.CULL_FACE)
        ctx.enable(moderngl.DEPTH_TEST)

        # 1. shadow map from the spotlight
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        self._draw_sets(self.p_shadow, opaque + ["fish_fins"], st, water, fish_model)

        # 2. opaque scene -> colour + normals + depth
        self.shadow_tex.use(0)
        self.gbuffer.use()
        self.gbuffer.clear(0, 0, 0, 0, depth=1.0)
        self._draw_sets(self.p_opaque, opaque, st, water, fish_model)

        ctx.disable(moderngl.DEPTH_TEST)
        # 3. SSAO (half res) + blur
        if self.ssao_on:
            self.ao_fbo.use()
            self.depth_tex.use(1)
            self.normal_tex.use(2)
            self.p_ssao["uDepth"].value, self.p_ssao["uNormal"].value = 1, 2
            self.p_ssao["uProj"].write(mat_bytes(self.proj))
            self.p_ssao["uInvProj"].write(mat_bytes(np.linalg.inv(self.proj)))
            self.p_ssao["uRadius"].value = 14.0
            self.quad_vaos[self.p_ssao].render(moderngl.TRIANGLE_STRIP)
            self.ao_blur_fbo.use()
            self.ao_tex.use(3)
            self.p_blur_ao["uTex"].value = 3
            self.quad_vaos[self.p_blur_ao].render(moderngl.TRIANGLE_STRIP)
        else:
            self.ao_blur_fbo.use()
            self.ao_blur_fbo.clear(1, 1, 1, 1)

        # 4. resolve: colour x AO, water background
        self.hdr_fbo.use()
        self.hdr_fbo.depth_mask = False
        self.color_tex.use(4)
        self.ao_blur_tex.use(5)
        self.depth_tex.use(6)
        pr = self.p_resolve
        pr["uColor"].value, pr["uAO"].value, pr["uDepth"].value = 4, 5, 6
        pr["uWaterColor"].value, pr["uDeepColor"].value = tuple(water), tuple(deep)
        self.quad_vaos[pr].render(moderngl.TRIANGLE_STRIP)

        # 5. translucent: water surface, fins, bubbles (depth-tested, not depth-written)
        ctx.enable(moderngl.DEPTH_TEST | moderngl.BLEND)
        ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self.shadow_tex.use(0)
        ps = self.p_surface
        ps["uViewProj"].write(mat_bytes(self.view_proj))
        ps["uWaterColor"].value, ps["uTime"].value = tuple(water), st.time
        self.surface_vao.render(moderngl.TRIANGLE_STRIP)
        self._draw_sets(self.p_trans, ["fish_fins", "bubbles"], st, water, fish_model)
        self.hdr_fbo.depth_mask = True
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND)

        # 6. bloom: bright pass to quarter res, then blur ping-pong
        (b0, f0), (b1, f1) = self.bloom
        f0.use()
        self.hdr_tex.use(7)
        self.p_bright["uTex"].value = 7
        self.quad_vaos[self.p_bright].render(moderngl.TRIANGLE_STRIP)
        for _ in range(2):
            for (src, dst, d) in ((b0, f1, (1.0, 0.0)), (b1, f0, (0.0, 1.0))):
                dst.use()
                src.use(7)
                self.p_blur["uTex"].value = 7
                self.p_blur["uDir"].value = d
                self.quad_vaos[self.p_blur].render(moderngl.TRIANGLE_STRIP)

        # 7. final composite to the window (letterboxed viewport) + HUD overlay
        if st.ui_rgba:
            self.ui_tex.write(st.ui_rgba)
        target = target or ctx.screen
        target.use()
        target.viewport = (vx, vy, vw, vh)
        self.hdr_tex.use(8)
        b0.use(9)
        self.ui_tex.use(10)
        pf = self.p_final
        pf["uScene"].value, pf["uBloom"].value, pf["uUI"].value = 8, 9, 10
        pf["uBloomStrength"].value = 0.9
        pf["uTime"].value = st.time
        self.quad_vaos[pf].render(moderngl.TRIANGLE_STRIP)
