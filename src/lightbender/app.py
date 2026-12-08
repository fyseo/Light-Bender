"""Light-Bender: The Last Lighthouse.

Light is lethal, shadow is shelter, and the floor is the puzzle. The player
uses shadow, rotation, bolt, and dash mechanics to cross five evolving rooms.

Controls: WASD move, mouse aim, LMB bolt, RMB grab/slide (wheel rotates while
holding), Space dash, P pause (Enter resumes/dismisses title), R restart room,
N skip room, G god mode, F2 diagnostic overlay, F3 shadow-sense cue, F4 backdrop
fog toggle, F5 reload room and shaders, M mute audio, ESC quit.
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
    Mesh,
    make_bolt_mesh,
    make_chamfered_box,
    make_floor,
    make_pillar,
    make_scarf_segment,
    make_shadow_body,
    make_shadow_cloak_pool,
    make_shadow_shard,
)
from lightbender.engine.window import create_window
from lightbender.engine.audio import Audio
from lightbender.engine.text import TextRenderer
from lightbender.game.level import load_room
from lightbender.game.hud import (
    EXPOSURE_RING_MAX_RADIUS,
    EXPOSURE_RING_WIDTH,
    HudFrame,
    HudState,
    ScreenRect,
    build_hud_frame,
)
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
CLOTH = hex_rgb("#05070B")
ASH_SILVER = hex_rgb("#D4DCE6")
SHADOW_RIM = ASH_SILVER
EYE_GREY = ASH_SILVER
BOLT_CORE = hex_rgb("#9EE4F5")
BOLT_TRAIL = hex_rgb("#1F2C3D")
EXIT_CYAN = hex_rgb("#7DF9FF")


def _make_hud_ring_mesh(segments: int = 64) -> Mesh:
    vertices: list[tuple[float, ...]] = []
    indices: list[int] = []
    # Ultra-thin Monument Valley ring silhouette.
    inner_radius = 1.0 - (EXPOSURE_RING_WIDTH * 0.65) / EXPOSURE_RING_MAX_RADIUS
    for index in range(segments):
        angle = math.tau * index / segments
        cosine, sine = math.cos(angle), math.sin(angle)
        vertices.extend(
            (
                (cosine, 0.0, sine, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
                (
                    inner_radius * cosine,
                    0.0,
                    inner_radius * sine,
                    0.0,
                    1.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    1.0,
                ),
            )
        )
    for index in range(segments):
        outer = 2 * index
        inner = outer + 1
        next_outer = 2 * ((index + 1) % segments)
        next_inner = next_outer + 1
        indices.extend(
            (outer, next_inner, next_outer, outer, inner, next_inner)
        )
    return Mesh(vertices, indices, name="exposure_ring")


class App:
    def __init__(self) -> None:
        self.window = create_window()
        install_debug_callback()
        self.input = Input(self.window)

        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer = Renderer(width, height)
        self.renderer.hud_show = 0.0
        self.text = TextRenderer(width, height)
        self.audio = Audio()
        self.audio.start_ambient()
        self._closed = False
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
        self.title_card_time_left = 3.2
        self.debug = False
        self.god_mode = False
        self._fps_started = time.perf_counter()
        self._fps_frames = 0
        self._fps = 0.0
        self.debug_lines = DebugLines(4096) if HAS_DEBUG_DRAW else None
        self._grabbing = False
        self._bolt_flash = 0.0
        self._dash_fizzle_flash = 0.0
        self._dash_trail: list[tuple[float, float, float, float]] = []
        self._idle_time = 0.0
        self._aim_facing = 0.0
        self._player_lit = False
        # 5-segment physics trailing scarf chain: list of [x, y, z]
        self._scarf_nodes: list[list[float]] = []
        # Brief fading floor-wake ripples behind movement: (x, z, yaw, life)
        self._move_wake: list[tuple[float, float, float, float]] = []
        self._wake_accum = 0.0

        self.renderer.enable_lighting(self.room.bounds)
        self._apply_room_backdrop()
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
        self.hud_ring_mesh = _make_hud_ring_mesh()
        self.hud_ring_instance = Instance(
            self.hud_ring_mesh,
            glm.mat4(1.0),
            EYE_GREY,
            emissive=0.75,
            rim=SHADOW_RIM,
            id=980.0,
        )
        self.hud_core_mesh = make_chamfered_box(0.12, 0.08, 0.08, 0.01)
        self.hud_core_instances = [
            Instance(
                self.hud_core_mesh,
                glm.mat4(1.0),
                CYAN,
                emissive=2.0,
                rim=CYAN,
                id=985.0 + index,
            )
            for index in range(3)
        ]
        self._shadow_body_mesh = make_shadow_body()
        self.player_mesh = Instance(
            self._shadow_body_mesh,
            glm.mat4(1.0),
            CLOTH,
            emissive=0.0,
            rim=ASH_SILVER,
            id=900.0,
            mode=3,
        )
        self.player_cloak_pool = Instance(
            make_shadow_cloak_pool(),
            glm.mat4(1.0),
            CLOTH,
            emissive=0.0,
            rim=ASH_SILVER,
            id=904.0,
            mode=2,
        )
        # 3-tier tattered old cape draped from shoulders to floor hem.
        self._scarf_mesh = make_scarf_segment()
        self.player_scarf = [
            Instance(
                self._scarf_mesh,
                glm.mat4(1.0),
                CLOTH,
                emissive=0.0 if index == 0 else (0.18 if index == 1 else 0.42),
                rim=ASH_SILVER,
                id=905.0,
                mode=3,
            )
            for index in range(3)
        ]
        # Flat floor-hugging wake ripple mesh (no floating mid-air shards).
        self._shard_mesh = make_shadow_shard()
        self.player_shards: list[Instance] = []
        self.player_eyes: list[Instance] = []
        self.bolt_mesh = make_bolt_mesh()
        self.bolt_trail_mesh = make_pillar(0.052, 0.08, 6)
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

        xmin, xmax, zmin, zmax = self.room.bounds
        # Match room bounds cleanly so no black floor shelf protrudes past the
        # perimeter walls into the surrounding basin water.
        span_x = xmax - xmin
        span_z = zmax - zmin
        center_x = (xmin + xmax) * 0.5
        center_z = (zmin + zmax) * 0.5
        self.floor = Instance(
            self._track_mesh(make_floor(span_x, span_z, center_x, center_z)),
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
        self._dash_fizzle_flash = 0.0
        self._dash_trail.clear()
        self._move_wake.clear()
        self._scarf_nodes.clear()
        self._idle_time = 0.0
        self.room_card_time_left = config.ROOM_CARD_SECONDS
        self.renderer.screen_warn = 0.0
        self.renderer.hud_show = 0.0
        self.renderer.reticle = (0.0, 0.0)
        self.renderer.reticle_blocked = 0.0
        self.renderer.enable_lighting(self.room.bounds)
        self._apply_room_backdrop()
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
        self.audio.on_room_transition()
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

    def _apply_room_backdrop(self) -> None:
        """Push the current room's backdrop fog and wall-top height to the renderer."""
        b = self.room.backdrop
        wall_top = max((w.h for w in self.room.walls), default=config.WALL_HEIGHT)
        self.renderer.set_backdrop_fog(b.fog_start, b.fog_end, b.wall_fade, wall_top)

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
        self._dash_fizzle_flash = 0.0
        self._dash_trail.clear()
        self._move_wake.clear()
        self._scarf_nodes.clear()
        self._idle_time = 0.0
        self.room_card_time_left = 0.0
        self.renderer.screen_warn = 0.0
        self.renderer.hud_show = 0.0
        self.renderer.reticle = (0.0, 0.0)
        self.renderer.reticle_blocked = 0.0
        self._sync_lighting(force=True)
        self.camera.snap_to(self._focus())
        if not keep_state:
            self.state.transition(GameState.PLAYING)

    def _bleach(self) -> None:
        if self.state.state is not GameState.PLAYING:
            return
        self.audio.play("hurt")
        self.audio.play("bleach")
        self.audio.duck_ambient()
        self.state.transition(GameState.DEAD)
        print("[exposure] BLEACHOUT")

    def update(self, dt: float) -> None:
        self.time += dt
        self._bolt_flash = max(0.0, self._bolt_flash - dt * 2.0)
        self._dash_fizzle_flash = max(0.0, self._dash_fizzle_flash - dt)
        if self._dash_trail:
            self._dash_trail = [
                (tx, tz, tf, tlife - dt)
                for tx, tz, tf, tlife in self._dash_trail
                if tlife - dt > 0.0
            ]
        if self._move_wake:
            self._move_wake = [
                (wx, wz, wyaw, wlife - dt)
                for wx, wz, wyaw, wlife in self._move_wake
                if wlife - dt > 0.0
            ]
        if self.state.state is not GameState.VICTORY:
            self.room_card_time_left = max(0.0, self.room_card_time_left - dt)
        self.title_card_time_left = max(0.0, self.title_card_time_left - dt)

        if self.input.pressed(glfw.KEY_G):
            self.god_mode = not self.god_mode
            print(f"[debug] god mode {'on' if self.god_mode else 'off'}")
        if (
            self.title_card_time_left > 0.0
            and self.input.pressed(glfw.KEY_ENTER)
        ):
            self.title_card_time_left = 0.0
        if self.input.pressed(glfw.KEY_M):
            muted = self.audio.toggle_mute()
            print(f"[audio] {'muted' if muted else 'unmuted'}")
        if self.input.pressed(glfw.KEY_N):
            self._skip_room()
            self.input.end_frame()
            return
        if self.input.pressed(glfw.KEY_F5):
            self._load_room(self.room_index)
            self.renderer.reload_shaders()
            if not self.state.accepts_input:
                self.state.transition(GameState.PLAYING)
            print("[reload] room and shaders reloaded from disk")
            self.input.end_frame()
            return
        if self.input.pressed(glfw.KEY_R) and self.state.state is not GameState.TITLE:
            self._restart()
            self.input.end_frame()
            return
        if self.input.pressed(glfw.KEY_P):
            if self.state.state is GameState.PLAYING:
                self.state.transition(GameState.PAUSED)
            elif self.state.state is GameState.PAUSED:
                self.state.transition(GameState.PLAYING)
            self.input.end_frame()
            return
        if (
            self.state.state is GameState.PAUSED
            and self.input.pressed(glfw.KEY_ENTER)
        ):
            self.state.transition(GameState.PLAYING)
            self.input.end_frame()
            return

        if self.state.state is GameState.PAUSED:
            self.input.end_frame()
            return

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
            if glm.length(move) > 0.1:
                direction = move
            elif aim is not None and math.hypot(aim[0] - player.pos.x, aim[1] - player.pos.z) > 0.25:
                direction = glm.normalize(
                    glm.vec3(aim[0] - player.pos.x, 0.0, aim[1] - player.pos.z)
                )
            else:
                direction = glm.vec3(math.sin(player.facing), 0.0, math.cos(player.facing))
            if try_dash(world, direction):
                self.audio.play("dash")
                self._dash_trail.append((float(player.pos.x), float(player.pos.z), float(player.facing), 0.24))
            else:
                self._dash_fizzle_flash = 0.28
                print("[dash] fizzle: no dark landing")

        dash_was_active = player.dash_left > 0.0
        if dash_was_active:
            self._dash_trail.append((float(player.pos.x), float(player.pos.z), float(player.facing), 0.20))
            if len(self._dash_trail) > 6:
                self._dash_trail = self._dash_trail[-6:]
        step_player(world, dt, move)
        if dash_was_active and player.dash_left <= 0.0:
            self.audio.play("land")

        # --- interaction ---------------------------------------------------
        if self.input.mouse_pressed(glfw.MOUSE_BUTTON_LEFT) and aim is not None:
            bolt = try_bolt(world, aim)
            if bolt is not None:
                self.audio.play("bolt")
                self._bolt_flash = 0.6

        if self.input.mouse_pressed(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
            if try_grab(world, aim) is not None:
                self._grabbing = True
                self.audio.play("grab")

        if self._grabbing:
            if self.input.mouse_down(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
                update_grab(world, aim, dt)
            else:
                release_grab(world)
                self._grabbing = False

        notches = int(round(self.input.scroll))
        if notches and self._grabbing:
            if try_rotate(world, notches):
                self.audio.play("rotate")

        lamp_states = {lamp.id: lamp.shatter_left for lamp in world.lamps}
        update_bolts(world, dt)
        if any(
            lamp_states[lamp.id] <= 0.0 < lamp.shatter_left
            for lamp in world.lamps
        ):
            self.audio.play("shatter")
        # --- lamps + lighting ----------------------------------------------
        shatter_times = {lamp.id: lamp.shatter_left for lamp in world.lamps}
        for lamp in world.lamps:
            lamp.update(dt, world)
        if any(
            shatter_times[lamp.id] > 0.0 and lamp.shatter_left <= 0.0
            for lamp in world.lamps
        ):
            self.audio.play("relight")
        self._sync_lighting()

        # --- exposure -------------------------------------------------------
        lit = world.is_lit_at(player.pos.x, player.pos.z)
        if self.god_mode:
            player.meter.value = config.EXPOSURE_MAX
            player.meter.bleached = False
        elif player.meter.update(dt, lit=lit):
            self._bleach()

        self._player_lit = bool(lit)
        fraction = player.meter.fraction
        danger = 1.0 - fraction
        fizzle = min(1.0, self._dash_fizzle_flash / 0.28)
        self.renderer.player_danger = danger
        self.renderer.player_lit = 1.0 if lit else 0.0

        # Aim-tracking crest orientation (leans toward cursor while scarf trails movement).
        if aim is not None and math.hypot(aim[0] - player.pos.x, aim[1] - player.pos.z) > 0.2:
            self._aim_facing = math.atan2(aim[0] - player.pos.x, aim[1] - player.pos.z)
        else:
            self._aim_facing = float(player.facing)

        # Idle timer (sinks smoothly into the floor after ~0.45 s still in shadow).
        spd = math.hypot(float(player.velocity.x), float(player.velocity.z))
        if spd < 0.15 and player.dash_left <= 0.0 and not lit:
            self._idle_time = min(2.0, self._idle_time + dt)
        else:
            self._idle_time = max(0.0, self._idle_time - dt * 4.5)

        # Subtle movement wake wisps trailing behind glide.
        if spd > 1.8 and player.dash_left <= 0.0:
            self._wake_accum += dt * spd
            if self._wake_accum >= 1.55:
                self._wake_accum = 0.0
                self._move_wake.append(
                    (float(player.pos.x), float(player.pos.z), float(player.facing), 0.22)
                )
                if len(self._move_wake) > 4:
                    self._move_wake = self._move_wake[-4:]
        else:
            self._wake_accum = 0.0

        # Update 5-segment trailing scarf physics chain.
        px, pz = float(player.pos.x), float(player.pos.z)
        collar_x = px - math.sin(self._aim_facing) * 0.08
        collar_z = pz - math.cos(self._aim_facing) * 0.08
        sink = max(0.0, min(1.0, (self._idle_time - 0.45) / 0.65))
        collar_y = (0.12 if player.dash_left > 0.0 else (0.36 - 0.08 * sink))
        if len(self._scarf_nodes) != 3:
            self._scarf_nodes = [
                [collar_x - math.sin(player.facing) * (0.16 * (i + 1)), max(0.03, collar_y - 0.11 * i), collar_z - math.cos(player.facing) * (0.16 * (i + 1))]
                for i in range(3)
            ]
        else:
            seg_len = 0.16
            prev_x, prev_y, prev_z = collar_x, collar_y, collar_z
            for idx, node in enumerate(self._scarf_nodes):
                sway_a = self.time * 1.6 - idx * 0.7
                drift_x = math.cos(self._aim_facing) * math.sin(sway_a) * (0.010 + 0.008 * idx)
                drift_z = -math.sin(self._aim_facing) * math.sin(sway_a) * (0.010 + 0.008 * idx)
                rest_x = prev_x - math.sin(player.facing) * seg_len + drift_x
                rest_z = prev_z - math.cos(player.facing) * seg_len + drift_z
                target_y = max(0.025, prev_y - 0.105 + 0.010 * math.cos(sway_a))
                dx = node[0] - prev_x
                dz = node[2] - prev_z
                dist = math.hypot(dx, dz)
                if dist > 1e-4:
                    pull_x = prev_x + (dx / dist) * seg_len
                    pull_z = prev_z + (dz / dist) * seg_len
                else:
                    pull_x, pull_z = rest_x, rest_z
                blend = 0.24 if spd < 0.2 else 0.10
                nx = pull_x * (1.0 - blend) + rest_x * blend
                nz = pull_z * (1.0 - blend) + rest_z * blend
                ny = node[1] + (target_y - node[1]) * min(1.0, dt * 10.0)
                node[0], node[1], node[2] = nx, ny, nz
                prev_x, prev_y, prev_z = nx, ny, nz

        screen_warn = max(0.0, 1.0 - fraction / 0.55)
        self.renderer.screen_warn = max(0.0, screen_warn * 0.5)
        self.renderer.reticle = (self.input.mouse[0], height - self.input.mouse[1])
        self.renderer.reticle_blocked = 1.0 if (aim is not None and world.is_lit_at(*aim)) else 0.0

        # --- exit + room skip -----------------------------------------------
        # N takes precedence over reaching an exit in the same frame so one
        # input/update can never advance two rooms.
        if world.at_exit() and not lit:
            self.audio.play("exit")
            self._advance_room()

        # --- meta keys ------------------------------------------------------
        if self.input.pressed(glfw.KEY_F2):
            self.debug = not self.debug
        if self.input.pressed(glfw.KEY_F3):
            self.renderer.sense_enabled = not self.renderer.sense_enabled
            print(
                f"[render] shadow sense {'on' if self.renderer.sense_enabled else 'off'}"
            )
        if self.input.pressed(glfw.KEY_F4):
            self.renderer.backdrop_enabled = not self.renderer.backdrop_enabled
            print(
                f"[render] backdrop fog {'on' if self.renderer.backdrop_enabled else 'off'}"
            )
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
        speed = math.hypot(float(player.velocity.x), float(player.velocity.z))
        move_ratio = min(1.0, speed / max(config.MOVE_SPEED, 1e-4))
        dashing = player.dash_left > 0.0
        sink = max(0.0, min(1.0, (self._idle_time - 0.45) / 0.65))
        # Physical exposure shrink (works in darkness too without fake burning).
        exp_scale = 0.76 + 0.24 * float(player.meter.fraction)
        bob_y = 0.008 * math.sin(self.time * 2.2) * (1.0 - sink) * (1.0 - move_ratio)
        lean = 0.42 if dashing else (0.14 * move_ratio)
        stretch_z = (2.05 if dashing else (1.0 + 0.08 * move_ratio)) * exp_scale
        squash_y = (0.24 if dashing else (1.0 - 0.26 * sink)) * exp_scale
        width_x = (0.72 if dashing else (1.0 + 0.08 * sink)) * exp_scale
        body_yaw = float(player.facing) if dashing else self._aim_facing
        player_xform = (
            glm.translate(glm.mat4(1.0), glm.vec3(player.pos.x, bob_y, player.pos.z))
            * glm.rotate(body_yaw, glm.vec3(0.0, 1.0, 0.0))
            * glm.rotate(lean, glm.vec3(1.0, 0.0, 0.0))
            * glm.scale(glm.mat4(1.0), glm.vec3(width_x, squash_y, stretch_z))
        )
        self.player_mesh.model = player_xform

        # Tight, restrained floor shadow hugging the base.
        cloak_pulse = 1.0 + 0.04 * math.sin(self.time * 1.8)
        cloak_scale_z = (1.75 if dashing else (1.0 + 0.22 * move_ratio + 0.08 * sink)) * cloak_pulse * exp_scale
        cloak_scale_x = (0.72 if dashing else (1.0 + 0.08 * sink)) * cloak_pulse * exp_scale
        trail_shift = -(0.22 if dashing else (0.10 * move_ratio))
        shift_x = math.sin(player.facing) * trail_shift
        shift_z = math.cos(player.facing) * trail_shift
        self.player_cloak_pool.emissive = 1.0
        self.player_cloak_pool.model = (
            glm.translate(glm.mat4(1.0), glm.vec3(player.pos.x + shift_x, 0.0, player.pos.z + shift_z))
            * glm.rotate(player.facing, glm.vec3(0.0, 1.0, 0.0))
            * glm.scale(glm.mat4(1.0), glm.vec3(cloak_scale_x, 1.0, cloak_scale_z))
        )

        # Position the 3 weathered, notched cape panels draping down behind shoulders.
        px, pz = float(player.pos.x), float(player.pos.z)
        prev_x, prev_z = px, pz
        for idx, (seg_inst, node) in enumerate(zip(self.player_scarf, self._scarf_nodes)):
            nx, ny, nz = node
            seg_yaw = math.atan2(prev_x - nx, prev_z - nz)
            t = idx / max(1, len(self.player_scarf) - 1)
            seg_w = (1.0 + 0.25 * t) * (0.75 if dashing else 1.0) * exp_scale
            seg_l = (1.35 if dashing else (1.0 + 0.14 * move_ratio)) * exp_scale
            seg_inst.model = (
                glm.translate(glm.mat4(1.0), glm.vec3(nx, ny * exp_scale, nz))
                * glm.rotate(seg_yaw, glm.vec3(0.0, 1.0, 0.0))
                * glm.scale(glm.mat4(1.0), glm.vec3(seg_w, 1.0, seg_l))
            )
            prev_x, prev_z = nx, nz

        # Orbiting/streaming shadow shards (become rising hot embers when lit).
        for idx, shard in enumerate(self.player_shards):
            phase = self.time * (1.8 + 0.25 * (idx % 3)) + idx * (math.tau / len(self.player_shards))
            if self._player_lit:
                # Rising burning ash/embers lifting off the searing hem in light.
                cycle = (self.time * (1.4 + 0.2 * (idx % 4)) + idx * 0.37) % 1.0
                r = 0.26 + 0.28 * cycle
                sx = px + math.cos(phase) * r
                sz = pz + math.sin(phase) * r
                sy = 0.06 + 0.72 * cycle
                sc = max(0.25, 1.0 - cycle * 0.75)
                shard.emissive = 1.35 * (1.0 - cycle * 0.5)
            else:
                # Low drifting shadow shards orbiting hem and streaming behind motion.
                orbit_r = 0.44 + 0.14 * math.sin(phase * 1.5)
                trail_lag = (0.55 if dashing else 0.32 * move_ratio) * (0.4 + 0.6 * (idx / len(self.player_shards)))
                sx = px + math.cos(phase) * orbit_r - math.sin(player.facing) * trail_lag
                sz = pz + math.sin(phase) * orbit_r - math.cos(player.facing) * trail_lag
                sy = 0.045 + 0.055 * (0.5 + 0.5 * math.sin(phase * 2.1))
                sc = 0.75 + 0.35 * (idx % 2)
                shard.emissive = 0.20 + 0.16 * (0.5 + 0.5 * math.sin(phase))
            shard.model = (
                glm.translate(glm.mat4(1.0), glm.vec3(sx, sy, sz))
                * glm.rotate(player.facing + phase * 0.5, glm.vec3(0.0, 1.0, 0.0))
                * glm.scale(glm.mat4(1.0), glm.vec3(sc))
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
        self.exit_disc.emissive = 1.1 + 0.5 * pulse
        self.exit_disc.color = EXIT_CYAN

    def render(self, alpha: float) -> None:
        now = time.perf_counter()
        self._fps_frames += 1
        fps_elapsed = now - self._fps_started
        if fps_elapsed >= 0.5:
            self._fps = self._fps_frames / fps_elapsed
            self._fps_frames = 0
            self._fps_started = now

        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer.resize(width, height)
        self._sync_visuals()
        hud_frame = self._build_hud_frame(width, height)
        self._sync_hud_geometry(hud_frame)

        bolt_instances: list[Instance] = []
        for bolt in self.world.bolts:
            if not bolt.alive:
                continue
            vx, vz = float(bolt.vel.x), float(bolt.vel.z)
            vmag = math.hypot(vx, vz)
            yaw = math.atan2(vx, vz) if vmag > 1e-4 else 0.0
            dx = vx / vmag if vmag > 1e-4 else 0.0
            dz = vz / vmag if vmag > 1e-4 else 1.0
            bolt_instances.append(
                Instance(
                    self.bolt_mesh,
                    glm.translate(glm.mat4(1.0), glm.vec3(bolt.pos.x, 0.52, bolt.pos.z))
                    * glm.rotate(yaw, glm.vec3(0.0, 1.0, 0.0)),
                    BOLT_CORE,
                    emissive=1.8,
                    rim=CYAN,
                    id=600.0 + bolt.id,
                )
            )
            # Three fading shadow-wisp trail segments behind each bolt.
            for step in range(1, 4):
                lag = step * 0.28
                scale = max(0.35, 1.0 - step * 0.22)
                bolt_instances.append(
                    Instance(
                        self.bolt_trail_mesh,
                        glm.translate(
                            glm.mat4(1.0),
                            glm.vec3(bolt.pos.x - dx * lag, 0.50 - step * 0.04, bolt.pos.z - dz * lag),
                        )
                        * glm.scale(glm.mat4(1.0), glm.vec3(scale)),
                        BOLT_TRAIL,
                        emissive=0.45 * scale,
                        rim=BOLT_CORE,
                        id=650.0 + bolt.id * 4 + step,
                    )
                )

        dash_ghosts: list[Instance] = []
        for idx, (gx, gz, gface, glife) in enumerate(self._dash_trail):
            t = max(0.0, min(1.0, glife / 0.24))
            dash_ghosts.append(
                Instance(
                    self._shadow_body_mesh,
                    glm.translate(glm.mat4(1.0), glm.vec3(gx, 0.0, gz))
                    * glm.rotate(gface, glm.vec3(0.0, 1.0, 0.0))
                    * glm.scale(glm.mat4(1.0), glm.vec3(0.65 * t + 0.15, 0.20 * t + 0.08, 1.75)),
                    CLOTH,
                    emissive=0.22 * t,
                    rim=ASH_SILVER,
                    id=910.0 + idx,
                    mode=3,
                )
            )

        wake_instances: list[Instance] = []
        for idx, (wx, wz, wyaw, wlife) in enumerate(self._move_wake):
            t = max(0.0, min(1.0, wlife / 0.22))
            grow = 0.45 + 0.30 * (1.0 - t)
            wake_instances.append(
                Instance(
                    self._shard_mesh,
                    glm.translate(glm.mat4(1.0), glm.vec3(wx, 0.0, wz))
                    * glm.rotate(wyaw, glm.vec3(0.0, 1.0, 0.0))
                    * glm.scale(glm.mat4(1.0), glm.vec3(grow, 1.0, grow * 1.15)),
                    CLOTH,
                    emissive=0.35 * t,
                    rim=ASH_SILVER,
                    id=935.0 + idx,
                    mode=2,
                )
            )

        instances = [
            self.floor,
            *self.wall_instances,
            *self.block_instances,
            *self.lamp_poles,
            *self.lamp_orbs,
            self.exit_disc,
            *bolt_instances,
            *wake_instances,
            *dash_ghosts,
            self.player_cloak_pool,
            *self.player_shards,
            *self.player_scarf,
            self.player_mesh,
            *(
                [self.hud_ring_instance]
                if hud_frame.exposure_ring is not None
                and hud_frame.exposure_ring.radius > 0.0
                and (
                    hud_frame.exposure_ring.exposure_fraction < 0.88
                    or self._dash_fizzle_flash > 0.0
                )
                else []
            ),
        ]
        self.renderer.draw(instances, self.camera, self.time)

        shadow_quads = 0
        if self.debug and self.debug_lines is not None and shadow_debug_lines is not None:
            self.debug_lines.clear()
            segments = shadow_debug_lines(
                self.world.cones(), self.world.casters(), self.room.bounds
            )
            quad_edges = sum(
                1 for _, _, color in segments if color == (0.60, 0.42, 1.0)
            )
            shadow_quads = quad_edges // 4
            for a, b, color in segments:
                self.debug_lines.add(a, b, color)
            aspect = self.renderer.width / max(1, self.renderer.height)
            self.debug_lines.draw(self.camera.view(), self.camera.projection(aspect))

        self.text.resize(width, height)
        self._draw_hud_text(hud_frame, width, height)
        if self.audio.muted:
            self._draw_right_aligned_text("AUDIO MUTED", 108.0, 2, CYAN)
        if self.god_mode and self.state.state is not GameState.VICTORY:
            self._draw_right_aligned_text("GOD MODE", height - 34.0, 2, HOT)
        if self.debug:
            self._draw_debug_stats(height, shadow_quads)

    def _build_hud_frame(self, width: int, height: int) -> HudFrame:
        state = self.state.state
        if state is GameState.PAUSED:
            hud_state = HudState.PAUSED
        elif state is GameState.VICTORY:
            hud_state = HudState.VICTORY
        elif state is GameState.DEAD:
            hud_state = HudState.DEAD
        elif self.title_card_time_left > 0.0:
            hud_state = HudState.TITLE
        else:
            hud_state = HudState.PLAYING
        player = self.world.player
        frame = build_hud_frame(
            player.meter.value,
            (float(player.pos.x), float(player.pos.z)),
            (width, height),
            state=hud_state,
            room_name=self.room.name,
            room_index=self.room_index + 1,
            room_count=len(config.ROOM_SEQUENCE),
            room_card_seconds_remaining=self.room_card_time_left,
            protected_rects=self._hud_protected_rects(width, height),
            shadow_preview_visible=self._grabbing,
            bolt_ready=(
                player.bolt_cooldown <= 0.0
                and player.meter.value >= config.BOLT_COST
            ),
        )
        if hud_state is not HudState.TITLE:
            return frame

        playing_frame = build_hud_frame(
            player.meter.value,
            (float(player.pos.x), float(player.pos.z)),
            (width, height),
            state=HudState.PLAYING,
            bolt_ready=(
                player.bolt_cooldown <= 0.0
                and player.meter.value >= config.BOLT_COST
            ),
        )
        return HudFrame(
            exposure_ring=playing_frame.exposure_ring,
            bolt_core=playing_frame.bolt_core,
            text=frame.text,
            ghost_label=frame.ghost_label,
        )

    def _project_world_point(
        self, point: tuple[float, float, float], width: int, height: int
    ) -> tuple[float, float] | None:
        aspect = width / max(1, height)
        clip = (
            self.camera.projection(aspect)
            * self.camera.view()
            * glm.vec4(point[0], point[1], point[2], 1.0)
        )
        if clip.w <= 1e-5:
            return None
        ndc_x, ndc_y = clip.x / clip.w, clip.y / clip.w
        if not (-1.0 <= ndc_x <= 1.0 and -1.0 <= ndc_y <= 1.0):
            return None
        return ((ndc_x + 1.0) * width * 0.5, (ndc_y + 1.0) * height * 0.5)

    def _hud_protected_rects(self, width: int, height: int) -> tuple[ScreenRect, ...]:
        targets = [
            (
                float(self.room.exit.x),
                0.12,
                float(self.room.exit.z),
                36.0,
            ),
            *(
                (float(lamp.pos.x), 2.35, float(lamp.pos.z), 48.0)
                for lamp in self.world.lamps
            ),
        ]
        rects = []
        for x, y, z, pad in targets:
            point = self._project_world_point((x, y, z), width, height)
            if point is None:
                continue
            px, py = point
            rect = ScreenRect(
                max(0.0, px - pad),
                max(0.0, py - pad),
                min(float(width), px + pad),
                min(float(height), py + pad),
            )
            if rect.left < rect.right and rect.bottom < rect.top:
                rects.append(rect)
        return tuple(rects)

    def _sync_hud_geometry(self, hud_frame) -> None:
        ring = hud_frame.exposure_ring
        if ring is not None:
            danger = 1.0 - ring.exposure_fraction
            ring_col = glm.mix(glm.vec3(*EYE_GREY), glm.vec3(*HOT), danger * 0.90)
            self.hud_ring_instance.model = glm.translate(
                glm.mat4(1.0), glm.vec3(ring.center_xz[0], 0.026, ring.center_xz[1])
            ) * glm.scale(glm.mat4(1.0), glm.vec3(ring.radius, 1.0, ring.radius))
            self.hud_ring_instance.color = tuple(ring_col)
            # Smoothly fade ring brightness in as exposure drops below 100%.
            fade = min(1.0, danger / 0.08)
            self.hud_ring_instance.emissive = (0.45 + 0.85 * danger) * fade

        core = hud_frame.bolt_core
        if core is not None:
            color = tuple(core.color if core.ready else core.dim_color)
            scale = core.facet_size / 0.12
            for instance, offset in zip(self.hud_core_instances, core.facet_offsets):
                instance.model = (
                    glm.translate(
                        glm.mat4(1.0),
                        glm.vec3(
                            core.center_xz[0] + offset,
                            core.height,
                            core.center_xz[1],
                        ),
                    )
                    * glm.rotate(math.pi * 0.25, glm.vec3(0.0, 1.0, 0.0))
                    * glm.scale(glm.mat4(1.0), glm.vec3(scale))
                )
                instance.color = color
                instance.emissive = 2.0 if core.ready else 0.12

    def _draw_hud_text(self, hud_frame, width: int, height: int) -> None:
        for command in hud_frame.text:
            text_width = len(command.text) * 6 * command.size
            alignment = getattr(command.alignment, "name", command.alignment)
            alignment = str(alignment).lower()
            x = command.x
            if alignment == "center":
                x -= text_width * 0.5
            elif alignment == "right":
                x -= text_width
            self.text.draw(
                command.text, x, command.y, command.size, tuple(command.color)
            )

        ghost = hud_frame.ghost_label
        if ghost is None:
            return
        held_id = self.world.player.held
        block = next(
            (
                block
                for block in self.world.blocks
                if block.alive and (held_id is None or block.id == held_id)
            ),
            None,
        )
        if block is not None:
            anchor = (float(block.pos.x), 0.5, float(block.pos.z))
        else:
            player = self.world.player.pos
            anchor = (float(player.x), float(player.y), float(player.z))
        offset = ghost.world_offset
        if hasattr(offset, "z"):
            world_offset = (float(offset.x), float(offset.y), float(offset.z))
        elif len(offset) == 2:
            world_offset = (float(offset[0]), 0.0, float(offset[1]))
        else:
            world_offset = tuple(float(value) for value in offset)
        screen = self._project_world_point(
            (
                anchor[0] + world_offset[0],
                anchor[1] + world_offset[1],
                anchor[2] + world_offset[2],
            ),
            width,
            height,
        )
        if screen is None:
            return
        advance = 6 * ghost.size
        x = screen[0] - len(ghost.title) * advance * 0.5
        color = tuple(ghost.color)
        self.text.draw(ghost.title, x, screen[1], ghost.size, color)
        x = screen[0] - len(ghost.subtitle) * advance * 0.5
        self.text.draw(
            ghost.subtitle, x, screen[1] - ghost.size * 8, ghost.size, color
        )

    def _draw_debug_stats(self, height: int, shadow_quads: int) -> None:
        """Draw the Gate 4 runtime counters while the F2 diagnostic is enabled."""
        world = self.world
        player = world.player
        entity_count = (
            1
            + len(world.walls)
            + len(world.blocks)
            + len(world.lamps)
            + len(world.bolts)
            + 1
        )
        hit_result = "LIT" if world.is_lit_at(player.pos.x, player.pos.z) else "DARK"
        lines = (
            f"FPS {self._fps:5.1f}",
            f"ENTITIES {entity_count}",
            f"LAMPS {len(world.lamps)}",
            f"SHADOW QUADS {shadow_quads}",
            f"CPU HIT TEST {hit_result}",
        )
        y = float(height - 26)
        for line in lines:
            self.text.draw(line, 24.0, y, 2, CYAN)
            y -= 18.0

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

    def close(self) -> None:
        """Release audio playback resources during normal exit and self-tests."""
        if not self._closed:
            self.audio.close()
            self._closed = True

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
        self.close()
