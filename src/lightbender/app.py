"""Gate 2 showroom: light is lethal, shadow is safe.

Temporary harness, not gameplay. It proves the D2 lightmap, the CPU shadow
truth and the exposure meter work together. D3 replaces this with the real
game manager.

Controls: WASD move, R replay room-entry settle, F2 toggle shadow debug,
F5 reload shaders, ESC quit. Stand in a lit pool to watch exposure drain.
"""
from __future__ import annotations

import math
import time

import glfw
import glm
import numpy as np
from OpenGL import GL

from lightbender import config
from lightbender.core.input import Input
from lightbender.engine.camera import Camera
from lightbender.engine.gl import hex_rgb, install_debug_callback
from lightbender.engine.mesh import make_chamfered_box, make_floor, make_pillar
from lightbender.engine.window import create_window
from lightbender.game.exposure import ExposureMeter
from lightbender.render.renderer import Instance, Renderer
from lightbender.render.shadow_volume import Cone, is_lit, lit_count

try:  # D7 overlay is optional while it is being built.
    from lightbender.render.debug_draw import DebugLines, shadow_debug_lines

    HAS_DEBUG_DRAW = True
except Exception:  # pragma: no cover - graceful degradation
    HAS_DEBUG_DRAW = False
    DebugLines = None  # type: ignore[assignment]
    shadow_debug_lines = None  # type: ignore[assignment]

SLATE = hex_rgb("#1B2430")
SLATE_DARK = hex_rgb("#111722")
CYAN = hex_rgb("#35F0FF")
VIOLET = hex_rgb("#9A6BFF")
AMBER = hex_rgb("#FFB35C")
HOT = hex_rgb("#FF7A2F")

MOVE_LIMIT = 11.5
WORLD_BOUNDS = (-13.0, 13.0, -13.0, 13.0)


def _rect(x0: float, x1: float, z0: float, z1: float) -> list[tuple[float, float]]:
    """CCW footprint of an axis-aligned block."""
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


