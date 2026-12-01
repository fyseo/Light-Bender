"""Gate 3: the playable Room 1 slice.

Light is lethal, shadow is shelter, and the floor is the puzzle. The player
must slide the room's block into the beam before the corridor is survivable.

Controls: WASD move, mouse aim, LMB bolt, RMB grab/slide (wheel rotates while
holding), Space dash, R restart room, N skip room, F2 shadow overlay,
F3 shadow-sense cue, F5 reload shaders, ESC quit.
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
from lightbender.engine.mesh import (
    SHADOW_BODY_EYE_OFFSETS,
    Mesh,
    make_chamfered_box,
    make_floor,
    make_pillar,
    make_shadow_body,
)
from lightbender.engine.window import create_window
from lightbender.engine.text import TextRenderer
from lightbender.game.level import load_room
from lightbender.game.state import GameState, StateMachine
from lightbender.game.verbs import (
    aim_point,
    release_grab,
    step_player,
    try_bolt,
    try_dash,
    try_grab,
    try_rotate,
    update_bolts,
    update_grab,
)
from lightbender.game.world import World
from lightbender.render.renderer import Instance, Renderer

try:  # D7 overlay is optional if it is ever removed.
    from lightbender.render.debug_draw import DebugLines, shadow_debug_lines

    HAS_DEBUG_DRAW = True
except Exception:  # pragma: no cover - graceful degradation
    HAS_DEBUG_DRAW = False
    DebugLines = None  # type: ignore[assignment]
    shadow_debug_lines = None  # type: ignore[assignment]

CYAN = hex_rgb("#35F0FF")
VIOLET = hex_rgb("#9A6BFF")
AMBER = hex_rgb("#FFB35C")
HOT = hex_rgb("#FF7A2F")
SLATE = hex_rgb("#1B2430")
SLATE_DARK = hex_rgb("#111722")
CLOTH = hex_rgb("#2A3444")
EXIT_CYAN = hex_rgb("#7DF9FF")


class App:
    def __init__(self) -> None:
        self.window = create_window()
        install_debug_callback()
        self.input = Input(self.window)

        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer = Renderer(width, height)
        self.text = TextRenderer(width, height)
        self.camera = Camera()

        if not config.ROOM_SEQUENCE:
            raise RuntimeError("ROOM_SEQUENCE must contain at least one room")
        self.room_index = 0
        self.room_path = config.ROOM_DIR / config.ROOM_SEQUENCE[self.room_index]
        self.room = load_room(self.room_path)
        self.world = World(self.room)
        self.state = StateMachine()
        self.state.transition(GameState.PLAYING)

        self.time = 0.0
        self.room_card_time_left = config.ROOM_CARD_SECONDS
        self.debug = False
        self.debug_lines = DebugLines(4096) if HAS_DEBUG_DRAW else None
        self._grabbing = False
        self._bolt_flash = 0.0

        self.renderer.enable_lighting(self.room.bounds)
        self._sync_lighting(force=True)
        self._build_shared_scene()
        self._build_room_scene()

        self.camera.snap_to(self._focus())
        self.camera.begin_settle(1.2)

    # -- scene ---------------------------------------------------------------
    def _focus(self) -> glm.vec3:
        return glm.vec3(self.world.player.pos.x, 0.9, self.world.player.pos.z)

    def _build_shared_scene(self) -> None:
        """Meshes and instances that survive a room change."""
        self.player_mesh = Instance(
            make_shadow_body(),
            glm.mat4(1.0),
            CLOTH,
            emissive=0.05,
            rim=CYAN,
            id=900.0,
        )
        eye_mesh = make_pillar(0.022, 0.03, 6)
        self.player_eyes = [
            Instance(
                eye_mesh,
                glm.mat4(1.0),
                CYAN,
                emissive=2.6,
                rim=CYAN,
                id=901.0 + index,
            )
            for index in range(len(SHADOW_BODY_EYE_OFFSETS))
        ]
        self.bolt_mesh = make_pillar(0.07, 0.16, 6)
        # Every lamp shares one pole and one orb; only the transforms differ.
        self.lamp_pole_mesh = make_pillar(0.07, 2.2, 6)
        self.lamp_orb_mesh = make_pillar(0.22, 0.34, 8)
        # Room-owned meshes are freed when the sequence advances to a new room.
        self._room_meshes: list[Mesh] = []

    def _track_mesh(self, mesh: Mesh) -> Mesh:
        self._room_meshes.append(mesh)
        return mesh

    def _build_room_scene(self) -> None:
        """Rebuild room-owned instances and free the previous room's meshes."""
        for mesh in self._room_meshes:
            mesh.destroy()
        self._room_meshes = []

        span = self.room.bounds[1] - self.room.bounds[0] + 2.0
        self.floor = Instance(
            self._track_mesh(make_floor(span)),
            glm.mat4(1.0),
            (1.0, 1.0, 1.0),
            mode=1,
            id=0.0,
        )

        self.wall_instances: list[Instance] = []
        for index, wall in enumerate(self.room.walls):
            self.wall_instances.append(
                Instance(
                    self._track_mesh(make_chamfered_box(wall.w, wall.h, wall.d, 0.05)),
                    glm.translate(glm.mat4(1.0), glm.vec3(wall.x, wall.h * 0.5, wall.z)),
                    SLATE,
                    id=10.0 + index,
                )
            )

        self.block_instances: list[Instance] = []
        for block in self.world.blocks:
            self.block_instances.append(
                Instance(
                    self._track_mesh(
                        make_chamfered_box(block.size[0], 1.0, block.size[1], 0.06)
                    ),
                    glm.mat4(1.0),
                    VIOLET,
                    emissive=0.10,
                    rim=VIOLET,
                    id=200.0 + block.id,
                )
            )

        self.lamp_poles: list[Instance] = []
        self.lamp_orbs: list[Instance] = []
        for lamp in self.world.lamps:
            self.lamp_poles.append(
                Instance(
                    self.lamp_pole_mesh,
                    glm.translate(glm.mat4(1.0), glm.vec3(lamp.pos.x, 1.1, lamp.pos.z)),
                    SLATE_DARK,
                    id=300.0 + lamp.id,
                )
            )
            self.lamp_orbs.append(
                Instance(
                    self.lamp_orb_mesh,
                    glm.translate(glm.mat4(1.0), glm.vec3(lamp.pos.x, 2.35, lamp.pos.z)),
                    AMBER,
                    emissive=4.0,
                    rim=AMBER,
                    id=400.0 + lamp.id,
                )
            )

        self.exit_disc = Instance(
            self._track_mesh(make_pillar(self.room.exit.radius, 0.06, 24)),
            glm.translate(
                glm.mat4(1.0), glm.vec3(self.room.exit.x, 0.03, self.room.exit.z)
            ),
            EXIT_CYAN,
            emissive=1.4,
            rim=EXIT_CYAN,
            id=950.0,
        )

    # -- rooms ---------------------------------------------------------------
    def _load_room(self, index: int) -> None:
        """Load `config.ROOM_SEQUENCE[index]` and rebuild its world and visuals."""
        if not 0 <= index < len(config.ROOM_SEQUENCE):
            raise IndexError(
                f"room index {index} outside 0..{len(config.ROOM_SEQUENCE) - 1}"
            )
        self.room_index = index
        self.room_path = config.ROOM_DIR / config.ROOM_SEQUENCE[index]
        self.room = load_room(self.room_path)
        self.world = World(self.room)
        self._grabbing = False
        self._bolt_flash = 0.0
        self.room_card_time_left = config.ROOM_CARD_SECONDS
        self.renderer.screen_warn = 0.0
        self.renderer.hud_show = 1.0
        self.renderer.hud_exposure = self.world.player.meter.fraction
        self.renderer.hud_dash = 1.0
        self.renderer.reticle = (0.0, 0.0)
        self.renderer.reticle_blocked = 0.0
        self.renderer.enable_lighting(self.room.bounds)
        self._sync_lighting(force=True)
        self._build_room_scene()
        self.camera.snap_to(self._focus())
        self.camera.begin_settle(1.2)

    def _advance_room(self) -> None:
        """Enter the next room, or finish the sequence with VICTORY."""
        cleared = self.room.name
        next_index = self.room_index + 1
        if next_index >= len(config.ROOM_SEQUENCE):
            self.renderer.hud_show = 0.0
            self.renderer.screen_warn = 0.0
            self.state.transition(GameState.VICTORY)
            print(f"[room] sequence complete after {cleared}")
            return
        self._load_room(next_index)
        self.state.transition(GameState.PLAYING)
        print(
            f"[room] cleared {cleared} -> {self.room.name} "
            f"({next_index + 1}/{len(config.ROOM_SEQUENCE)})"
        )

    def _skip_room(self) -> None:
        """Debug: jump to the next room without solving this one."""
        if self.room_index + 1 >= len(config.ROOM_SEQUENCE):
            print("[room] already at the last room")
            return
        self._advance_room()

    # -- lighting ------------------------------------------------------------
    def _sync_lighting(self, force: bool = False) -> None:
        changed = self.world.lights_changed()
        if force or changed:
            self.renderer.set_light_environment(
                self.world.cones(), self.world.casters(), ambient=0.0
            )

    # -- simulation ----------------------------------------------------------
    def _restart(self, keep_state: bool = False) -> None:
        # Rebuild from immutable room data so bleachout and manual restart both
        # clear block placement, lamp timers, bolts, held state, and cooldowns.
        self.world = World(self.room)
        self.world.player.meter.reset(config.EXPOSURE_RESPAWN)
        self._grabbing = False
        self.room_card_time_left = 0.0
        self.renderer.screen_warn = 0.0
        self.renderer.hud_show = 1.0
        self.renderer.hud_exposure = self.world.player.meter.fraction
        self.renderer.hud_dash = 1.0
        self.renderer.reticle = (0.0, 0.0)
        self.renderer.reticle_blocked = 0.0
        self._sync_lighting(force=True)
        self.camera.snap_to(self._focus())
        if not keep_state:
            self.state.transition(GameState.PLAYING)

    def _bleach(self) -> None:
        if self.state.state is not GameState.PLAYING:
            return
        self.state.transition(GameState.DEAD)
        print("[exposure] BLEACHOUT")

    def update(self, dt: float) -> None:
        self.time += dt
        self._bolt_flash = max(0.0, self._bolt_flash - dt * 2.0)
        if self.state.state is not GameState.VICTORY:
            self.room_card_time_left = max(0.0, self.room_card_time_left - dt)

        if self.state.state is GameState.DEAD:
            self.state.update(dt)
            if self.state.dead_time >= 1.5:
                self._restart(keep_state=True)
                self.state.transition(GameState.PLAYING)
                print("[exposure] respawn at 60")
            self._update_camera(dt)
            self.input.end_frame()
            return

        if self.state.state is GameState.VICTORY:
            if self.input.pressed(glfw.KEY_R):
                self._restart(keep_state=True)
                self.state.transition(GameState.PLAYING)
            self.input.end_frame()
            return

        if not self.state.accepts_input:
            self.input.end_frame()
            return

        world = self.world
        player = world.player
        width, height = glfw.get_framebuffer_size(self.window)
        aim = aim_point(self.camera, self.input.mouse, (width, height))

        # --- movement ------------------------------------------------------
        x_axis = self.input.axis(glfw.KEY_A, glfw.KEY_D)
        z_axis = self.input.axis(glfw.KEY_S, glfw.KEY_W)
        move = self.camera.forward_xz() * z_axis + self.camera.right_xz() * x_axis
        if glm.length(move) > 1e-5:
            move = glm.normalize(move)

        if self.input.pressed(glfw.KEY_SPACE):
            direction = move if glm.length(move) > 0.1 else glm.vec3(
                math.sin(player.facing), 0.0, math.cos(player.facing)
            )
            if not try_dash(world, direction):
                self._bolt_flash = 1.0
                print("[dash] fizzle: no dark landing")

        step_player(world, dt, move)

        # --- interaction ---------------------------------------------------
        if self.input.mouse_pressed(glfw.MOUSE_BUTTON_LEFT) and aim is not None:
            bolt = try_bolt(world, aim)
            if bolt is not None:
                self._bolt_flash = 0.6

        if self.input.mouse_pressed(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
            if try_grab(world, aim) is not None:
                self._grabbing = True

        if self._grabbing:
            if self.input.mouse_down(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
                update_grab(world, aim, dt)
            else:
                release_grab(world)
                self._grabbing = False

        notches = int(round(self.input.scroll))
        if notches and self._grabbing:
            try_rotate(world, notches)

        update_bolts(world, dt)

        # --- lamps + lighting ----------------------------------------------
        for lamp in world.lamps:
            lamp.update(dt, world)
        self._sync_lighting()

        # --- exposure -------------------------------------------------------
        lit = world.is_lit_at(player.pos.x, player.pos.z)
        if player.meter.update(dt, lit=lit):
            self._bleach()

        fraction = player.meter.fraction
        danger = 1.0 - fraction
        eye_color = glm.mix(glm.vec3(*CYAN), glm.vec3(*HOT), danger * 0.85)
        for eye in self.player_eyes:
            eye.color = tuple(eye_color)
            eye.emissive = 2.2 + 1.6 * danger

        screen_warn = max(0.0, 1.0 - fraction / 0.55)
        self.renderer.screen_warn = max(0.0, screen_warn * 0.5)
        self.renderer.hud_show = 1.0
        self.renderer.hud_exposure = fraction
        dash_ready = (
            1.0
            if player.dash_cooldown <= 0.0
            else 1.0 - player.dash_cooldown / config.DASH_COOLDOWN
        )
        self.renderer.hud_dash = max(0.0, min(1.0, dash_ready))
        self.renderer.reticle = (self.input.mouse[0], height - self.input.mouse[1])
        self.renderer.reticle_blocked = 1.0 if (aim is not None and world.is_lit_at(*aim)) else 0.0

        # --- exit + room skip -----------------------------------------------
        # N takes precedence over reaching an exit in the same frame so one
        # input/update can never advance two rooms.
        room_index_before_skip = self.room_index
        if self.input.pressed(glfw.KEY_N):
            self._skip_room()
        skipped_room = self.room_index != room_index_before_skip
        if not skipped_room and world.at_exit() and not lit:
            self._advance_room()

        # --- meta keys ------------------------------------------------------
        if self.input.pressed(glfw.KEY_R):
            self._restart()
        if self.input.pressed(glfw.KEY_F2):
            self.debug = not self.debug
        if self.input.pressed(glfw.KEY_F3):
            self.renderer.sense_enabled = not self.renderer.sense_enabled
            print(
                f"[render] shadow sense {'on' if self.renderer.sense_enabled else 'off'}"
            )
        if self.input.pressed(glfw.KEY_F5):
            self.renderer.reload_shaders()
            print("[shader] reloaded from disk")

        self._update_camera(dt)
        self.input.end_frame()

    def _update_camera(self, dt: float) -> None:
        player = self.world.player
        self.camera.follow(
            glm.vec3(player.pos.x, 0.9, player.pos.z), player.velocity, dt
        )

    # -- drawing -------------------------------------------------------------
    def _sync_visuals(self) -> None:
        world = self.world
        player = world.player
        self.renderer.sense_pos = glm.vec2(player.pos.x, player.pos.z)
        player_xform = glm.translate(glm.mat4(1.0), player.pos) * glm.rotate(
            player.facing, glm.vec3(0.0, 1.0, 0.0)
        )
        self.player_mesh.model = player_xform
        for eye, offset in zip(self.player_eyes, SHADOW_BODY_EYE_OFFSETS):
            eye.model = player_xform * glm.translate(
                glm.mat4(1.0), glm.vec3(*offset)
            )

        for instance, block in zip(self.block_instances, world.blocks):
            instance.model = glm.translate(
                glm.mat4(1.0), glm.vec3(block.pos.x, 0.5, block.pos.z)
            ) * glm.rotate(block.angle, glm.vec3(0.0, 1.0, 0.0))

        for orbit, lamp in zip(self.lamp_orbs, world.lamps):
            if lamp.shatter_left > 0.0:
                level = 0.10 if lamp.shatter_left > config.LAMP_FLICKER_TIME else 0.5
                orbit.emissive = 0.15 + 0.5 * abs(
                    math.sin(self.time * 40.0)
                ) * level
            else:
                orbit.emissive = 3.6 + 0.5 * math.sin(self.time * 2.2)

        pulse = 0.9 + 0.35 * math.sin(self.time * 2.6)
        self.exit_disc.emissive = 1.1 + 0.5 * pulse + self._bolt_flash * 2.0
        self.exit_disc.color = EXIT_CYAN

    def render(self, alpha: float) -> None:
        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer.resize(width, height)
        self._sync_visuals()

        bolt_instances = [
            Instance(
                self.bolt_mesh,
                glm.translate(
                    glm.mat4(1.0),
                    glm.vec3(bolt.pos.x, 0.02, bolt.pos.z),
                ),
                CYAN,
                emissive=2.2,
                rim=CYAN,
                id=600.0 + bolt.id,
            )
            for bolt in self.world.bolts
            if bolt.alive
        ]
        instances = [
            self.floor,
            *self.wall_instances,
            *self.block_instances,
            *self.lamp_poles,
            *self.lamp_orbs,
            self.exit_disc,
            *bolt_instances,
            self.player_mesh,
            *self.player_eyes,
        ]
        self.renderer.draw(instances, self.camera)

        if self.debug and self.debug_lines is not None and shadow_debug_lines is not None:
            self.debug_lines.clear()
            for a, b, color in shadow_debug_lines(
                self.world.cones(), self.world.casters(), self.room.bounds
            ):
                self.debug_lines.add(a, b, color)
            aspect = self.renderer.width / max(1, self.renderer.height)
            self.debug_lines.draw(self.camera.view(), self.camera.projection(aspect))

        self.text.resize(width, height)
        card_color = hex_rgb("#DCE4E8")
        if self.state.state is GameState.VICTORY:
            self._draw_centered_text("SEQUENCE COMPLETE", height * 0.53, 4, card_color)
            self._draw_centered_text(
                "R TO RESTART FINAL ROOM", height * 0.53 - 46.0, 3,
                tuple(channel * 0.75 for channel in card_color),
            )
        elif self.room_card_time_left > 0.0:
            fade = min(1.0, self.room_card_time_left / 0.45)
            color = tuple(channel * fade for channel in card_color)
            room_count = len(config.ROOM_SEQUENCE)
            self._draw_right_aligned_text(
                f"ROOM {self.room_index + 1:02d}/{room_count:02d}", 27.0, 3, color
            )
            self._draw_right_aligned_text(self.room.name.upper(), 68.0, 5, color)

    def _draw_right_aligned_text(
        self,
        text: str,
        y: float,
        size: int,
        color: tuple[float, float, float],
    ) -> None:
        """Draw one bitmap-font line aligned to the lower-right safe margin."""
        advance = 6 * size
        x = max(0.0, self.text.width - len(text) * advance - 32.0)
        self.text.draw(text, x, y, size, color)

    def _draw_centered_text(
        self,
        text: str,
        y: float,
        size: int,
        color: tuple[float, float, float],
    ) -> None:
        """Draw one bitmap-font line horizontally centred in the window."""
        advance = 6 * size
        x = max(0.0, (self.text.width - len(text) * advance) * 0.5)
        self.text.draw(text, x, y, size, color)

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

        # QA reads the HDR attachment, never a framebuffer pixel (RULES B.10).
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.renderer.scene.color)
        hdr = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT)
        hdr_pixels = np.frombuffer(hdr, dtype=np.float32) if isinstance(hdr, (bytes, bytearray)) else np.asarray(hdr, dtype=np.float32).ravel()
        scene_mean = float(hdr_pixels.mean()) if hdr_pixels.size else 0.0

        GL.glBindTexture(GL.GL_TEXTURE_2D, self.renderer.edge.color)
        edge_raw = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RED, GL.GL_UNSIGNED_BYTE)
        edge_pixels = np.frombuffer(edge_raw, dtype=np.uint8) if isinstance(edge_raw, (bytes, bytearray)) else np.asarray(edge_raw, dtype=np.uint8).ravel()
        edge_pixels = edge_pixels[: width * height]
        edge_coverage = float((edge_pixels > 24).sum()) / float(edge_pixels.size) if edge_pixels.size else 0.0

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
        self.text.destroy()
        glfw.terminate()
