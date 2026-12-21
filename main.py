"""
main.py  -  AI Betta Tank
=========================
The Pygame aquarium: fish physics, pellets, bubbles, decor, HUD buttons,
chat bar and speech bubble. Runs at 60 FPS; all slow work (Ollama, TTS,
microphone) happens on background threads in core/.

Controls
  Type + Enter      talk to Finley           Click in the water   drop a pellet there
  F1 / Feed         drop pellets             F2 / Clean Tank      wipe the tank
  F3 / Talk (Mic)   speak to Finley          F4                   change accent
  F11               toggle fullscreen
  Ctrl+V            paste into chat          Esc                  clear text / quit

Command line
  python main.py --display 1 --fullscreen   open fullscreen on the second monitor
  python main.py --size 1280x720            pick a window size
  python main.py --style voxel              cube-sprite look (no 3D graphics needed)
  python main.py --style classic            flat hand-drawn look

Everything is drawn onto a fixed 960x540 "canvas" and then scaled to the
window, so all the coordinates below are in that 960x540 space.
"""

from __future__ import annotations

import argparse
import faulthandler
import math
import os
import random
import sys
import threading
import time

import pygame

from core.brain import Brain
from core.paths import UPDATE_REPO, app_version
from core.plugin_loader import TOOL_REGISTRY, load_all_plugins
from core.state import (CLEAN_DECAY_PER_MIN, HUNGER_DECAY_PER_MIN, XP_PER_LEVEL,
                        post_event, tank, ui_events)
from core.voice import Voice
from core import quests

try:
    import pyperclip
except ImportError:
    pyperclip = None

# ---------------------------------------------------------------------------
# Layout & look
# ---------------------------------------------------------------------------
W, H = 960, 540
FPS = 60
HUD_H = 46
CHAT_H = 46
WATER_TOP = HUD_H + 14             # wavy water surface line
FLOOR_Y = H - CHAT_H - 34          # top of the gravel
SAVE_EVERY = 20.0                  # seconds between autosaves

CLEAN_TOP, CLEAN_BOTTOM = (30, 110, 170), (8, 40, 80)
DIRTY_TOP, DIRTY_BOTTOM = (85, 120, 55), (30, 55, 25)

BODY_COLOR = (210, 35, 70)
FIN_INNER = (230, 50, 95)
FIN_OUTER = (120, 45, 210)

UI_BG = (10, 18, 30, 200)
UI_TEXT = (230, 240, 250)
UI_DIM = (140, 160, 180)
ACCENT = (90, 190, 255)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def vertical_gradient(size, top, bottom):
    surf = pygame.Surface(size)
    w, h = size
    for y in range(h):
        pygame.draw.line(surf, lerp_color(top, bottom, y / max(1, h - 1)), (0, y), (w, y))
    return surf


def wrap_text(text, font, max_width):
    words, lines, line = text.split(), [], ""
    for word in words:
        test = f"{line} {word}".strip()
        if font.size(test)[0] <= max_width:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


# ===========================================================================
# Entities
# ===========================================================================
class Pellet:
    def __init__(self, x, y):
        self.pos = pygame.Vector2(x, y)
        self.vy = 0.0
        self.phase = random.random() * 6.28
        self.on_floor_for = 0.0

    def update(self, dt):
        if self.pos.y < FLOOR_Y - 3:
            self.vy = min(38.0, self.vy + 60 * dt)          # gentle sink, terminal velocity
            self.pos.y += self.vy * dt
            self.pos.x += math.sin(time.time() * 2 + self.phase) * 8 * dt
        else:
            self.pos.y = FLOOR_Y - 3
            self.on_floor_for += dt

    def draw(self, surf, art=None):
        if art:
            sprite, anchor = art.pellet
            surf.blit(sprite, (self.pos.x - anchor[0], self.pos.y - anchor[1]))
            return
        pygame.draw.circle(surf, (120, 70, 30), self.pos, 4)
        pygame.draw.circle(surf, (170, 110, 55), self.pos - (1, 1), 2)