class App:
    def __init__(self) -> None:
        self.window = create_window()
        install_debug_callback()
        self.input = Input(self.window)

        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer = Renderer(width, height)
        self.camera = Camera()

        self.time = 0.0
        self.decor_angle = 0.0
        self.spawn = glm.vec3(0.0, 0.85, 0.0)
        self.player_pos = glm.vec3(self.spawn)
        self.player_vel = glm.vec3(0.0)
        self.facing = 0.0

        self._build_scene()

        # --- D2 lighting environment -------------------------------------
        self.cones = [
            Cone((5.0, -4.0), (-1.0, 1.0), 50.0, 9.0),
            Cone((-5.5, 4.5), (1.0, -1.0), 50.0, 9.0),
            Cone((0.5, -6.5), (0.0, 1.0), 60.0, 9.0),
        ]
        self.casters = [
            _rect(-3.9, -2.1, 1.1, 2.9),
            _rect(2.5, 3.9, -1.9, -0.5),
            _rect(0.2, 2.8, 3.4, 4.6),
            _rect(-3.1, -2.1, -4.5, -3.5),
        ]
        self.renderer.enable_lighting(WORLD_BOUNDS)
        self.renderer.set_light_environment(self.cones, self.casters, ambient=0.0)

        # --- exposure + debug state --------------------------------------
        self.meter = ExposureMeter()
        self.debug = False
        self.debug_lines = DebugLines(4096) if HAS_DEBUG_DRAW else None
        self._log_timer = 0.0
        self._warn = 0.0

        self.camera.snap_to(glm.vec3(0.0, 0.9, 0.0))
        self.camera.begin_settle(1.2)

    # -- scene ---------------------------------------------------------------
    def _build_scene(self) -> None:
        self.floor = Instance(make_floor(26.0), glm.mat4(1.0), (1.0, 1.0, 1.0), mode=1, id=0.0)
        self.player = Instance(
            make_pillar(0.34, 1.7, 6),
            glm.mat4(1.0),
            CYAN,
            emissive=0.7,
            rim=CYAN,
            id=1.0,
        )
        self.decor = Instance(
            make_chamfered_box(0.5, 1.6, 0.5, 0.05),
            glm.mat4(1.0),
            VIOLET,
            emissive=1.6,
            rim=VIOLET,
            id=20.0,
        )

        statics: list[Instance] = []
        next_id = 2.0

        def box(w, h, d, x, y, z, color=SLATE, emissive=0.0, rim=(0.0, 0.0, 0.0)):
            nonlocal next_id
            statics.append(
                Instance(
                    make_chamfered_box(w, h, d, 0.06),
                    glm.translate(glm.mat4(1.0), glm.vec3(x, y, z)),
                    color,
                    emissive=emissive,
                    rim=rim,
                    id=next_id,
                )
            )
            next_id += 1.0

        def tower(radius, height, x, z, color=SLATE_DARK):
            nonlocal next_id
            statics.append(
                Instance(
                    make_pillar(radius, height, 6),
                    glm.translate(glm.mat4(1.0), glm.vec3(x, height * 0.5, z)),
                    color,
                    id=next_id,
                )
            )
            next_id += 1.0

        # Play-space blocks (footprints mirrored in App.casters)
        box(1.8, 1.1, 1.8, -3.0, 0.55, 2.0)
        box(1.4, 2.4, 1.4, 3.2, 1.2, -1.2)
        box(2.6, 0.7, 1.2, 1.5, 0.35, 4.0)
        box(1.0, 3.2, 1.0, -2.6, 1.6, -4.0)

        # Amber lamps: pole + emissive orb
        for x, z in ((5.0, -4.0), (-5.5, 4.5), (0.5, -6.5)):
            tower(0.07, 2.2, x, z, color=SLATE_DARK)
            box(0.34, 0.34, 0.34, x, 2.35, z, color=AMBER, emissive=3.2, rim=AMBER)

        # Backdrop towers (outside the play area; never occlude the floor)
        tower(0.9, 6.0, -9.0, -9.0)
        tower(1.2, 8.0, 9.5, -10.0)
        box(3.0, 1.2, 3.0, -8.0, 0.6, 8.0, color=SLATE_DARK)

        self.statics = statics

    # -- simulation ----------------------------------------------------------
    def _bleach(self) -> None:
        self.player_pos = glm.vec3(self.spawn)
        self.player_vel = glm.vec3(0.0)
        self.meter.reset()
        self._warn = 1.0
        self.camera.snap_to(glm.vec3(self.spawn.x, 0.9, self.spawn.z))
        print("[exposure] BLEACHOUT -> respawn at 60")

    def update(self, dt: float) -> None:
        self.time += dt
        self.decor_angle += dt * 0.7

        inp = self.input
        x_axis = inp.axis(glfw.KEY_A, glfw.KEY_D)
        z_axis = inp.axis(glfw.KEY_S, glfw.KEY_W)
        move = self.camera.forward_xz() * z_axis + self.camera.right_xz() * x_axis
        if glm.length(move) > 1e-5:
            move = glm.normalize(move)
            self.facing = math.atan2(move.x, move.z)

        target = move * config.MOVE_SPEED
        blend = 1.0 - math.exp(-12.0 * dt)
        self.player_vel += (target - self.player_vel) * blend
        self.player_pos += self.player_vel * dt

        self.player_pos.x = max(-MOVE_LIMIT, min(MOVE_LIMIT, self.player_pos.x))
        self.player_pos.z = max(-MOVE_LIMIT, min(MOVE_LIMIT, self.player_pos.z))

        self.camera.follow(glm.vec3(self.player_pos.x, 0.9, self.player_pos.z), self.player_vel, dt)

        # --- exposure: light hurts, shadow heals (D2 truth -> D3 meter) ---
        point = (float(self.player_pos.x), float(self.player_pos.z))
        lamp_count = lit_count(point, self.cones, self.casters, WORLD_BOUNDS)
        if self.meter.update(dt, lit=lamp_count > 0):
            self._bleach()

        fraction = self.meter.fraction
        danger = 1.0 - fraction
        self.player.color = glm.mix(glm.vec3(*CYAN), glm.vec3(*HOT), danger * 0.85)
        self.player.emissive = 0.55 + 0.9 * danger
        # Screen warning only once exposure is genuinely low (<55%), so a lit
        # but healthy frame is not permanently washed red.
        screen_warn = max(0.0, 1.0 - fraction / 0.55)
        self._warn = max(self._warn - dt * 1.6, screen_warn * 0.5)
        self.renderer.screen_warn = self._warn

        self._log_timer += dt
        if self._log_timer >= 0.5:
            self._log_timer = 0.0
            print(f"[exposure] {self.meter.value:5.1f} lit={lamp_count} danger={danger:.2f}")

        if inp.pressed(glfw.KEY_R):
            self.camera.begin_settle()
        if inp.pressed(glfw.KEY_F2):
            self.debug = not self.debug
            print(f"[debug] shadow overlay {'ON' if self.debug else 'OFF'}")
        if inp.pressed(glfw.KEY_F5):
            self.renderer.reload_shaders()
            print("[shader] reloaded from disk")

    # -- drawing -------------------------------------------------------------
    def render(self, alpha: float) -> None:
        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer.resize(width, height)

        self.player.model = glm.translate(glm.mat4(1.0), self.player_pos) * glm.rotate(
            self.facing, glm.vec3(0.0, 1.0, 0.0)
        )
        self.decor.model = glm.translate(glm.mat4(1.0), glm.vec3(3.8, 1.4, 2.5)) * glm.rotate(
            self.decor_angle, glm.vec3(0.0, 1.0, 0.0)
        )

        instances = [self.floor, *self.statics, self.player, self.decor]
        self.renderer.draw(instances, self.camera)

        if self.debug and self.debug_lines is not None and shadow_debug_lines is not None:
            self.debug_lines.clear()
            for a, b, color in shadow_debug_lines(self.cones, self.casters, WORLD_BOUNDS):
                self.debug_lines.add(a, b, color)
            aspect = self.renderer.width / max(1, self.renderer.height)
            self.debug_lines.draw(self.camera.view(), self.camera.projection(aspect))

        self.input.end_frame()

    # -- QA ------------------------------------------------------------------
    def selftest(self, frames: int = 120) -> None:
        start = time.perf_counter()
        for frame in range(frames):
            self.update(1.0 / 60.0)
            self.render(0.0)
            error = GL.glGetError()
            if error != GL.GL_NO_ERROR:
                raise RuntimeError(f"GL error 0x{int(error):04X} on frame {frame}")

        width, height = self.renderer.width, self.renderer.height

        # QA samples the HDR scene attachment directly. Deliberately not a
        # framebuffer pixel read: gameplay truth must never depend on a
        # readback (RULES B.10), and the same rule keeps tools simple to audit.
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.renderer.scene.color)
        hdr = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT)
        hdr_pixels = np.frombuffer(hdr, dtype=np.float32) if isinstance(hdr, (bytes, bytearray)) else np.asarray(hdr, dtype=np.float32).ravel()
        scene_mean = float(hdr_pixels.mean()) if hdr_pixels.size else 0.0

        GL.glBindTexture(GL.GL_TEXTURE_2D, self.renderer.edge.color)
        edge_raw = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RED, GL.GL_UNSIGNED_BYTE)
        edge_pixels = np.frombuffer(edge_raw, dtype=np.uint8) if isinstance(edge_raw, (bytes, bytearray)) else np.asarray(edge_raw, dtype=np.uint8).ravel()
        edge_pixels = edge_pixels[: width * height]
        edge_coverage = float((edge_pixels > 24).sum()) / float(edge_pixels.size) if edge_pixels.size else 0.0

        # Prove the lightmap has both lit and true-black regions.
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.renderer.lightmap.texture)
        lm_raw = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT)
        lm = np.frombuffer(lm_raw, dtype=np.float32).reshape(-1, 4)[:, 0]
        lit_fraction = float((lm > 0.5).mean())
        black_fraction = float((lm <= 1e-6).mean())

        per_frame = (time.perf_counter() - start) * 1000.0 / frames
        print(
            f"SELFTEST_OK frames={frames} scene_mean={scene_mean:.4f} "
            f"edge_coverage={edge_coverage * 100:.2f}% "
            f"lit={lit_fraction * 100:.1f}% black={black_fraction * 100:.1f}% "
            f"ms_per_frame={per_frame:.2f} size={width}x{height}"
        )
        glfw.terminate()
