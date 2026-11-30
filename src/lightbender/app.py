"""Gate 1 showroom scene. Owner: D0 Manager.

This is a temporary harness, not gameplay: it exists to prove the camera,
procedural geometry, edge pass, bloom and tonemap work together. D3 replaces it
with the real game manager.

Controls: WASD move, R replay room-entry settle, ESC quit.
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
from lightbender.render.renderer import Instance, Renderer

SLATE = hex_rgb("#1B2430")
SLATE_DARK = hex_rgb("#111722")
CYAN = hex_rgb("#35F0FF")
VIOLET = hex_rgb("#9A6BFF")
AMBER = hex_rgb("#FFB35C")

MOVE_LIMIT = 11.5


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
        self.player_pos = glm.vec3(0.0, 0.85, 0.0)
        self.player_vel = glm.vec3(0.0)
        self.facing = 0.0

        self._build_scene()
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

        # Play-space blocks (low walls, readable floor)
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

        if inp.pressed(glfw.KEY_R):
            self.camera.begin_settle()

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
        self.input.end_frame()

    # -- QA ------------------------------------------------------------------
    def selftest(self, frames: int = 90) -> None:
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

        per_frame = (time.perf_counter() - start) * 1000.0 / frames
        print(
            f"SELFTEST_OK frames={frames} scene_mean={scene_mean:.4f} "
            f"edge_coverage={edge_coverage * 100:.2f}% "
            f"ms_per_frame={per_frame:.2f} size={width}x{height}"
        )
        glfw.terminate()