class Bubble:
    def __init__(self, x, y, r=None, speed=None, z=0.0):
        self.pos = pygame.Vector2(x, y)
        self.z = z                     # depth in the 3D tank (0 = Finley's swimming plane)
        self.r = r or random.uniform(2, 5)
        self.speed = speed or random.uniform(35, 70)
        self.phase = random.random() * 6.28
        self.alive = True

    def update(self, dt):
        self.pos.y -= self.speed * dt
        self.pos.x += math.sin(time.time() * 3 + self.phase) * 12 * dt
        if self.pos.y < WATER_TOP + 4:
            self.alive = False

    def draw(self, surf, art=None):
        r = int(self.r)
        if art:   # blocky voxel bubbles
            box = pygame.Rect(0, 0, r * 2 + 1, r * 2 + 1)
            box.center = (int(self.pos.x), int(self.pos.y))
            pygame.draw.rect(surf, (200, 230, 255), box, 1)
            pygame.draw.rect(surf, (255, 255, 255), (box.x + 1, box.y + 1, max(1, r // 2), max(1, r // 2)))
            return
        pygame.draw.circle(surf, (200, 230, 255), self.pos, r, 1)
        pygame.draw.circle(surf, (255, 255, 255), self.pos + (-r * 0.35, -r * 0.35), max(1, r // 3))


class Fish:
    """Procedurally drawn betta with steering-based swimming.

    To switch to sprites later: replace `_render_body()` with code that returns
    the current animation frame (facing right). Everything else stays the same.
    """

    SPRITE_W, SPRITE_H = 170, 130

    def __init__(self):
        self.pos = pygame.Vector2(W * 0.5, (WATER_TOP + FLOOR_Y) * 0.5)
        self.vel = pygame.Vector2(30, 0)
        self.target = pygame.Vector2(self.pos)
        self.facing = 1.0              # -1 (left) .. 1 (right), lerps for a turning squash
        self.t = 0.0                   # animation clock
        self.wander_timer = 0.0
        self.attention = 0.0           # >0 while being talked to: swim to the glass
        self.scale = 1.0               # grows a bit when "close to the glass"
        self.mouth_dist = 36           # px from body centre to mouth (voxel Finley is longer)
        # How close Finley may get to the glass / gravel / surface. The 3D fish is bigger,
        # so TankApp widens these for it (see set_big_body).
        self.margin_x, self.margin_top, self.margin_bottom = 70, 40, 35
        self.food_bottom = 12          # how far down he may dive to grab a pellet
        self.eat_radius = 16

    def set_big_body(self):
        """Bounds for the 3D micro-voxel Finley (~200 px long with fins)."""
        self.mouth_dist = 78
        self.margin_x, self.margin_top, self.margin_bottom = 150, 100, 115
        self.food_bottom = 55
        self.eat_radius = 50

    def set_godot_body(self):
        """Bounds for the realistic Godot Finley: drawn at 60% of the 3D one so the tank feels
        roomy. Tail reaches ~81 px behind his centre, fins ~66 px up and ~75 px down; the
        margins keep all of it off the glass, the surface and the plants."""
        self.mouth_dist = 47
        self.margin_x, self.margin_top, self.margin_bottom = 95, 72, 82
        self.food_bottom = 33
        self.eat_radius = 34

    @property
    def mouth(self):
        # Follows the actual heading smoothly: when he turns to face the glass the mouth is
        # in the middle, so chasing food can't make him flip back and forth.
        return self.pos + pygame.Vector2(self.mouth_dist * self.scale * self.facing, 0)

    def update(self, dt, pellets, energy):
        """energy 0..1 from hunger/cleanliness: sluggish when low."""
        max_speed = lerp(55, 160, energy)
        hungry = tank.get("hunger") < 95

        if self.attention > 0:
            self.attention -= dt
            self.target.update(W * 0.5 + math.sin(self.t * 0.7) * 30, (WATER_TOP + FLOOR_Y) * 0.48)
            target_scale = 1.3
        elif pellets and hungry:
            nearest = min(pellets, key=lambda p: p.pos.distance_squared_to(self.mouth))
            self.target.update(nearest.pos)
            max_speed *= 1.35
            target_scale = 1.0
        else:
            self.wander_timer -= dt
            if self.wander_timer <= 0 or self.pos.distance_to(self.target) < 20:
                self.wander_timer = random.uniform(2.5, 6.0)
                top, bottom = WATER_TOP + self.margin_top + 30, FLOOR_Y - self.margin_bottom - 25
                self.target.update(random.uniform(self.margin_x + 40, W - self.margin_x - 40),
                                   random.uniform(top, bottom))
                if energy < 0.35:     # sluggish fish hang near the bottom
                    self.target.y = random.uniform(bottom - 40, bottom)
            target_scale = 1.0

        self.scale = lerp(self.scale, target_scale, min(1.0, dt * 2))

        # Seek the target (with the mouth when chasing food), slowing down on arrival.
        chasing_food = bool(pellets and hungry and self.attention <= 0)
        to_target = self.target - (self.mouth if chasing_food else self.pos)
        dist = to_target.length()
        desired = pygame.Vector2()
        if dist > 1:
            slow_radius = 30 if chasing_food else 120   # hungry fish don't dawdle near food
            desired = to_target.normalize() * (max_speed * min(1.0, dist / slow_radius))
        self.vel += (desired - self.vel) * min(1.0, dt * (3.5 if chasing_food else 2.2))
        self.pos += self.vel * dt
        # Keep him inside the tank. Hitting a limit stops that part of his motion (instead of
        # pushing into the glass every frame, which looked like glitching) and picks a new spot.
        lowest = FLOOR_Y - (self.food_bottom if chasing_food else self.margin_bottom)
        lo = pygame.Vector2(self.margin_x, WATER_TOP + self.margin_top)
        hi = pygame.Vector2(W - self.margin_x, lowest)
        for axis in (0, 1):
            if self.pos[axis] < lo[axis] or self.pos[axis] > hi[axis]:
                self.pos[axis] = max(lo[axis], min(hi[axis], self.pos[axis]))
                self.vel[axis] *= -0.2
                if not chasing_food and self.attention <= 0:
                    self.wander_timer = 0

        # Turn only for real sideways swimming (stops nose-to-glass flip-flopping).
        if abs(self.vel.x) > 18:
            self.facing = lerp(self.facing, 1.0 if self.vel.x > 0 else -1.0, min(1.0, dt * 3))
        speed_frac = self.vel.length() / 160
        self.t += dt * (1.5 + 3.0 * speed_frac + 1.5 * energy)

        # Eat pellets that touch the mouth.
        eaten = [p for p in pellets if hungry and p.pos.distance_to(self.mouth) < self.eat_radius * self.scale]
        return eaten

    # ---- drawing ----------------------------------------------------------------
    def _render_body(self, energy):
        """Draw the betta facing right onto its own transparent surface."""
        s = pygame.Surface((self.SPRITE_W, self.SPRITE_H), pygame.SRCALPHA)
        t = self.t
        droop = (1 - energy) * 14       # sad fish = droopy fins
        cx, cy = 92, 62                 # body center

        # Caudal (tail) fin: a big flowing fan.
        def tail(radius, color, spread=78):
            pts = [(cx - 22, cy - 6), (cx - 22, cy + 6)]
            arc = []
            for i in range(13):
                a = math.radians(180 - spread + i * (2 * spread / 12))
                wave = math.sin(t * 4.0 + i * 0.55) * 7
                rr = radius + wave + (6 if i % 2 else 0)
                arc.append((cx - 22 + math.cos(a) * rr, cy + droop * 0.6 + math.sin(a) * rr * 0.85))
            pygame.draw.polygon(s, color, [pts[1]] + list(reversed(arc)) + [pts[0]])
        tail(62, (*FIN_OUTER, 210))
        tail(44, (*FIN_INNER, 230), spread=70)
        for i in range(0, 13, 2):       # fin rays
            a = math.radians(180 - 70 + i * (140 / 12))
            wave = math.sin(t * 4.0 + i * 0.55) * 6
            end = (cx - 22 + math.cos(a) * (58 + wave), cy + droop * 0.6 + math.sin(a) * (58 + wave) * 0.85)
            pygame.draw.line(s, (150, 30, 90, 160), (cx - 20, cy), end, 1)

        # Dorsal (top) fin.
        top = [(cx - 14, cy - 10)]
        for i in range(7):
            x = cx - 18 + i * 6
            top.append((x - 8, cy - 32 - math.sin(t * 3.5 + i * 0.7) * 5 + droop * 0.5 - (6 - abs(i - 2)) * 1.5))
        top.append((cx + 22, cy - 10))
        pygame.draw.polygon(s, (*FIN_OUTER, 200), top)

        # Anal (bottom) fin, long and flowing.
        bottom = [(cx + 16, cy + 10)]
        for i in range(8):
            x = cx + 12 - i * 6
            bottom.append((x - 6, cy + 30 + math.sin(t * 3.2 + i * 0.6) * 5 + droop + i * 1.2))
        bottom.append((cx - 20, cy + 8))
        pygame.draw.polygon(s, (*FIN_OUTER, 200), bottom)
        pygame.draw.polygon(s, (*FIN_INNER, 170), [(x, cy + (y - cy) * 0.7) for x, y in bottom])

        # Body.
        body = pygame.Rect(0, 0, 66, 30)
        body.center = (cx + 4, cy)
        pygame.draw.ellipse(s, BODY_COLOR, body)
        pygame.draw.ellipse(s, (240, 80, 110), body.inflate(-24, -16).move(4, -4))  # highlight
        for i in range(4):  # scale shimmer
            pygame.draw.arc(s, (255, 120, 150, 120), (cx - 18 + i * 10, cy - 6, 10, 12), -1.2, 1.2, 1)

        # Pectoral fin (flaps quickly).
        flap = math.sin(t * 9) * 4
        pygame.draw.ellipse(s, (255, 140, 180, 150), (cx + 10, cy + 1 + flap * 0.3, 14, 8 + flap))

        # Eye & mouth.
        eye = (cx + 27, cy - 4)
        pygame.draw.circle(s, (250, 250, 250), eye, 5)
        pygame.draw.circle(s, (15, 15, 25), (eye[0] + 1, eye[1]), 3)
        pygame.draw.circle(s, (255, 255, 255), (eye[0] + 2, eye[1] - 1), 1)
        pygame.draw.line(s, (120, 10, 40), (cx + 34, cy + 4), (cx + 37, cy + 3), 2)
        return s

    def draw(self, surf, energy, art=None):
        if art:
            sprite, (ax, ay) = art.fish_sprite(self.facing, self.t)
            if abs(self.scale - 1) > 0.02:   # nearest-neighbour keeps voxel edges crisp
                w, h = sprite.get_size()
                sprite = pygame.transform.scale(sprite, (int(w * self.scale), int(h * self.scale)))
                ax, ay = ax * self.scale, ay * self.scale
            surf.blit(sprite, (self.pos.x - ax, self.pos.y - ay))
            return
        sprite = self._render_body(energy)
        width = max(6, int(self.SPRITE_W * abs(self.facing) * self.scale))
        height = int(self.SPRITE_H * self.scale)
        sprite = pygame.transform.smoothscale(sprite, (width, height))
        if self.facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        # Tilt slightly with vertical movement.
        tilt = max(-18, min(18, -self.vel.y * 0.15)) * (1 if self.facing >= 0 else -1)
        sprite = pygame.transform.rotate(sprite, tilt)
        offset_x = (92 + 4 - self.SPRITE_W / 2) * self.scale * self.facing
        rect = sprite.get_rect(center=(self.pos.x - offset_x, self.pos.y))
        surf.blit(sprite, rect)


# ===========================================================================
# Decor (unlocked by leveling up). Add new items: write a draw function and
# register it in DECOR_DRAWERS, then add it to DECOR_UNLOCKS in core/state.py.
# ===========================================================================
def draw_plant(surf, t, x=110):
    for k, (dx, height, color) in enumerate([(0, 150, (40, 150, 70)), (18, 110, (60, 175, 80)),
                                             (-16, 90, (30, 125, 60)), (34, 70, (70, 190, 95))]):
        pts, px, py = [], x + dx, FLOOR_Y + 4
        segs = 10
        for i in range(segs + 1):
            sway = math.sin(t * 1.3 + i * 0.45 + k) * (i / segs) ** 1.4 * 18
            pts.append((px + sway, py - height * i / segs))
        pygame.draw.lines(surf, color, False, pts, 6)
        for i in range(2, segs, 2):  # leaves
            lx, ly = pts[i]
            side = 1 if i % 4 else -1
            pygame.draw.ellipse(surf, color, (lx + (0 if side > 0 else -16), ly - 4, 16, 8))


def draw_rock(surf, t, x=780):
    pygame.draw.ellipse(surf, (95, 95, 105), (x - 50, FLOOR_Y - 34, 100, 50))
    pygame.draw.ellipse(surf, (125, 125, 135), (x - 30, FLOOR_Y - 28, 50, 22))
    pygame.draw.ellipse(surf, (80, 82, 92), (x + 20, FLOOR_Y - 18, 55, 32))


def draw_moss_ball(surf, t, x=560):
    c = (x, FLOOR_Y - 14)
    pygame.draw.circle(surf, (40, 110, 45), c, 18)
    rnd = random.Random(7)
    for _ in range(30):
        a, r = rnd.random() * 6.28, rnd.random() * 15
        pygame.draw.circle(surf, (70, 150, 70), (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r), 2)


def draw_castle(surf, t, x=300):
    base = pygame.Rect(x - 55, FLOOR_Y - 80, 110, 85)
    stone, dark = (150, 140, 125), (110, 100, 90)
    pygame.draw.rect(surf, stone, base)
    for tx in (x - 70, x + 40):
        tower = pygame.Rect(tx, FLOOR_Y - 115, 30, 120)
        pygame.draw.rect(surf, stone, tower)
        for i in range(3):
            pygame.draw.rect(surf, stone, (tx + i * 11, FLOOR_Y - 125, 8, 12))
        pygame.draw.rect(surf, dark, (tx + 10, FLOOR_Y - 95, 10, 16), border_radius=5)
    for i in range(5):
        pygame.draw.rect(surf, stone, (x - 55 + i * 24, FLOOR_Y - 92, 14, 14))
    pygame.draw.rect(surf, (35, 30, 30), (x - 16, FLOOR_Y - 40, 32, 45), border_top_left_radius=16,
                     border_top_right_radius=16)


def draw_driftwood(surf, t, x=660):
    pts = [(x - 90, FLOOR_Y + 2), (x - 40, FLOOR_Y - 20), (x + 10, FLOOR_Y - 26), (x + 30, FLOOR_Y - 60),
           (x + 42, FLOOR_Y - 58), (x + 30, FLOOR_Y - 22), (x + 85, FLOOR_Y - 8), (x + 80, FLOOR_Y + 2)]
    pygame.draw.polygon(surf, (105, 70, 40), pts)
    pygame.draw.lines(surf, (75, 48, 28), False, pts[:5], 2)


# Where each decor item stands (x in the 960-wide tank). Used by the voxel style.
DECOR_X = {"plant": 110, "rock": 840, "moss_ball": 470, "castle": 300, "driftwood": 650}

DECOR_DRAWERS = {
    "plant": draw_plant,
    "rock": draw_rock,
    "moss_ball": draw_moss_ball,
    "castle": draw_castle,
    "driftwood": draw_driftwood,
}


# ===========================================================================
# UI widgets
# ===========================================================================
class Button:
    def __init__(self, rect, label, on_click):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.on_click = on_click
        self.hover = False
        self.active = False   # e.g. Talk button while the mic is recording

    def draw(self, surf, font):
        base = (60, 140, 210) if self.active else (45, 70, 100) if self.hover else (30, 48, 70)
        pygame.draw.rect(surf, base, self.rect, border_radius=8)
        pygame.draw.rect(surf, ACCENT if self.hover or self.active else (70, 95, 125), self.rect, 1,
                         border_radius=8)
        text = font.render(self.label, True, UI_TEXT)
        surf.blit(text, text.get_rect(center=self.rect.center))


# ===========================================================================
# The app
# ===========================================================================
class TankApp:
    def __init__(self, args):
        self.args = args
        self.fullscreen = args.fullscreen
        self.window_size = args.size
        self.style = args.style
        self.r3d = None
        # Realistic Godot tank (default when it's installed). Python keeps the brain, voice,
        # save and swimming; Godot draws. Falls back to the built-in renderers below.
        self.godot = None
        if self.style in ("auto", "godot"):
            from core.godot_bridge import GodotBridge
            bridge = GodotBridge()
            extra = ["--fullscreen"] if args.fullscreen else []
            if args.layout:
                extra.append(f"--layout={args.layout}")
            vram = os.environ.get("BETTA_VRAM_MB") or str(_detect_vram_mb())
            extra.append(f"--vram={vram}")
            if args.screenshot:
                extra += [f"--screenshot={os.path.abspath(args.screenshot)}", "--frames=40"]
            if bridge.start(extra):
                self.godot = bridge
                self.style = "godot"
                os.environ["SDL_VIDEODRIVER"] = "dummy"      # no pygame window in this mode
            else:
                self.style = "3d"
        pygame.init()
        pygame.display.set_caption("AI Betta Tank")
        try:
            self.window = self._make_window()
        except pygame.error as exc:
            print(f"[3d] Could not open an OpenGL window ({exc}); using the voxel sprite look.")
            self.style = "voxel"
            self.window = self._make_window()
        self.canvas = pygame.Surface((W, H))
        self.clock = pygame.time.Clock()

        self.font = pygame.font.SysFont("segoeui,helveticaneue,helvetica,arial,dejavusans", 17)
        self.font_small = pygame.font.SysFont("segoeui,helveticaneue,helvetica,arial,dejavusans", 14)
        self.font_bubble = pygame.font.SysFont("segoeui,helveticaneue,helvetica,arial,dejavusans", 18)

        # Static backgrounds (drawn once).
        self.water_clean = vertical_gradient((W, H), CLEAN_TOP, CLEAN_BOTTOM)
        self.water_dirty = vertical_gradient((W, H), DIRTY_TOP, DIRTY_BOTTOM)
        self.gravel = self._make_gravel()

        # Game objects.
        self.fish = Fish()
        self.pellets: list[Pellet] = []
        self.bubbles: list[Bubble] = []
        self.murk = [pygame.Vector2(random.uniform(0, W), random.uniform(WATER_TOP, FLOOR_Y)) for _ in range(70)]
        self.clean_anim = -1.0            # >=0 while the cleaning sponge is sweeping
        self.time = 0.0
        self.save_timer = SAVE_EVERY
        self.ambient_bubble_timer = 0.0

        # Chat / speech state.
        self.input_text = ""
        self.bubble_text = ""
        self.bubble_timer = 0.0
        self.last_user_text = ""
        self.toasts: list[list] = []      # [text, seconds_left]

        # Real-time 3D micro-voxel renderer (default). Falls back to voxel sprites.
        self.fish_phase = 0.0
        self.activity = 1.0
        if self.style == "3d":
            try:
                from render3d import current_gl_version
                gl = current_gl_version()
                print(f"[3d] OpenGL context: {gl}")
                if gl is None or gl[:2] < (3, 3) or "GDI Generic" in gl[2]:
                    raise RuntimeError(f"needs OpenGL 3.3, this window has {gl}")
                import moderngl
                from render3d.engine import Renderer3D
                self._loading_text("Building the micro-voxel tank")
                self.r3d = Renderer3D(moderngl.create_context(require=330), DECOR_X)
                self.fish.set_big_body()
                self.canvas = pygame.Surface((W, H), pygame.SRCALPHA)    # HUD layer only
            except Exception as exc:
                import traceback
                traceback.print_exc()
                print(f"[3d] 3D renderer unavailable ({exc}); using the voxel sprite look.")
                self.style = "voxel"
                pygame.display.quit()
                pygame.display.init()
                pygame.display.set_caption("AI Betta Tank")
                self.window = self._make_window()

        if self.godot:
            self.fish.set_godot_body()

        # Voxel sprite art. Falls back to the classic drawing if anything fails.
        self.art = None
        if self.style == "voxel":
            try:
                from voxel.art import VoxelArt
                self.art = VoxelArt(progress=self._loading_screen)
                self.fish.mouth_dist = 44
            except Exception as exc:
                import traceback
                traceback.print_exc()
                print(f"[voxel] Falling back to classic style: {exc}")

        # Brains & voice.
        load_all_plugins()
        self.brain = Brain()
        self.voice = Voice()
        self.voice.on_status = lambda msg: post_event("toast", text=msg)

        bx = 12
        self.buttons = []
        for label, cb in (("Feed", self.feed), ("Clean Tank", self.start_clean), ("Talk (Mic)", self.talk)):
            w = self.font.size(label)[0] + 30
            self.buttons.append(Button((bx, 8, w, HUD_H - 16), label, cb))
            bx += w + 8
        self.talk_button = self.buttons[2]

        name = tank.get("name")
        pygame.display.set_caption(f"AI Betta Tank {app_version()}")
        if self.godot:
            self.godot.send({"t": "title", "text": f"AI Betta Tank {app_version()}"})
        self.toast(f"{name} has {len(TOOL_REGISTRY)} abilities. Model: {self.brain.model}")
        threading.Thread(target=self._check_for_update, daemon=True).start()
        self.say(f"Blub! Hi, I'm {name}.", speak=False)
        nxt = quests.next_quests(1)
        if nxt:
            done, total = quests.progress()
            where = "  (Quest log: F7)" if self.godot else ""
            self.toast(f"Quest {done + 1}/{total}: {nxt[0]['hint']}{where}", 10)

    # ---- window ----------------------------------------------------------
    def _make_window(self):
        if self.style == "godot":
            return pygame.display.set_mode((1, 1))
        flags = pygame.FULLSCREEN if self.fullscreen else pygame.RESIZABLE
        size = (0, 0) if self.fullscreen else self.window_size
        if self.style == "3d":
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
            if sys.platform == "darwin":
                pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, True)
            flags |= pygame.OPENGL | pygame.DOUBLEBUF
        try:
            return pygame.display.set_mode(size, flags, display=self.args.display)
        except pygame.error:
            return pygame.display.set_mode(size, flags)

    def _loading_screen(self, fraction, label):
        """Progress bar while voxel sprites are rendered at startup."""
        pygame.event.pump()
        c = self.canvas
        c.fill((8, 30, 55))
        text = self.font.render(f"{label}...", True, UI_TEXT)
        c.blit(text, text.get_rect(center=(W // 2, H // 2 - 24)))
        pygame.draw.rect(c, (30, 60, 90), (W // 2 - 150, H // 2, 300, 14), border_radius=7)
        pygame.draw.rect(c, ACCENT, (W // 2 - 150, H // 2, int(300 * fraction), 14), border_radius=7)
        view = self._view_rect()
        self.window.fill((0, 0, 0))
        self.window.blit(pygame.transform.smoothscale(c, view.size) if view.size != (W, H) else c, view)
        pygame.display.flip()

    def _check_for_update(self):
        """Packaged app only: tell the user if a newer release exists (the launcher installs it)."""
        if not getattr(sys, "frozen", False):
            return
        import urllib.request
        url = f"https://github.com/{UPDATE_REPO}/releases/latest/download/version.txt"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BettaTank-Updater"})
            latest = urllib.request.urlopen(req, timeout=5).read().decode().strip()
        except Exception:
            return
        def as_tuple(v):
            return tuple(int(p) for p in v.split(".") if p.isdigit())
        if app_version() != "dev" and as_tuple(latest) > as_tuple(app_version()):
            post_event("toast", text=f"Update {latest} is ready: restart Finley to install it.")

    def _loading_text(self, label):
        print(f"[3d] {label}...")
        pygame.display.set_caption(f"AI Betta Tank - {label}...")

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self.r3d:
            try:   # keeps the OpenGL context alive (re-creating the window would lose it)
                pygame.display.toggle_fullscreen()
            except pygame.error:
                self.fullscreen = not self.fullscreen
            return
        self.window = self._make_window()

    def _view_rect(self):
        """Where the 960x540 canvas lands inside the (any-size) window: letterboxed."""
        ww, wh = self.window.get_size()
        scale = min(ww / W, wh / H)
        vw, vh = int(W * scale), int(H * scale)
        return pygame.Rect((ww - vw) // 2, (wh - vh) // 2, vw, vh)

    def to_canvas(self, pos):
        view = self._view_rect()
        return ((pos[0] - view.x) * W / view.w, (pos[1] - view.y) * H / view.h)

    def _make_gravel(self):
        surf = pygame.Surface((W, H - FLOOR_Y), pygame.SRCALPHA)
        rnd = random.Random(42)
        pygame.draw.rect(surf, (70, 60, 50), (0, 6, W, H))
        for _ in range(900):
            c = rnd.choice([(150, 130, 105), (120, 105, 85), (180, 165, 140), (95, 85, 75), (200, 190, 170)])
            pygame.draw.ellipse(surf, c, (rnd.uniform(-5, W), rnd.uniform(0, H - FLOOR_Y), rnd.uniform(5, 10),
                                          rnd.uniform(4, 7)))
        return surf

    # ---- actions (buttons, hotkeys, plugin events) ----------------------------
    def toast(self, text, seconds=4.0):
        self.toasts.append([text, seconds])
        self.toasts = self.toasts[-3:]

    def say(self, text, speak=True):
        self.bubble_text = text
        self.bubble_timer = max(4.0, len(text) / 13)
        if speak:
            self.voice.say(text)

    def feed(self, count=3, x=None):
        for _ in range(count):
            px = x if x is not None else self.fish.pos.x + random.uniform(-120, 120)
            px = max(40, min(W - 40, px + random.uniform(-12, 12)))
            self.pellets.append(Pellet(px, WATER_TOP + random.uniform(0, 10)))
        if tank.get("hunger") >= 95:
            self.toast(f"{tank.get('name')} is full. Leftover food will dirty the water!")
        quests.on_action("feed")

    def start_clean(self):
        if self.clean_anim >= 0:
            return
        self.clean_anim = 0.0
        quests.on_action("clean")

    def talk(self):
        if self.voice.is_listening:
            return
        if self.voice.listen_async(lambda text: post_event("heard", text=text)):
            self.toast("Listening... speak now")
            quests.on_action("mic")
            self.fish.attention = 8

    def cycle_accent(self):
        """F4: next accent/personality (core/personas.py). Finley says hello in it."""
        from core.personas import PERSONAS, next_persona_key
        key = next_persona_key()
        tank.set("persona", key)
        self.toast(f"Accent: {PERSONAS[key]['label']}  (F4 for the next one)")
        quests.on_action("accent")
        self.voice.stop()
        self.fish.attention = 4
        self.say(PERSONAS[key]["hello"])

    def send_to_brain(self, text):
        text = text.strip()
        if not text:
            return
        if self.brain.is_thinking:
            self.toast("Hold on, Finley is still thinking...")
            return
        self.last_user_text = text
        self.fish.attention = 10
        self.bubble_text = ""
        self.brain.ask_async(text, lambda reply: post_event("reply", text=reply))
        self.grant_xp(1)
        quests.on_action("chat")

    def grant_xp(self, amount):
        old_level = tank.level
        for item in tank.add_xp(amount):
            label = "moss bonsai tree" if (item == "castle" and self.godot) else item.replace("_", " ")
            self.toast(f"Unlocked new decor: {label}!", 6)
        if tank.level > old_level:
            self.toast(f"Level up! {tank.get('name')} is now level {tank.level}.", 6)

    def handle_ui_event(self, ev):
        kind = ev.get("type")
        if kind == "feed":
            self.feed(int(ev.get("count", 3)))
        elif kind == "clean":
            self.start_clean()
        elif kind == "say":
            self.fish.attention = 6
            self.say(ev.get("text", ""))
        elif kind == "toast":
            self.toast(ev.get("text", ""))
        elif kind == "heard":
            text = ev.get("text", "")
            if text:
                self.send_to_brain(text)
            else:
                self.toast(self.voice.last_error or "Didn't catch that. Try again?")
                self.voice.last_error = None
        elif kind == "quest":
            q = quests.get(ev.get("id", ""))
            if q:
                done, total = quests.progress()
                self.toast(f"Quest complete: {q['title']}  +{q['xp']} XP  ({done}/{total})", 6)
                self.grant_xp(q["xp"])
                nxt = quests.next_quests(1)
                if nxt:
                    self.toast(f"Next quest: {nxt[0]['hint']}", 8)
                else:
                    self.toast(f"All quests done! {tank.get('name')} knows you know all his tricks.", 8)
        elif kind == "xp":
            self.grant_xp(int(ev.get("amount", 0)))
        elif kind == "reply":
            self.fish.attention = max(self.fish.attention, 6)
            self.say(ev.get("text", ""))

    # ---- the Godot window -----------------------------------------------------------
    def handle_godot_message(self, msg):
        kind = msg.get("t")
        if kind == "quit":
            return False
        if kind == "chat":
            self.send_to_brain(str(msg.get("text", ""))[:300])
        elif kind == "feed":
            self.feed()
        elif kind == "feed_at":
            self.feed(1, x=float(msg.get("x", W / 2)))
        elif kind == "clean":
            self.start_clean()
        elif kind == "talk":
            self.talk()
        elif kind == "accent":
            self.cycle_accent()
        elif kind == "layout":
            quests.on_action("layout")
        elif kind == "canvas":
            self.set_canvas(int(msg.get("w", 960)), int(msg.get("h", 540)))
        return True

    def set_canvas(self, w, h):
        """The Godot tank was (re)built for a new window shape (landscape, portrait or wide).
        The short side stays 540 px, so Finley keeps his size and his margins keep him
        clear of the glass, surface and gravel in every shape."""
        global W, H, FLOOR_Y
        w, h = max(540, min(w, 2400)), max(540, min(h, 2400))
        if (w, h) == (W, H):
            return
        W, H = w, h
        FLOOR_Y = H - CHAT_H - 34
        self.fish.wander_timer = 0
        self.fish.attention = min(self.fish.attention, 0.5)
        self.pellets = [p for p in self.pellets if p.pos.x < W - 20]
        print(f"[godot] Tank is now {W}x{H}")

    def godot_frame(self):
        f = self.fish
        busy_text = self.bubble_text if self.bubble_timer > 0 else ""
        return {
            "t": "f",
            "fish": [round(f.pos.x, 2), round(f.pos.y, 2), round(f.facing, 3), round(f.vel.x, 1),
                     round(f.vel.y, 1), round(f.scale, 3), round(self.fish_phase, 3)],
            "pellets": [[round(p.pos.x, 1), round(p.pos.y, 1)] for p in self.pellets],
            "bubbles": [[round(b.pos.x, 1), round(b.pos.y, 1), round(b.r, 1), b.z] for b in self.bubbles],
            "dirt": round(1 - tank.get("cleanliness") / 100, 3),
            "clean": round(self.clean_anim, 3),
            "unlocked": list(tank.get("unlocked_decor", [])),
            "hunger": round(tank.get("hunger"), 1),
            "cleanliness": round(tank.get("cleanliness"), 1),
            "xp": int(tank.get("xp", 0)) % XP_PER_LEVEL,
            "xp_level": XP_PER_LEVEL,
            "level": tank.level,
            "name": tank.get("name"),
            "bubble": busy_text,
            "thinking": self.brain.is_thinking,
            "speaking": self.voice.is_speaking,
            "listening": self.voice.is_listening,
            "toasts": [t[0] for t in self.toasts],
            "quests": quests.for_display(),
        }

    # ---- input -------------------------------------------------------------------
    def handle_pygame_event(self, e):
        if e.type == pygame.QUIT:
            return False
        if e.type == pygame.MOUSEMOTION:
            pos = self.to_canvas(e.pos)
            for b in self.buttons:
                b.hover = b.rect.collidepoint(pos)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = self.to_canvas(e.pos)
            for b in self.buttons:
                if b.rect.collidepoint(pos):
                    b.on_click()
                    break
            else:
                if WATER_TOP < pos[1] < FLOOR_Y:
                    self.feed(1, x=pos[0])
        elif e.type == pygame.TEXTINPUT:
            if len(self.input_text) < 300:
                self.input_text += e.text
        elif e.type == pygame.KEYDOWN:
            ctrl = e.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)
            if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.send_to_brain(self.input_text)
                self.input_text = ""
            elif e.key == pygame.K_BACKSPACE:
                self.input_text = self.input_text[:-1]
            elif e.key == pygame.K_ESCAPE:
                if self.input_text:
                    self.input_text = ""
                elif self.fullscreen:
                    self.toggle_fullscreen()
                else:
                    return False
            elif e.key == pygame.K_F1:
                self.feed()
            elif e.key == pygame.K_F2:
                self.start_clean()
            elif e.key == pygame.K_F3:
                self.talk()
            elif e.key == pygame.K_F4:
                self.cycle_accent()
            elif e.key == pygame.K_F11:
                self.toggle_fullscreen()
            elif ctrl and e.key == pygame.K_v and pyperclip:
                try:
                    self.input_text += (pyperclip.paste() or "").replace("\n", " ")[:300]
                except Exception:
                    pass
        return True

    # ---- simulation -------------------------------------------------------------
    def update(self, dt):
        self.time += dt
        while not ui_events.empty():
            self.handle_ui_event(ui_events.get_nowait())

        # Stats slowly decay.
        tank.adjust("hunger", -HUNGER_DECAY_PER_MIN * dt / 60)
        tank.adjust("cleanliness", -CLEAN_DECAY_PER_MIN * dt / 60)
        hunger, clean = tank.get("hunger"), tank.get("cleanliness")
        energy = max(0.0, min(1.0, (min(hunger, clean) - 10) / 60))

        # Undulation speed for the 3D fish: livelier while thinking/speaking, slower when sluggish.
        busy = self.brain.is_thinking or self.voice.is_speaking or self.voice.is_listening
        target = (2.4 if busy else 1.0) * (0.6 + 0.4 * energy) + self.fish.vel.length() / 200
        self.activity += (target - self.activity) * min(1.0, dt * 2)
        self.fish_phase += dt * self.activity

        # Fish & food.
        for p in self.pellets:
            p.update(dt)
        eaten = self.fish.update(dt, self.pellets, energy)
        for p in eaten:
            self.pellets.remove(p)
            tank.adjust("hunger", 8)
            self.grant_xp(4)
            for _ in range(3):
                self.bubbles.append(Bubble(p.pos.x, p.pos.y, r=2, speed=50))
        rotten = [p for p in self.pellets if p.on_floor_for > 20]
        for p in rotten:
            self.pellets.remove(p)
            tank.adjust("cleanliness", -4)

        # Bubbles: from Finley's mouth while speaking, plus an ambient bubbler.
        if self.voice.is_speaking and random.random() < dt * 9:
            m = self.fish.mouth
            self.bubbles.append(Bubble(m.x, m.y - 4, r=random.uniform(2, 6)))
        self.ambient_bubble_timer -= dt
        if self.ambient_bubble_timer <= 0:
            self.ambient_bubble_timer = random.uniform(0.15, 0.5)
            self.bubbles.append(Bubble(W - 40 + random.uniform(-4, 4), FLOOR_Y - 4, z=-180 + random.uniform(-6, 6)))
        for b in self.bubbles:
            b.update(dt)
        self.bubbles = [b for b in self.bubbles if b.alive][-200:]

        # Cleaning animation.
        if self.clean_anim >= 0:
            self.clean_anim += dt / 1.6
            if self.clean_anim >= 1:
                self.clean_anim = -1
                gained = 100 - tank.get("cleanliness")
                tank.set("cleanliness", 100.0)
                self.pellets = [p for p in self.pellets if p.on_floor_for == 0]
                self.grant_xp(10 if gained > 20 else 2)
                self.toast("Sparkling clean!")

        # Timers.
        self.bubble_timer -= dt
        for t in self.toasts:
            t[1] -= dt
        self.toasts = [t for t in self.toasts if t[1] > 0]
        self.talk_button.active = self.voice.is_listening
        self.save_timer -= dt
        if self.save_timer <= 0:
            self.save_timer = SAVE_EVERY
            tank.save()
        return energy

    # ---- rendering ---------------------------------------------------------------
    def draw(self, energy):
        if self.r3d:
            return self.draw_3d()
        c = self.canvas
        dirt = 1 - tank.get("cleanliness") / 100

        # Water: blend clean and dirty gradients.
        c.blit(self.water_clean, (0, 0))
        self.water_dirty.set_alpha(int(min(1.0, dirt * 1.15) * 255))
        c.blit(self.water_dirty, (0, 0))

        # Light rays.
        rays = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(5):
            x = 120 + i * 190 + math.sin(self.time * 0.3 + i) * 40
            pygame.draw.polygon(rays, (255, 255, 230, 18), [(x, WATER_TOP), (x + 60, WATER_TOP),
                                                            (x + 160, FLOOR_Y), (x + 40, FLOOR_Y)])
        c.blit(rays, (0, 0))

        # Decor behind the fish.
        art = self.art
        if art:
            pygame.draw.rect(c, (60, 50, 42), (0, FLOOR_Y + 6, W, H - FLOOR_Y))
            sprite, (ax, ay) = art.gravel
            c.blit(sprite, (-8 - ax, FLOOR_Y - 2 - ay))
        for item in tank.get("unlocked_decor"):
            if art and art.decor_sprite(item, self.time):
                sprite, (ax, ay) = art.decor_sprite(item, self.time)
                c.blit(sprite, (DECOR_X.get(item, W // 2) - ax, FLOOR_Y + 10 - ay))
            elif item in DECOR_DRAWERS:
                DECOR_DRAWERS[item](c, self.time)
        if not art:
            c.blit(self.gravel, (0, FLOOR_Y))
        for p in self.pellets:
            p.draw(c, art)
        self.fish.draw(c, energy, art)
        for b in self.bubbles:
            b.draw(c, art)

        # Floating murk when dirty.
        if dirt > 0.25:
            murk = pygame.Surface((W, H), pygame.SRCALPHA)
            n = int(len(self.murk) * (dirt - 0.25) / 0.75)
            for i, m in enumerate(self.murk[:n]):
                y = m.y + math.sin(self.time * 0.5 + i) * 6
                size = 2 + i % 3
                if art:
                    pygame.draw.rect(murk, (60, 80, 30, 90), (m.x, y, size * 2, size * 2))
                else:
                    pygame.draw.circle(murk, (60, 80, 30, 90), (m.x, y), size)
            c.blit(murk, (0, 0))

        # Water surface line.
        pts = [(x, WATER_TOP + math.sin(self.time * 2 + x * 0.03) * 3) for x in range(0, W + 20, 20)]
        pygame.draw.lines(c, (170, 220, 255), False, pts, 2)

        # Cleaning sponge sweep.
        if self.clean_anim >= 0:
            x = lerp(-80, W + 80, self.clean_anim)
            wipe = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.rect(wipe, (255, 255, 255, 40), (0, WATER_TOP, x, FLOOR_Y - WATER_TOP))
            c.blit(wipe, (0, 0))
            pygame.draw.rect(c, (250, 220, 70), (x - 30, H * 0.45 + math.sin(self.time * 12) * 60, 60, 38),
                             border_radius=8)
            pygame.draw.rect(c, (60, 160, 70), (x - 30, H * 0.45 + math.sin(self.time * 12) * 60, 60, 12),
                             border_radius=4)

        self.draw_speech_bubble(c)
        self.draw_hud(c)
        self.draw_chat_bar(c)

        # Scale canvas to the window.
        self.window.fill((0, 0, 0))
        view = self._view_rect()
        if view.size == (W, H):
            self.window.blit(c, view)
        else:
            self.window.blit(pygame.transform.smoothscale(c, view.size), view)
        pygame.display.flip()

    def draw_3d(self):
        """3D tank from the GPU renderer, with the 2D HUD layer composited on top."""
        from render3d.engine import FrameState
        c = self.canvas
        c.fill((0, 0, 0, 0))
        if self.clean_anim >= 0:           # sponge sweeping the front glass
            x = lerp(-80, W + 80, self.clean_anim)
            y = H * 0.45 + math.sin(self.time * 12) * 60
            pygame.draw.rect(c, (250, 220, 70), (x - 30, y, 60, 38), border_radius=8)
            pygame.draw.rect(c, (60, 160, 70), (x - 30, y, 60, 12), border_radius=4)
        self.draw_speech_bubble(c)
        self.draw_hud(c)
        self.draw_chat_bar(c)

        view = self._view_rect()
        wh = self.window.get_size()[1]
        gl_view = (view.x, wh - view.bottom, view.w, view.h)       # OpenGL counts y from the bottom
        f = self.fish
        self.r3d.render(gl_view, FrameState(
            time=self.time, fish_pos=(f.pos.x, f.pos.y), fish_facing=f.facing, fish_vel=(f.vel.x, f.vel.y),
            fish_scale=f.scale, fish_phase=self.fish_phase, dirt=1 - tank.get("cleanliness") / 100,
            unlocked=tank.get("unlocked_decor"),
            pellets=[(p.pos.x, p.pos.y) for p in self.pellets],
            bubbles=[(b.pos.x, b.pos.y, b.r, b.z) for b in self.bubbles],
            ui_rgba=pygame.image.tobytes(c, "RGBA", True)))
        pygame.display.flip()

    def draw_speech_bubble(self, c):
        if self.brain.is_thinking:
            text = "." * (1 + int(self.time * 3) % 3)
        elif self.bubble_timer > 0 or self.voice.is_speaking:
            text = self.bubble_text
        else:
            return
        if not text:
            return
        lines = wrap_text(text, self.font_bubble, 320)[:6]
        lh = self.font_bubble.get_linesize()
        bw = max(self.font_bubble.size(l)[0] for l in lines) + 28
        bh = lh * len(lines) + 18
        fx, fy = self.fish.pos
        rect = pygame.Rect(0, 0, bw, bh)
        rect.midbottom = (fx, fy - 60 * self.fish.scale)
        rect.clamp_ip(pygame.Rect(8, HUD_H + 8, W - 16, FLOOR_Y - HUD_H))
        pygame.draw.polygon(c, (250, 250, 255), [(rect.centerx - 10, rect.bottom - 2), (rect.centerx + 10, rect.bottom - 2),
                                                (fx, min(fy - 30, rect.bottom + 18))])
        pygame.draw.rect(c, (250, 250, 255), rect, border_radius=14)
        for i, line in enumerate(lines):
            c.blit(self.font_bubble.render(line, True, (25, 30, 45)), (rect.x + 14, rect.y + 9 + i * lh))

    def draw_bar(self, c, x, label, value, color):
        c.blit(self.font_small.render(label, True, UI_DIM), (x, 15))
        lx = x + self.font_small.size(label)[0] + 6
        pygame.draw.rect(c, (25, 35, 50), (lx, 17, 90, 12), border_radius=6)
        pygame.draw.rect(c, color, (lx, 17, int(90 * max(0, min(1, value))), 12), border_radius=6)
        return lx + 100

    def draw_hud(self, c):
        hud = pygame.Surface((W, HUD_H), pygame.SRCALPHA)
        hud.fill(UI_BG)
        c.blit(hud, (0, 0))
        for b in self.buttons:
            b.draw(c, self.font)

        hunger, clean, xp = tank.get("hunger"), tank.get("cleanliness"), tank.get("xp")
        x = W - 500
        x = self.draw_bar(c, x, "Fed", hunger / 100, lerp_color((220, 70, 60), (250, 190, 70), hunger / 100))
        x = self.draw_bar(c, x, "Clean", clean / 100, lerp_color((110, 140, 50), (80, 200, 255), clean / 100))
        x = self.draw_bar(c, x, f"Lv {tank.level}", (xp % XP_PER_LEVEL) / XP_PER_LEVEL, (180, 120, 255))

        for i, (text, left) in enumerate(self.toasts):
            surf = self.font_small.render(text, True, UI_TEXT)
            box = surf.get_rect(midbottom=(W // 2, H - CHAT_H - 40 - i * 26)).inflate(20, 8)
            bg = pygame.Surface(box.size, pygame.SRCALPHA)
            bg.fill((10, 18, 30, int(200 * min(1, left))))
            c.blit(bg, box)
            surf.set_alpha(int(255 * min(1, left)))
            c.blit(surf, surf.get_rect(center=box.center))

    def draw_chat_bar(self, c):
        bar = pygame.Surface((W, CHAT_H), pygame.SRCALPHA)
        bar.fill(UI_BG)
        c.blit(bar, (0, H - CHAT_H))
        box = pygame.Rect(12, H - CHAT_H + 8, W - 220, CHAT_H - 16)
        pygame.draw.rect(c, (20, 32, 48), box, border_radius=8)
        pygame.draw.rect(c, ACCENT, box, 1, border_radius=8)

        if self.input_text:
            text = self.input_text
            while self.font.size(text)[0] > box.w - 24 and len(text) > 1:
                text = text[1:]  # scroll: show the end of long messages
            surf = self.font.render(text, True, UI_TEXT)
        else:
            surf = self.font.render(f"Talk to {tank.get('name')}... (type and press Enter)", True, UI_DIM)
        c.blit(surf, (box.x + 10, box.centery - surf.get_height() // 2))
        if self.input_text and int(self.time * 2) % 2 == 0:
            cx = box.x + 12 + surf.get_width()
            pygame.draw.line(c, UI_TEXT, (cx, box.y + 7), (cx, box.bottom - 7), 2)

        if self.voice.is_listening:
            status, color = "Listening...", (255, 110, 110)
        elif self.brain.is_thinking:
            status, color = "Thinking...", (255, 210, 90)
        elif self.voice.is_speaking:
            status, color = "Speaking", (120, 230, 150)
        else:
            status, color = "Ready", UI_DIM
        pygame.draw.circle(c, color, (W - 190, H - CHAT_H // 2), 6)
        c.blit(self.font.render(status, True, color), (W - 176, H - CHAT_H // 2 - 11))

        if self.last_user_text and self.brain.is_thinking:
            you = self.font_small.render(f"You: {self.last_user_text[:110]}", True, UI_TEXT)
            c.blit(you, (16, H - CHAT_H - 22))

    # ---- main loop ----------------------------------------------------------------
    def run(self):
        running, frames = True, 0
        try:
            while running:
                dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
                if self.godot:
                    pygame.event.pump()
                    for msg in self.godot.poll():
                        if not self.handle_godot_message(msg):
                            running = False
                    if not self.godot.alive:
                        running = False
                else:
                    for e in pygame.event.get():
                        if not self.handle_pygame_event(e):
                            running = False
                energy = self.update(dt)
                if self.godot:
                    self.godot.send(self.godot_frame())
                else:
                    self.draw(energy)
                frames += 1
                if self.args.frames and frames >= self.args.frames:
                    running = False
            if self.args.screenshot and not self.godot:
                shot = self.canvas
                if self.r3d:
                    size = self.window.get_size()
                    shot = pygame.image.frombytes(self.r3d.ctx.screen.read(components=3), size, "RGB", True)
                pygame.image.save(shot, self.args.screenshot)
        finally:
            tank.save()
            if self.godot:
                if self.args.screenshot:          # testing: let Godot finish its screenshot first
                    self._wait_for_godot_screenshot()
                self.godot.close()
            pygame.quit()

    def _wait_for_godot_screenshot(self):
        deadline = time.time() + 180
        while self.godot.alive and time.time() < deadline:
            self.update(1 / FPS)
            self.godot.send(self.godot_frame())
            self.godot.poll()
            time.sleep(1 / FPS)


def _detect_vram_mb() -> int:
    """Graphics memory in MB (NVIDIA only; 0 if unknown). The launcher usually passes it in."""
    import shutil
    import subprocess
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0
    try:
        out = subprocess.run([exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return int(out.split()[0])
    except Exception:
        return 0


def parse_args():
    p = argparse.ArgumentParser(description="AI Betta Tank")
    p.add_argument("--display", type=int, default=int(os.environ.get("BETTA_DISPLAY", 0)),
                   help="monitor index to open on (0 = primary, 1 = second screen)")
    p.add_argument("--fullscreen", action="store_true", help="start fullscreen")
    p.add_argument("--size", default="960x540", help="window size, e.g. 1280x720")
    p.add_argument("--style", choices=["auto", "godot", "3d", "voxel", "classic"],
                   default=os.environ.get("BETTA_STYLE", "auto"),
                   help="auto (realistic Godot tank if installed, else 3d), godot, 3d (micro-voxel), "
                        "voxel (cube sprites) or classic (flat)")
    p.add_argument("--layout", choices=["auto", "landscape", "portrait", "wide"],
                   default=os.environ.get("BETTA_LAYOUT") or None,
                   help="tank shape in the realistic tank (default: last used, F6 to switch)")
    p.add_argument("--frames", type=int, default=0, help=argparse.SUPPRESS)       # testing: quit after N frames
    p.add_argument("--tts-test", default="", help=argparse.SUPPRESS)              # testing: write a voice sample
    p.add_argument("--screenshot", default="", help=argparse.SUPPRESS)            # testing: save last frame
    args = p.parse_args()
    w, h = (int(v) for v in args.size.lower().split("x"))
    args.size = (w, h)
    return args


def tts_test(path):
    """Build check: download the neural voice if needed and write every accent to one .wav."""
    import wave
    import numpy as np
    from core.personas import PERSONAS
    v = Voice(backend="none")
    from core.voice import _kokoro_paths
    if not _kokoro_paths():
        v._download_kokoro()
    chunks, rate = [], 24000
    for key, p in PERSONAS.items():
        tank.set("persona", key)
        samples, rate = v.synthesize(p["hello"])
        chunks.append(samples)
        print(f"[tts-test] {key}: {len(samples) / rate:.1f}s")
    audio = (np.clip(np.concatenate(chunks), -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(audio.tobytes())


if __name__ == "__main__":
    faulthandler.enable()          # print a traceback even if a graphics driver crashes
    if "--tts-test" in sys.argv:
        tts_test(parse_args().tts_test)
        sys.exit(0)
    TankApp(parse_args()).run()
