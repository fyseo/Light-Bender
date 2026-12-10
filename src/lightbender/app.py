"""Light-Bender: The Last Lighthouse.

Light is lethal, shadow is shelter, and the floor is the puzzle. The player
uses shadow, rotation, bolt, and dash mechanics to cross five evolving rooms.

Controls: WASD move, mouse aim, LMB bolt, RMB grab/slide (wheel rotates while
holding), Space dash, P pause (Enter resumes), R restart room, N skip room,
G god mode, F2 diagnostic overlay, F3 shadow-sense cue, F4 backdrop fog toggle,
F5 reload room and shaders, M mute audio, ESC back/pause menu.
"""
from __future__ import annotations

import math
import os
import time

import glfw
import glm
import numpy as np
from OpenGL import GL

from lightbender import config
from lightbender.core.input import Input
from lightbender.core.settings import (
    DISPLAY_MODE_LABELS,
    DISPLAY_MODES,
    Settings,
    load_settings,
    save_settings,
)
from lightbender.engine.camera import Camera
from lightbender.engine.gl import hex_rgb, install_debug_callback
from lightbender.engine.mesh import (
    Mesh,
    make_bolt_mesh,
    make_chamfered_box,
    make_floor,
    make_pillar,
    make_shadow_body,
    make_shadow_cloak_pool,
    make_gate_mesh,
    make_plate_mesh,
    make_switch_mesh,
    make_sensor_mesh,
    make_lamp_housing_mesh,
)
from lightbender.engine.window import (
    apply_display_settings,
    create_window,
    primary_monitor,
    refresh_options,
    resolution_options,
)
from lightbender.engine.audio import Audio
from lightbender.engine.text import TextRenderer
from lightbender.game.level import load_room
from lightbender.game.hud import (
    EXPOSURE_RING_RADIUS_PX,
    EXPOSURE_RING_SEGMENTS,
    EXPOSURE_RING_SHOW_THRESHOLD,
    EXPOSURE_RING_WIDTH_PX,
    HudFrame,
    HudState,
    ScreenRect,
    build_hud_frame,
)
from lightbender.game.state import GameState, StateMachine
from lightbender.game.verbs import (
    aim_point,
    release_grab,
    release_lamp,
    step_player,
    try_aim_lamp,
    try_bolt,
    try_dash,
    try_grab,
    try_grab_lamp,
    try_rotate,
    try_toggle_switch,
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
BOLT_CORE = hex_rgb("#171522")
BOLT_TRAIL = hex_rgb("#10101A")
VOID_RIM = hex_rgb("#756F8B")
UI_MUTED = hex_rgb("#7A8A9C")
UI_AMBER = hex_rgb("#F0A454")

_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")
_ROOM_WHISPERS: dict[str, str] = {
    "Awakening": "THE BEAM BURNS. CARVE THE SHADOW.",
    "The Seam": "A SHADOW IS A PLACE YOU CAN WALK.",
    "The Dial": "TURN THE STONE. SHATTER THE WATCH.",
    "The Sweep": "MOVE BETWEEN THE BREATHS OF LIGHT.",
    "The Gate": "CARVE THE LAST DOORWAY HOME.",
    "The Lockworks": "AIM THE BEAM. WEIGHT THE PLATE. OPEN THE WAY.",
}


class App:
    def __init__(self) -> None:
        self.settings: Settings = load_settings()
        # Headless captures and QA can force a windowed session without
        # touching the persisted player setting.
        if os.environ.get("LIGHTBENDER_WINDOWED", "").strip().lower() in (
            "1",
            "true",
            "yes",
        ):
            self.settings.display_mode = "windowed"
        self.window = create_window(
            width=self.settings.window_width, height=self.settings.window_height
        )
        apply_display_settings(
            self.window,
            mode=self.settings.display_mode,
            width=self.settings.window_width,
            height=self.settings.window_height,
            refresh_rate=self.settings.refresh_rate,
            vsync=self.settings.vsync,
        )
        install_debug_callback()
        self.input = Input(self.window)

        width, height = glfw.get_framebuffer_size(self.window)
        self.renderer = Renderer(width, height)
        self.renderer.hud_show = 0.0
        self.text = TextRenderer(width, height)
        self.audio = Audio()
        self.audio.set_volume(self.settings.master_volume)
        self.audio.set_muted(self.settings.muted)
        self.audio.start_ambient(room_index=0)  # Title screen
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
        self.debug = False
        self.god_mode = False
        self._fps_started = time.perf_counter()
        self._fps_frames = 0
        self._fps = 0.0
        self.debug_lines = DebugLines(4096) if HAS_DEBUG_DRAW else None
        self._grabbing = False
        self._aiming_lamp = False
        self._bolt_flash = 0.0
        self._dash_fizzle_flash = 0.0
        self._dash_trail: list[tuple[float, float, float, float]] = []
        self._idle_time = 0.0
        self._aim_facing = 0.0
        self._player_lit = False
        # Monument Valley minimal UI flow state:
        # "title" -> "level_intro" -> "playing" <-> "paused" / "levels" / "victory"
        self._ui_mode: str = "title"
        self._pause_return: str = "playing"
        self._intro_return: str = "title"
        self._intro_elapsed: float = 0.0
        self._intro_fade_out: float = 0.0
        self._title_elapsed: float = 0.0
        self._top_bar_open: float = 0.0
        self._quit_confirm: bool = False
        self._settings_open: bool = False
        self._controls_open: bool = False
        self._settings_row: int = 0
        self._settings_drag: bool = False
        self._bar_hover: str = ""
        self._monitor = primary_monitor()
        self._dev_unlock_all: bool = bool(config.DEV_UNLOCK_ALL_ROOMS)
        self._earned_unlocked_rooms: int = 1
        self._unlocked_rooms: int = len(config.ROOM_SEQUENCE) if self._dev_unlock_all else 1
        self._completed_rooms: set[int] = set()
        self._block_was_moving: bool = False
        self._block_slide_grace: float = 0.0
        self._hurt_sound_cooldown: float = 0.0
        self._exit_pulse_cooldown: float = 0.0
        self._plate_was_active: dict[int, bool] = {}
        self._switch_was_latched: dict[int, bool] = {}
        self._switch_visual_tilt: dict[int, float] = {}
        self._room_names_cache: list[str] = self._load_sequence_names()
        self._tutorial_rotated: bool = False
        # Smooth veil fade transitions: (alpha, direction +1/-1, callback)
        self._fade_alpha: float = 0.0
        self._fade_dir: int = 0
        self._fade_cb = None

        self.renderer.enable_lighting(self.room.bounds)
        self._apply_room_backdrop()
        self._sync_lighting(force=True)
        self._sync_player_shader_state()
        self._build_shared_scene()
        self._build_room_scene()

        self.camera.snap_to(self._focus())
        self.camera.begin_settle(1.2)

    # -- scene ---------------------------------------------------------------
    def _focus(self) -> glm.vec3:
        return glm.vec3(self.world.player.pos.x, 0.9, self.world.player.pos.z)

    def _build_shared_scene(self) -> None:
        """Meshes and instances that survive a room change."""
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
        self.bolt_mesh = make_bolt_mesh()
        # Every lamp shares one pole and one orb; only the transforms differ.
        self.lamp_pole_mesh = make_pillar(0.07, 2.2, 6)
        self.lamp_orb_mesh = make_pillar(0.22, 0.34, 8)
        # New mechanic meshes (shared across room elements)
        self.gate_mesh = make_gate_mesh()
        self.plate_mesh = make_plate_mesh()
        self.switch_mesh = make_switch_mesh()
        self.switch_base_mesh = make_chamfered_box(0.42, 0.24, 0.42, 0.04)
        self.switch_lever_mesh = make_chamfered_box(0.08, 0.72, 0.08, 0.015)
        self.sensor_mesh = make_sensor_mesh()
        self.lamp_housing_mesh = make_lamp_housing_mesh()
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
        self.lamp_housings: list[Instance] = []
        for lamp in self.world.lamps:
            if lamp.aimable:
                # Rotatable lamp housing replaces the static pole+orb for aimable lamps.
                fx, fz = lamp.cone().facing
                yaw = math.atan2(fx, fz)
                self.lamp_housings.append(
                    Instance(
                        self.lamp_housing_mesh,
                        glm.translate(glm.mat4(1.0), glm.vec3(lamp.pos.x, 0.32, lamp.pos.z))
                        * glm.rotate(yaw, glm.vec3(0.0, 1.0, 0.0)),
                        (1.0, 1.0, 1.0),
                        emissive=0.45,
                        rim=AMBER,
                        id=500.0 + lamp.id,
                    )
                )
            else:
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

        # Gates (conditional walls sized to each gate's w/h/d that sink into floor when open)
        self.gate_instances: list[Instance] = []
        init_sig_states = {s.spec_id: s._state for s in self.world.signals}
        for index, gate in enumerate(self.world.gates):
            init_open = gate.is_open(init_sig_states)
            init_y = -(gate.height * 0.5 + 0.05) if init_open else gate.height * 0.5
            self.gate_instances.append(
                Instance(
                    self._track_mesh(make_gate_mesh(gate.size[0], gate.height, gate.size[1])),
                    glm.translate(glm.mat4(1.0), glm.vec3(gate.pos.x, init_y, gate.pos.z)),
                    SLATE_DARK,
                    id=600.0 + index,
                )
            )

        # Plates (pressure discs that trigger when player/block stands on them)
        self.plate_instances: list[Instance] = []
        for signal in self.world.signals:
            if signal.type == "plate":
                self.plate_instances.append(
                    Instance(
                        self.plate_mesh,
                        glm.translate(glm.mat4(1.0), glm.vec3(signal.pos.x, 0.04, signal.pos.z)),
                        SLATE_DARK,
                        emissive=0.15,
                        rim=SLATE_DARK,
                        id=700.0 + signal.id,
                    )
                )

        # Switches (stationary floor pedestal + pivoting lever arm)
        self.switch_base_instances: list[Instance] = []
        self.switch_instances: list[Instance] = []
        for signal in self.world.signals:
            if signal.type == "switch":
                self.switch_base_instances.append(
                    Instance(
                        self.switch_base_mesh,
                        glm.translate(glm.mat4(1.0), glm.vec3(signal.pos.x, 0.12, signal.pos.z)),
                        SLATE_DARK,
                        emissive=0.04,
                        rim=ASH_SILVER,
                        id=790.0 + signal.id,
                    )
                )
                self.switch_instances.append(
                    Instance(
                        self.switch_lever_mesh,
                        glm.translate(glm.mat4(1.0), glm.vec3(signal.pos.x, 0.22, signal.pos.z))
                        * glm.rotate(-0.52, glm.vec3(0.0, 0.0, 1.0))
                        * glm.translate(glm.mat4(1.0), glm.vec3(0.0, 0.36, 0.0)),
                        (0.22, 0.26, 0.32),
                        emissive=0.08,
                        rim=ASH_SILVER,
                        id=800.0 + signal.id,
                    )
                )

        # Sensors (floor runes that glow based on light level; IDs 850+ avoid player 900..939)
        self.sensor_instances: list[Instance] = []
        sensor_num = 0
        for signal in self.world.signals:
            if signal.type == "sensor":
                self.sensor_instances.append(
                    Instance(
                        self.sensor_mesh,
                        glm.translate(glm.mat4(1.0), glm.vec3(signal.pos.x, 0.02, signal.pos.z)),
                        (0.05, 0.07, 0.10),
                        emissive=0.8,
                        rim=(0.2, 0.4, 0.6),
                        id=850.0 + sensor_num,
                    )
                )
                sensor_num += 1

        self.exit_disc = Instance(
            # Flush with the floor and below the player's cloak rings (0.011),
            # so the shadow stays visible while standing on the threshold.
            self._track_mesh(make_pillar(self.room.exit.radius, 0.008, 40)),
            glm.translate(
                glm.mat4(1.0), glm.vec3(self.room.exit.x, 0.004, self.room.exit.z)
            ),
            ASH_SILVER,
            emissive=0.0,
            rim=ASH_SILVER,
            id=950.0,
            mode=5,
            aux=float(self.room.exit.radius),
        )

    # -- UI helpers & rooms --------------------------------------------------
    def _load_sequence_names(self) -> list[str]:
        names: list[str] = []
        for filename in config.ROOM_SEQUENCE:
            try:
                names.append(load_room(config.ROOM_DIR / filename).name.upper())
            except Exception:
                names.append(filename.replace(".json", "").upper())
        return names

    def _start_transition(self, callback) -> None:
        """Smoothly fade to dark veil, invoke `callback()`, then fade back."""
        if self._fade_dir == 1:
            return
        self._fade_dir = 1
        self._fade_cb = callback

    def _enter_level_intro(self, index: int) -> None:
        # The level is loaded behind a black slate, then the camera cranes down
        # from above while the veil lifts and the chapter card appears.
        self._intro_return = self._ui_mode if self._ui_mode in ("title", "levels") else "levels"
        self._load_room(index)
        self.camera.begin_settle(0.0)
        self.camera.reveal_lift = config.CAMERA_REVEAL_LIFT
        self._ui_mode = "level_intro"
        self._intro_elapsed = 0.0
        self._intro_fade_out = 0.0
        self._quit_confirm = False
        self._settings_open = False
        if self.state.state is not GameState.PLAYING:
            self.state.transition(GameState.PLAYING)

    def _continue_index(self) -> int:
        """First unlocked chapter that is not completed yet, else the last room."""
        for idx in range(min(self._unlocked_rooms, len(config.ROOM_SEQUENCE))):
            if idx not in self._completed_rooms:
                return idx
        return max(0, min(self.room_index, len(config.ROOM_SEQUENCE) - 1))

    def _open_title(self) -> None:
        """Return to the clean title slate (no live level behind it)."""
        self._ui_mode = "title"
        self._title_elapsed = 0.0
        self._quit_confirm = False
        self._settings_open = False
        self._bar_hover = ""
        self.camera.reveal_lift = 0.0
        self.renderer.screen_warn = 0.0
        self.audio.stop_ambience()
        self.audio.switch_music(0)

    def _open_pause(self) -> None:
        """Open the top pause bar from play, the chapter menu, or the title."""
        if self._ui_mode not in ("playing", "levels", "title"):
            return
        self._pause_return = self._ui_mode
        self._ui_mode = "paused"
        self._quit_confirm = False
        self._settings_open = False
        self._bar_hover = ""
        self.audio.play("ui_navigate")
        if self._pause_return == "playing" and self.state.state is GameState.PLAYING:
            self.state.transition(GameState.PAUSED)

    def _resume_pause(self) -> None:
        """Close the top pause bar and return to the screen it covered."""
        self._ui_mode = self._pause_return
        self._quit_confirm = False
        self._settings_open = False
        self._settings_drag = False
        self._bar_hover = ""
        self.audio.play("ui_confirm")
        if self.state.state is GameState.PAUSED:
            self.state.transition(GameState.PLAYING)

    def _leave_intro(self) -> None:
        """Back out of the chapter card to wherever the player came from."""
        if self._intro_return == "title":
            self._open_title()
        else:
            self._open_levels_menu()

    # -- display settings ----------------------------------------------------
    def _resolution_list(self) -> list[tuple[int, int]]:
        options = resolution_options(self._monitor)
        current = (int(self.settings.window_width), int(self.settings.window_height))
        if current not in options:
            options.append(current)
            options.sort(
                key=lambda item: (item[0] * item[1], item[0], item[1]), reverse=True
            )
        return options

    def _refresh_list(self) -> list[int]:
        rates = refresh_options(
            self._monitor,
            int(self.settings.window_width),
            int(self.settings.window_height),
        )
        return [0, *rates]

    def _resolution_label(self) -> str:
        if self.settings.display_mode == "borderless":
            return "DESKTOP"
        return f"{self.settings.window_width} X {self.settings.window_height}"

    def _refresh_label(self) -> str:
        if self.settings.display_mode == "borderless":
            # Get actual desktop refresh rate
            monitor = self._monitor
            if monitor:
                current = glfw.get_video_mode(monitor)
                if current:
                    return f"{current.refresh_rate} HZ - DESKTOP"
            return "DESKTOP"
        # windowed mode
        rate = self.settings.refresh_rate
        return "AUTO" if rate <= 0 else f"{rate} HZ"

    def _apply_settings_display(self) -> None:
        width, height = apply_display_settings(
            self.window,
            mode=self.settings.display_mode,
            width=self.settings.window_width,
            height=self.settings.window_height,
            refresh_rate=self.settings.refresh_rate,
            vsync=self.settings.vsync,
        )
        self.renderer.resize(width, height)
        self.text.resize(width, height)
        save_settings(self.settings)

    def _cycle_resolution(self, direction: int) -> None:
        if self.settings.display_mode == "borderless":
            return
        options = self._resolution_list()
        current = (int(self.settings.window_width), int(self.settings.window_height))
        try:
            index = options.index(current)
        except ValueError:
            index = 0
        width, height = options[(index + direction) % len(options)]
        self.settings.window_width = width
        self.settings.window_height = height
        self.settings.refresh_rate = 0
        self._apply_settings_display()

    def _cycle_refresh(self, direction: int) -> None:
        # In borderless, refresh rate follows desktop - not user controllable
        if self.settings.display_mode == "borderless":
            return
        options = self._refresh_list()
        try:
            index = options.index(int(self.settings.refresh_rate))
        except ValueError:
            index = 0
        self.settings.refresh_rate = options[(index + direction) % len(options)]
        self._apply_settings_display()

    def _cycle_display_mode(self, direction: int) -> None:
        index = DISPLAY_MODES.index(self.settings.display_mode)
        self.settings.display_mode = DISPLAY_MODES[
            (index + direction) % len(DISPLAY_MODES)
        ]
        self._apply_settings_display()

    def _set_master_volume(self, volume: float, *, save: bool = True) -> None:
        self.settings.master_volume = min(1.0, max(0.0, float(volume)))
        self.audio.set_volume(self.settings.master_volume)
        if save:
            save_settings(self.settings)

    def _toggle_setting_mute(self) -> None:
        self.settings.muted = not self.settings.muted
        self.audio.set_muted(self.settings.muted)
        save_settings(self.settings)

    def _toggle_setting_vsync(self) -> None:
        self.settings.vsync = not self.settings.vsync
        self._apply_settings_display()

    def _open_settings(self) -> None:
        self._settings_open = True
        self._controls_open = False
        self._settings_row = 0
        self._settings_drag = False
        self._quit_confirm = False
        self._bar_hover = ""
        self.audio.play("ui_confirm")

    def _close_settings(self) -> None:
        self._settings_open = False
        self._controls_open = False
        self._settings_drag = False
        save_settings(self.settings)
        self.audio.play("ui_cancel")

    # -- pause bar -----------------------------------------------------------
    def _pause_bar_buttons(self, width: int, height: int) -> dict[str, tuple[float, float, float, float]]:
        """Return icon hit rectangles for the open top bar."""
        cy = height - config.UI_BAR_HEIGHT * 0.5
        half = config.UI_ICON_BUTTON * 0.5
        buttons: dict[str, tuple[float, float, float, float]] = {}

        x = 34.0

        def add_left(name: str) -> None:
            nonlocal x
            buttons[name] = (x - half, cy - half, x + half, cy + half)
            x += config.UI_ICON_SPACING

        add_left("close")
        if self._pause_return == "playing":
            add_left("restart")
        add_left("settings")

        x = width - 34.0

        def add_right(name: str) -> None:
            nonlocal x
            buttons[name] = (x - half, cy - half, x + half, cy + half)
            x -= config.UI_ICON_SPACING

        # Single "leave" icon: context-aware
        # - from playing: leave level -> levels menu
        # - from levels: quit game
        # - from title: quit game
        add_right("leave")
        return buttons

    def _bar_label(self, name: str) -> str:
        if name == "close":
            return "RESUME" if self._pause_return == "playing" else "BACK"
        if name == "leave":
            if self._pause_return == "playing":
                return "LEAVE LEVEL"
            return "QUIT"
        return {
            "restart": "RESTART",
            "settings": "SETTINGS",
        }.get(name, name.upper())

    def _quit_prompt_buttons(self, width: int, height: int):
        """Return the YES/NO rectangles for the quit confirmation strip."""
        cy = height - config.UI_BAR_HEIGHT - 86.0
        yes = (width * 0.5 - 118.0, cy - 20.0, width * 0.5 - 30.0, cy + 20.0)
        no = (width * 0.5 + 30.0, cy - 20.0, width * 0.5 + 118.0, cy + 20.0)
        return yes, no

    # -- settings panel layout ----------------------------------------------
    def _settings_layout(self, width: int, height: int) -> dict:
        panel_w = min(config.SETTINGS_PANEL_WIDTH, width - 96.0)
        panel_h = min(config.SETTINGS_PANEL_HEIGHT, height - 96.0)
        x0 = (width - panel_w) * 0.5
        y0 = (height - panel_h) * 0.5
        x1 = x0 + panel_w
        y1 = y0 + panel_h

        top = y1 - 98.0
        row_h = config.SETTINGS_ROW_HEIGHT

        # Always show refresh row, but behavior differs by mode
        # In borderless: follows desktop, not user controllable
        # In windowed: user can set specific refresh rate
        row_ids = ("volume", "mute", "mode", "resolution", "refresh", "vsync", "controls")

        rows: dict[str, tuple[float, float, float, float]] = {}
        for index, row_id in enumerate(row_ids):
            ry1 = top - index * row_h
            ry0 = ry1 - row_h
            rows[row_id] = (x0 + 26.0, ry0, x1 - 26.0, ry1)

        back_w = 180.0
        back_h = 44.0
        rows["back"] = (
            (x0 + x1) * 0.5 - back_w * 0.5,
            y0 + 26.0,
            (x0 + x1) * 0.5 + back_w * 0.5,
            y0 + 26.0 + back_h,
        )

        def centre(rect) -> float:
            return (rect[1] + rect[3]) * 0.5

        chip_w = 126.0
        chip_gap = 6.0
        chip_h = 34.0
        total = chip_w * len(DISPLAY_MODES) + chip_gap * (len(DISPLAY_MODES) - 1)
        chip_x = x1 - 30.0 - total
        mode_cy = centre(rows["mode"])
        chips: dict[str, tuple[float, float, float, float]] = {}
        for index, mode in enumerate(DISPLAY_MODES):
            left = chip_x + index * (chip_w + chip_gap)
            chips[mode] = (left, mode_cy - chip_h * 0.5, left + chip_w, mode_cy + chip_h * 0.5)

        def toggle(row_id: str):
            cy = centre(rows[row_id])
            return (x1 - 126.0, cy - 16.0, x1 - 70.0, cy + 16.0)

        volume_y = centre(rows["volume"])
        volume = (x0 + 306.0, volume_y - 3.0, x1 - 150.0, volume_y + 3.0)

        res_cy = centre(rows["resolution"])
        resolution_prev = (x1 - 312.0, res_cy - 18.0, x1 - 274.0, res_cy + 18.0)
        resolution_next = (x1 - 70.0, res_cy - 18.0, x1 - 32.0, res_cy + 18.0)
        resolution_value = (x1 - 274.0, res_cy - 14.0, x1 - 70.0, res_cy + 14.0)

        ref_cy = centre(rows["refresh"])
        refresh_prev = (x1 - 312.0, ref_cy - 18.0, x1 - 274.0, ref_cy + 18.0)
        refresh_next = (x1 - 70.0, ref_cy - 18.0, x1 - 32.0, ref_cy + 18.0)
        refresh_value = (x1 - 274.0, ref_cy - 14.0, x1 - 70.0, ref_cy + 14.0)

        layout = {
            "panel": (x0, y0, x1, y1),
            "rows": rows,
            "chips": chips,
            "toggles": {"mute": toggle("mute"), "vsync": toggle("vsync")},
            "volume": volume,
            "resolution_prev": resolution_prev,
            "resolution_next": resolution_next,
            "resolution_value": resolution_value,
            "refresh_prev": refresh_prev,
            "refresh_next": refresh_next,
            "refresh_value": refresh_value,
        }
        # Mark whether refresh is controllable (windowed only)
        layout["refresh_controllable"] = (self.settings.display_mode == "windowed")

        return layout

    @staticmethod
    def _inside(mx: float, my: float, rect) -> bool:
        return rect[0] <= mx <= rect[2] and rect[1] <= my <= rect[3]

    def _settings_hit(self, layout: dict, mx: float, my: float) -> tuple[str, object]:
        if not self._inside(mx, my, layout["panel"]):
            return ("outside", None)
        for row_id, rect in layout["rows"].items():
            if not self._inside(mx, my, rect):
                continue
            if row_id == "volume" and self._inside(mx, my, layout["volume"]):
                return ("volume", layout["volume"])
            if row_id in ("mute", "vsync") and self._inside(
                mx, my, layout["toggles"][row_id]
            ):
                return (row_id, None)
            if row_id == "mode":
                for mode, chip in layout["chips"].items():
                    if self._inside(mx, my, chip):
                        return ("mode", mode)
            if row_id == "resolution":
                if self._inside(mx, my, layout["resolution_prev"]):
                    return ("resolution_prev", None)
                if self._inside(mx, my, layout["resolution_next"]):
                    return ("resolution_next", None)
            if row_id == "refresh" and layout.get("refresh_controllable", False):
                if self._inside(mx, my, layout["refresh_prev"]):
                    return ("refresh_prev", None)
                if self._inside(mx, my, layout["refresh_next"]):
                    return ("refresh_next", None)
            return ("row", row_id)
        return ("panel", None)

    def _settings_row_ids(self) -> tuple[str, ...]:
        """Return row IDs in order (always includes refresh and controls)."""
        return ("volume", "mute", "mode", "resolution", "refresh", "vsync", "controls", "back")

    def _settings_adjust(self, row_id: str, direction: int) -> None:
        if row_id == "volume":
            self._set_master_volume(self.settings.master_volume + 0.05 * direction)
        elif row_id == "mute":
            self._toggle_setting_mute()
        elif row_id == "mode":
            self._cycle_display_mode(direction)
        elif row_id == "resolution":
            self._cycle_resolution(direction)
        elif row_id == "refresh":
            if self.settings.display_mode == "windowed":
                self._cycle_refresh(direction)
        elif row_id == "vsync":
            self._toggle_setting_vsync()

    def _settings_activate(self, row_id: str) -> None:
        if row_id in ("mute", "vsync", "mode", "resolution", "refresh"):
            self._settings_adjust(row_id, 1)
        elif row_id == "controls":
            self._controls_open = True
        elif row_id == "back":
            self._close_settings()

    def _update_settings_panel(
        self,
        width: int,
        height: int,
        mx: float,
        my: float,
        clicked: bool,
    ) -> None:
        """Handle keyboard and pointer input for the centered settings panel."""
        layout = self._settings_layout(width, height)
        rows = self._settings_row_ids()

        if self._controls_open:
            if self.input.pressed(glfw.KEY_ENTER) or self.input.pressed(glfw.KEY_SPACE):
                self._controls_open = False
                self.audio.play("ui_cancel")
                return
            if clicked:
                back_rect = layout["rows"]["back"]
                if self._inside(mx, my, back_rect) or not self._inside(mx, my, layout["panel"]):
                    self._controls_open = False
                    self.audio.play("ui_cancel")
            return

        if self._settings_drag:
            if self.input.mouse_down(glfw.MOUSE_BUTTON_LEFT):
                self._set_volume_from_pointer(mx, layout)
                return
            self._settings_drag = False
            save_settings(self.settings)

        if self.input.pressed(glfw.KEY_UP):
            self._settings_row = (self._settings_row - 1) % len(rows)
            self.audio.play("ui_navigate")
        if self.input.pressed(glfw.KEY_DOWN):
            self._settings_row = (self._settings_row + 1) % len(rows)
            self.audio.play("ui_navigate")
        row_id = rows[self._settings_row]
        if self.input.pressed(glfw.KEY_LEFT):
            self._settings_adjust(row_id, -1)
            self.audio.play("ui_confirm")
        if self.input.pressed(glfw.KEY_RIGHT):
            self._settings_adjust(row_id, 1)
            self.audio.play("ui_confirm")
        if self.input.pressed(glfw.KEY_ENTER) or self.input.pressed(glfw.KEY_SPACE):
            if row_id != "back":
                self.audio.play("ui_confirm")
            self._settings_activate(row_id)

        if not clicked:
            return

        kind, value = self._settings_hit(layout, mx, my)
        if kind == "outside":
            self._close_settings()
            return
        if kind == "volume":
            self._settings_row = rows.index("volume")
            self._settings_drag = True
            self._set_volume_from_pointer(mx, layout)
            self.audio.play("ui_navigate")
            return
        if kind in ("mute", "vsync"):
            self._settings_row = rows.index(kind)
            self._settings_adjust(kind, 1)
            self.audio.play("ui_confirm")
            return
        if kind == "mode" and isinstance(value, str):
            self._settings_row = rows.index("mode")
            if value != self.settings.display_mode:
                self.settings.display_mode = value
                self._apply_settings_display()
                self.audio.play("ui_confirm")
            return
        if kind == "resolution_prev":
            self._settings_row = rows.index("resolution")
            self._cycle_resolution(-1)
            self.audio.play("ui_confirm")
            return
        if kind == "resolution_next":
            self._settings_row = rows.index("resolution")
            self._cycle_resolution(1)
            self.audio.play("ui_confirm")
            return
        if kind == "refresh_prev" and layout.get("refresh_controllable", False):
            self._settings_row = rows.index("refresh")
            self._cycle_refresh(-1)
            self.audio.play("ui_confirm")
            return
        if kind == "refresh_next" and layout.get("refresh_controllable", False):
            self._settings_row = rows.index("refresh")
            self._cycle_refresh(1)
            self.audio.play("ui_confirm")
            return
        if kind == "row" and isinstance(value, str):
            if value in rows:
                self._settings_row = rows.index(value)
            if value == "back":
                self._close_settings()
                return
            if value == "controls":
                self._controls_open = True
                self.audio.play("ui_confirm")
                return
            if value in ("mute", "vsync", "mode", "resolution", "refresh"):
                self._settings_adjust(value, 1)
                self.audio.play("ui_confirm")
            elif value == "volume":
                self._settings_drag = True
                self._set_volume_from_pointer(mx, layout)
                self.audio.play("ui_navigate")

    def _set_volume_from_pointer(self, mx: float, layout: dict) -> None:
        x0, _, x1, _ = layout["volume"]
        if x1 <= x0:
            return
        self._set_master_volume((mx - x0) / (x1 - x0), save=False)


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
        self._aiming_lamp = False
        self._block_was_moving = False
        self._block_slide_grace = 0.0
        self._hurt_sound_cooldown = 0.0
        self._exit_pulse_cooldown = 0.0
        self._plate_was_active.clear()
        self._switch_was_latched.clear()
        self._switch_visual_tilt.clear()
        self._bolt_flash = 0.0
        self._dash_fizzle_flash = 0.0
        self._dash_trail.clear()
        self._idle_time = 0.0
        self.room_card_time_left = config.ROOM_CARD_SECONDS
        self.renderer.screen_warn = 0.0
        self.renderer.hud_show = 0.0
        self.renderer.reticle = (0.0, 0.0)
        self.renderer.reticle_blocked = 0.0
        self.renderer.enable_lighting(self.room.bounds)
        self._apply_room_backdrop()
        self._sync_lighting(force=True)
        self._sync_player_shader_state()
        self._build_room_scene()
        self.camera.reveal_lift = 0.0
        self.camera.snap_to(self._focus())
        self.camera.begin_settle(1.2)

        # Switch to room-specific ambience and music (1-based room index for audio)
        self.audio.switch_ambience(index + 1)
        self.audio.switch_music(index + 1)

    def _advance_room(self) -> None:
        """Unlock the next room and move to the Levels Menu (or Victory on final)."""
        cleared = self.room.name
        self._completed_rooms.add(self.room_index)
        next_index = self.room_index + 1
        if next_index < len(config.ROOM_SEQUENCE):
            self._earned_unlocked_rooms = max(self._earned_unlocked_rooms, next_index + 1)
            self._unlocked_rooms = (
                len(config.ROOM_SEQUENCE) if self._dev_unlock_all else self._earned_unlocked_rooms
            )
            self.audio.on_room_transition()
            # Switch to title/levels menu music
            self.audio.switch_music(0)
            print(
                f"[room] cleared {cleared} -> levels menu "
                f"(unlocked {self._unlocked_rooms}/{len(config.ROOM_SEQUENCE)})"
            )
            self._start_transition(lambda: self._open_levels_menu())
            return
        self.renderer.hud_show = 0.0
        self.renderer.screen_warn = 0.0
        self.state.transition(GameState.VICTORY)
        self._ui_mode = "victory"
        # Play ending music
        self.audio.switch_music(6)
        print(f"[room] sequence complete after {cleared}")

    def _open_levels_menu(self) -> None:
        self._ui_mode = "levels"
        self._quit_confirm = False
        self._settings_open = False
        self._bar_hover = ""
        self._grabbing = False
        self.camera.reveal_lift = 0.0
        self.renderer.screen_warn = 0.0
        self.audio.stop_ambience()
        self.audio.switch_music(0)
        if self.state.state is not GameState.PLAYING:
            self.state.transition(GameState.PLAYING)

    def _skip_room(self) -> None:
        """Debug: jump directly to the next room without solving this one."""
        next_index = self.room_index + 1
        if next_index >= len(config.ROOM_SEQUENCE):
            print("[room] already at the last room")
            return
        self._earned_unlocked_rooms = max(self._earned_unlocked_rooms, next_index + 1)
        self._unlocked_rooms = (
            len(config.ROOM_SEQUENCE) if self._dev_unlock_all else self._earned_unlocked_rooms
        )
        self._load_room(next_index)
        self.audio.on_room_transition()
        self._ui_mode = "playing"
        self.state.transition(GameState.PLAYING)
        print(f"[room] skipped -> {self.room.name}")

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

    def _sync_player_shader_state(self, lit: bool | None = None) -> tuple[float, float]:
        player = self.world.player
        if lit is None:
            lit = self.world.is_lit_at(player.pos.x, player.pos.z)
        fraction = float(player.meter.fraction)
        danger = 1.0 - fraction
        self._player_lit = bool(lit)
        self.renderer.player_lit = 1.0 if lit else 0.0
        self.renderer.player_danger = danger
        return fraction, danger

    def _is_exit_lit(self) -> bool:
        """Return True if light is currently falling on the room exit."""
        ex = self.room.exit
        if self.world.is_lit_at(ex.x, ex.z):
            return True
        offset = ex.radius * 0.65
        for dx, dz in ((offset, 0.0), (-offset, 0.0), (0.0, offset), (0.0, -offset)):
            if self.world.is_lit_at(ex.x + dx, ex.z + dz):
                return True
        return False

    # -- simulation ----------------------------------------------------------
    def _restart(self, keep_state: bool = False) -> None:
        # Stop active SFX (death/bleach/block_slide) while keeping room ambience & music alive
        self.audio.stop_sfx()
        # Rebuild from immutable room data so bleachout and manual restart both
        # clear block placement, lamp timers, bolts, held state, and cooldowns.
        self.world = World(self.room)
        self.world.player.meter.reset(config.EXPOSURE_RESPAWN)
        self._grabbing = False
        self._aiming_lamp = False
        self._block_was_moving = False
        self._block_slide_grace = 0.0
        self._hurt_sound_cooldown = 0.0
        self._exit_pulse_cooldown = 0.0
        self._plate_was_active.clear()
        self._switch_was_latched.clear()
        self._switch_visual_tilt.clear()
        self._dash_fizzle_flash = 0.0
        self._dash_trail.clear()
        self._idle_time = 0.0
        self.room_card_time_left = 0.0
        self.renderer.screen_warn = 0.0
        self.renderer.hud_show = 0.0
        self.renderer.reticle = (0.0, 0.0)
        self.renderer.reticle_blocked = 0.0
        self._sync_lighting(force=True)
        self._sync_player_shader_state()
        self.camera.reveal_lift = 0.0
        self.camera.snap_to(self._focus())
        if not keep_state:
            self.state.transition(GameState.PLAYING)

    def _bleach(self) -> None:
        if self.state.state is not GameState.PLAYING:
            return
        self.audio.stop_sound("block_slide")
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
        if self.state.state is not GameState.VICTORY:
            self.room_card_time_left = max(0.0, self.room_card_time_left - dt)

        if self.input.pressed(glfw.KEY_F2):
            self.debug = not self.debug
            print(f"[debug] overlay {'on' if self.debug else 'off'} (press U while debug is on to toggle unlock-all rooms)")
        if self.debug and self.input.pressed(glfw.KEY_U):
            self._dev_unlock_all = not self._dev_unlock_all
            self._unlocked_rooms = (
                len(config.ROOM_SEQUENCE) if self._dev_unlock_all else self._earned_unlocked_rooms
            )
            self.audio.play("ui_confirm")
            print(f"[debug] unlock all rooms {'on' if self._dev_unlock_all else 'off'} ({self._unlocked_rooms}/{len(config.ROOM_SEQUENCE)})")
        if self.input.pressed(glfw.KEY_G):
            self.god_mode = not self.god_mode
            print(f"[debug] god mode {'on' if self.god_mode else 'off'}")
        if self.input.pressed(glfw.KEY_M):
            muted = self.audio.toggle_mute()
            self.settings.muted = muted
            save_settings(self.settings)
            print(f"[audio] {'muted' if muted else 'unmuted'}")
        if self._ui_mode == "playing" and self.input.pressed(glfw.KEY_N):
            self._skip_room()
            self.input.end_frame()
            return
        if self._ui_mode == "playing" and self.input.pressed(glfw.KEY_F5):
            self._load_room(self.room_index)
            self.renderer.reload_shaders()
            if not self.state.accepts_input:
                self.state.transition(GameState.PLAYING)
            print("[reload] room and shaders reloaded from disk")
            self.input.end_frame()
            return
        if (
            self._ui_mode == "playing"
            and self.state.state is not GameState.TITLE
            and self.input.pressed(glfw.KEY_R)
        ):
            self._restart()
            self.input.end_frame()
            return
        # Smooth veil transition driver
        if self._fade_dir != 0:
            self._fade_alpha += self._fade_dir * dt * config.UI_FADE_SPEED
            if self._fade_dir == 1 and self._fade_alpha >= 1.0:
                self._fade_alpha = 1.0
                cb = self._fade_cb
                self._fade_cb = None
                self._fade_dir = -1
                if cb is not None:
                    cb()
            elif self._fade_dir == -1 and self._fade_alpha <= 0.0:
                self._fade_alpha = 0.0
                self._fade_dir = 0

        # Smooth top pause bar animation
        bar_target = 1.0 if self._ui_mode == "paused" else 0.0
        self._top_bar_open += (bar_target - self._top_bar_open) * min(1.0, dt * 14.0)

        # The game's geometric reticle is the only cursor, in every UI mode.
        # Keep the OS pointer hidden so it cannot double up in play or vanish
        # under borderless-fullscreen quirks in menus.
        want_cursor_hidden = True
        if want_cursor_hidden != getattr(self, "_cursor_hidden", False):
            glfw.set_input_mode(self.window, glfw.CURSOR,
                               glfw.CURSOR_HIDDEN if want_cursor_hidden else glfw.CURSOR_NORMAL)
            self._cursor_hidden = want_cursor_hidden

        width, height = glfw.get_framebuffer_size(self.window)
        mx = float(self.input.mouse[0])
        my = float(height - self.input.mouse[1])  # GL bottom-left origin
        self.renderer.reticle = (mx, my)
        clicked = self.input.mouse_pressed(glfw.MOUSE_BUTTON_LEFT)
        confirm_key = self.input.pressed(glfw.KEY_ENTER) or self.input.pressed(glfw.KEY_SPACE)

        # ESC is contextual: it opens/closes the pause bar or steps back one
        # screen. It never quits the window directly; QUIT lives in the bar.
        if self.input.pressed(glfw.KEY_ESCAPE) and self._fade_dir == 0:
            if self._ui_mode == "playing":
                self._open_pause()
            elif self._ui_mode == "paused":
                if self._settings_open:
                    if self._controls_open:
                        self._controls_open = False
                        self.audio.play("ui_cancel")
                    else:
                        self._close_settings()
                elif self._quit_confirm:
                    self._quit_confirm = False
                else:
                    self._resume_pause()
            elif self._ui_mode == "level_intro":
                self._start_transition(self._leave_intro)
            elif self._ui_mode == "levels":
                self._open_pause()
            elif self._ui_mode == "victory":
                self._start_transition(self._open_levels_menu)
            elif self._ui_mode == "title":
                self._open_pause()
            self.input.end_frame()
            return

        # Toggle top pause bar via P or clicking top-left pause glyph (||)
        pause_icon_hit = (12.0 <= mx <= 58.0 and height - 54.0 <= my <= height - 8.0)
        self.renderer.ui_pause_hover = 1.0 if pause_icon_hit else 0.0
        if self._ui_mode in ("playing", "levels") and (
            self.input.pressed(glfw.KEY_P) or (clicked and pause_icon_hit)
        ):
            self._open_pause()
            self.input.end_frame()
            return

        # --- Title screen ---------------------------------------------------
        if self._ui_mode == "title":
            self._title_elapsed += dt
            self.renderer.reticle_show = 0.0
            self.renderer.reticle_blocked = 0.0
            self.renderer.reticle_interact = 0.0
            self.renderer.reticle_hurt = 0.0
            self.renderer.ui_pause_btn = 0.0
            self.renderer.ui_top_bar = 0.0
            self.renderer.ui_veil = max(config.TITLE_VEIL, self._fade_alpha)
            prompt_in = min(1.0, self._title_elapsed / config.TITLE_TEXT_FADE_TIME)
            self.renderer.ui_prompt_pulse = (1.0 - self._fade_alpha) * prompt_in
            self.renderer.ui_prompt_y = height * 0.36
            if (clicked or confirm_key) and self._fade_dir == 0:
                self.audio.play("ui_confirm")
                # No fade-to-black: the title is already a clean slate, so the
                # click starts the crane-down reveal directly.
                self._enter_level_intro(self._continue_index())
            self.input.end_frame()
            return

        # --- Level intro curtain (camera crane-down + chapter card) ---------
        if self._ui_mode == "level_intro":
            self._intro_elapsed += dt
            self.renderer.reticle_show = 0.0
            self.renderer.reticle_blocked = 0.0
            self.renderer.reticle_interact = 0.0
            self.renderer.reticle_hurt = 0.0
            self.renderer.ui_pause_btn = 0.0
            self.renderer.ui_top_bar = 0.0
            if self._intro_fade_out > 0.0:
                self._intro_fade_out = max(
                    0.0, self._intro_fade_out - dt * config.UI_FADE_SPEED
                )
                self.renderer.ui_veil = max(
                    self._fade_alpha, config.INTRO_VEIL * self._intro_fade_out
                )
                self.renderer.ui_prompt_pulse = self._intro_fade_out
                self.camera.reveal_lift = 0.0
                if self._intro_fade_out <= 0.001:
                    self._ui_mode = "playing"
                    self.camera.reveal_lift = 0.0
            else:
                t_reveal = min(1.0, self._intro_elapsed / config.CAMERA_REVEAL_TIME)
                ease = t_reveal * t_reveal * (3.0 - 2.0 * t_reveal)
                self.camera.reveal_lift = config.CAMERA_REVEAL_LIFT * (1.0 - ease)
                veil = config.TITLE_VEIL + (config.INTRO_VEIL - config.TITLE_VEIL) * ease
                self.renderer.ui_veil = max(self._fade_alpha, veil)
                self.renderer.ui_prompt_pulse = min(
                    1.0,
                    max(
                        0.0,
                        (self._intro_elapsed - config.CAMERA_REVEAL_TIME) / 0.6,
                    ),
                )
                self.renderer.ui_prompt_y = height * 0.36
                hold = self._intro_elapsed - config.CAMERA_REVEAL_TIME
                if (
                    (clicked or confirm_key) and self._intro_elapsed >= 0.35
                ) or hold >= config.INTRO_AUTO_ADVANCE:
                    if clicked or confirm_key:
                        self.audio.play("ui_confirm")
                    self._intro_fade_out = 1.0
            self.input.end_frame()
            return

        # --- Minimal top-bar Pause Menu -------------------------------------
        if self._ui_mode == "paused" or self.state.state is GameState.PAUSED:
            self.renderer.reticle_show = 0.0
            self.renderer.reticle_blocked = 0.0
            self.renderer.reticle_interact = 0.0
            self.renderer.reticle_hurt = 0.0
            self.renderer.ui_pause_btn = 0.0
            self.renderer.ui_top_bar = max(self._top_bar_open, 0.01)
            if self._pause_return == "title":
                menu_veil = config.TITLE_VEIL
            elif self._pause_return == "levels":
                menu_veil = config.MENU_VEIL
            else:
                menu_veil = 0.26 * self._top_bar_open
            if self._settings_open:
                menu_veil = max(menu_veil, 0.62)
            self.renderer.ui_veil = max(self._fade_alpha, menu_veil)
            self.renderer.ui_prompt_pulse = 0.0

            if self._settings_open:
                layout = self._settings_layout(width, height)
                kind, _ = self._settings_hit(layout, mx, my)
                self.renderer.reticle_interact = 0.0 if kind == "outside" else 0.6
                self._update_settings_panel(width, height, mx, my, clicked)
                self.input.end_frame()
                return

            if self._quit_confirm:
                yes, no = self._quit_prompt_buttons(width, height)
                over_button = self._inside(mx, my, yes) or self._inside(mx, my, no)
                self.renderer.reticle_interact = 0.75 if over_button else 0.0
                if clicked:
                    if self._inside(mx, my, yes):
                        self.audio.play("ui_confirm")
                        # From any menu: quit the game
                        glfw.set_window_should_close(self.window, True)
                    elif self._inside(mx, my, no):
                        self.audio.play("ui_cancel")
                        self._quit_confirm = False
                    else:
                        self.audio.play("ui_cancel")
                        self._quit_confirm = False
                self.input.end_frame()
                return

            if self.input.pressed(glfw.KEY_P) or self.input.pressed(glfw.KEY_ENTER):
                self._resume_pause()
                self.input.end_frame()
                return

            buttons = self._pause_bar_buttons(width, height)
            in_bar = my >= height - config.UI_BAR_HEIGHT
            self._bar_hover = ""
            if in_bar:
                for name, rect in buttons.items():
                    if self._inside(mx, my, rect):
                        self._bar_hover = name
                        break
            self.renderer.reticle_interact = 0.85 if self._bar_hover else 0.0

            if clicked:
                if self._bar_hover == "close":
                    self._resume_pause()
                elif self._bar_hover == "restart":
                    self.audio.play("ui_confirm")
                    self._restart()
                    self._ui_mode = "playing"
                elif self._bar_hover == "settings":
                    self._open_settings()
                elif self._bar_hover == "leave":
                    self.audio.play("ui_navigate")
                    if self._pause_return == "playing":
                        self._start_transition(self._open_levels_menu)
                    else:
                        # From levels menu or title: quit game
                        self._quit_confirm = True
                elif not in_bar:
                    self._resume_pause()
            self.input.end_frame()
            return

        # --- Levels Menu (Chapters) -----------------------------------------
        if self._ui_mode == "levels":
            self.renderer.reticle_show = 0.0
            self.renderer.reticle_blocked = 0.0
            self.renderer.reticle_interact = 0.0
            self.renderer.reticle_hurt = 0.0
            self.renderer.ui_pause_btn = 1.0
            self.renderer.ui_top_bar = self._top_bar_open
            self.renderer.ui_veil = max(self._fade_alpha, config.MENU_VEIL)
            self.renderer.ui_prompt_pulse = 0.0
            count = len(config.ROOM_SEQUENCE)
            spacing = min(280.0, (width - 240.0) / max(1, count))
            start_x = width * 0.5 - spacing * (count - 1) * 0.5
            cy = height * 0.52
            for idx in range(count):
                nx = start_x + idx * spacing
                if abs(mx - nx) <= 115.0 and abs(my - cy) <= 58.0:
                    if idx < self._unlocked_rooms:
                        self.renderer.reticle_interact = 0.85
                        if clicked and self._fade_dir == 0:
                            self.audio.play("ui_confirm")
                            target_idx = idx
                            self._start_transition(lambda i=target_idx: self._enter_level_intro(i))
            # Subtle bottom TITLE link
            if abs(mx - width * 0.5) <= 80.0 and abs(my - 74.0) <= 24.0:
                self.renderer.reticle_interact = 0.65
                if clicked and self._fade_dir == 0:
                    self.audio.play("ui_cancel")
                    self._start_transition(self._open_title)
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

        if self.state.state is GameState.VICTORY or self._ui_mode == "victory":
            self.renderer.reticle_show = 0.0
            self.renderer.reticle_blocked = 0.0
            self.renderer.reticle_interact = 0.0
            self.renderer.reticle_hurt = 0.0
            self.renderer.ui_veil = max(self._fade_alpha, 0.78)
            self.renderer.ui_prompt_pulse = 1.0 - self._fade_alpha
            self.renderer.ui_prompt_y = height * 0.28
            self.renderer.ui_pause_btn = 0.0
            self.renderer.ui_top_bar = 0.0
            if (clicked or confirm_key) and self._fade_dir == 0:
                self._start_transition(lambda: self._open_levels_menu())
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
                self.audio.play("wall_hit", 0.5)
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

        if self.input.pressed(glfw.KEY_E):
            try_toggle_switch(world)

        if self.input.mouse_pressed(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
            # Try toggling a nearby switch first, then grabbing a block, then an aimable lamp
            if try_toggle_switch(world, aim) is not None:
                self._grabbing = False
                self._aiming_lamp = False
            elif try_grab(world, aim) is not None:
                self._grabbing = True
                self._aiming_lamp = False
                self._block_was_moving = False
                self._block_slide_grace = 0.0
                self.audio.play("grab")
            elif try_grab_lamp(world, aim) is not None:
                self._grabbing = False
                self._aiming_lamp = True
                self.audio.play("grab")

        if self._grabbing:
            if self.input.mouse_down(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
                held_id = world.player.held
                block = next((b for b in world.blocks if b.id == held_id), None) if held_id is not None else None
                prev_pos = (float(block.pos.x), float(block.pos.z)) if block is not None else None

                update_grab(world, aim, dt)

                moved = False
                if block is not None and prev_pos is not None:
                    moved = math.hypot(float(block.pos.x) - prev_pos[0], float(block.pos.z) - prev_pos[1]) > 1e-3

                if moved:
                    self._block_slide_grace = 0.14
                    if not self._block_was_moving:
                        self.audio.play("block_slide", 0.38, looping=True)
                        self._block_was_moving = True
                elif self._block_was_moving:
                    self._block_slide_grace -= dt
                    if self._block_slide_grace <= 0.0:
                        self.audio.stop_sound("block_slide")
                        self._block_was_moving = False
            else:
                release_grab(world)
                self._grabbing = False
                self._block_was_moving = False
                self._block_slide_grace = 0.0
                self.audio.stop_sound("block_slide")

        if self._aiming_lamp:
            if self.input.mouse_down(glfw.MOUSE_BUTTON_RIGHT) and aim is not None:
                # Holding lamp - could update position if needed (currently stationary)
                pass
            else:
                release_lamp(world)
                self._aiming_lamp = False

        notches = int(round(self.input.scroll))
        if notches:
            if self._grabbing:
                if try_rotate(world, notches):
                    self.audio.play("rotate", 0.55)
                    self._tutorial_rotated = True
            elif self._aiming_lamp:
                if try_aim_lamp(world, notches):
                    # Lamp rotated - lighting will update on next frame
                    pass

        lamp_states = {lamp.id: lamp.shatter_left for lamp in world.lamps}
        update_bolts(world, dt)
        if any(
            lamp_states[lamp.id] <= 0.0 < lamp.shatter_left
            for lamp in world.lamps
        ):
            self.audio.play("shatter")
        # --- signals + gates -------------------------------------------------
        prev_gate_open = {gate.id: gate.is_open({s.spec_id: s._state for s in world.signals}) for gate in world.gates}
        world.update_signals_and_gates(dt)
        curr_gate_open = {gate.id: gate.is_open({s.spec_id: s._state for s in world.signals}) for gate in world.gates}

        # Gate audio triggers (open/close)
        for gate in world.gates:
            was_open = prev_gate_open.get(gate.id, False)
            is_open = curr_gate_open.get(gate.id, False)
            if is_open and not was_open:
                self.audio.play("gate_open")
            elif not is_open and was_open:
                self.audio.play("gate_close")

        # Plate audio triggers (press/release)
        for signal in world.signals:
            if signal.type == "plate":
                was_active = self._plate_was_active.get(signal.id, False)
                is_active = signal._state
                if is_active != was_active:
                    self.audio.play("plate_click")
                self._plate_was_active[signal.id] = is_active

        # Switch audio triggers (fires once on any latch or unlatch transition)
        for signal in world.signals:
            if signal.type == "switch":
                was_latched = self._switch_was_latched.get(signal.id, signal._latched)
                if signal._latched != was_latched:
                    self.audio.play("switch_thunk", 0.85)
                self._switch_was_latched[signal.id] = signal._latched

        # --- visual updates for gates, plates, sensors, lamp housing ---
        # Gates: sink cleanly into floor when open, rise to gate.height * 0.5 when closed
        for idx, gate in enumerate(world.gates):
            is_open = gate.is_open({s.spec_id: s._state for s in world.signals})
            target_y = -(gate.height * 0.5 + 0.05) if is_open else gate.height * 0.5
            current_y = self.gate_instances[idx].model[3][1]
            new_y = current_y + (target_y - current_y) * min(1.0, dt * 6.0)
            self.gate_instances[idx].model = glm.translate(glm.mat4(1.0), glm.vec3(gate.pos.x, new_y, gate.pos.z))

        # Switches: pivot only the lever arm cleanly around its fixed floor pedestal
        switch_idx = 0
        for signal in world.signals:
            if signal.type == "switch":
                target_tilt = 0.52 if signal._state else -0.52
                cur_tilt = self._switch_visual_tilt.get(signal.id, target_tilt)
                cur_tilt += (target_tilt - cur_tilt) * min(1.0, dt * 12.0)
                self._switch_visual_tilt[signal.id] = cur_tilt
                lever_inst = self.switch_instances[switch_idx]
                lever_inst.model = (
                    glm.translate(glm.mat4(1.0), glm.vec3(signal.pos.x, 0.22, signal.pos.z))
                    * glm.rotate(cur_tilt, glm.vec3(0.0, 0.0, 1.0))
                    * glm.translate(glm.mat4(1.0), glm.vec3(0.0, 0.36, 0.0))
                )
                lever_inst.emissive = 0.32 if signal._state else 0.08
                switch_idx += 1

        # Plates: press down when active
        plate_idx = 0
        for signal in world.signals:
            if signal.type == "plate":
                is_active = signal._state
                target_y = 0.02 if is_active else 0.04  # press down 2cm when active
                current_y = self.plate_instances[plate_idx].model[3][1]
                new_y = current_y + (target_y - current_y) * min(1.0, dt * 10.0)
                self.plate_instances[plate_idx].model = glm.translate(
                    glm.mat4(1.0), glm.vec3(signal.pos.x, new_y, signal.pos.z)
                )
                plate_idx += 1

        # Sensors: pulse emissive based on state
        sensor_idx = 0
        for signal in world.signals:
            if signal.type == "sensor":
                # Pulse when dark (active for want=dark), dim when lit
                pulse = 0.8 + 0.4 * math.sin(self.time * 3.0) if signal._state else 0.3
                self.sensor_instances[sensor_idx].emissive = pulse
                sensor_idx += 1

        # Lamp housing: align forward (+Z) lens with exact cone facing direction
        housing_idx = 0
        for lamp in world.lamps:
            if lamp.aimable:
                fx, fz = lamp.cone().facing
                yaw = math.atan2(fx, fz)
                self.lamp_housings[housing_idx].model = (
                    glm.translate(glm.mat4(1.0), glm.vec3(lamp.pos.x, 0.32, lamp.pos.z))
                    * glm.rotate(yaw, glm.vec3(0.0, 1.0, 0.0))
                )
                housing_idx += 1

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

        fraction, danger = self._sync_player_shader_state(lit)
        fizzle = min(1.0, self._dash_fizzle_flash / 0.28)

        # Update audio exposure fraction for low-pass filter
        self.audio.set_exposure(fraction)

        # Active burning feedback while standing in light
        self._hurt_sound_cooldown = max(0.0, self._hurt_sound_cooldown - dt)
        if lit and not self.god_mode and fraction < 0.99 and self.state.state is GameState.PLAYING:
            if self._hurt_sound_cooldown <= 0.0:
                hurt_vol = 0.35 + 0.35 * danger
                self.audio.play("hurt", hurt_vol)
                self._hurt_sound_cooldown = max(0.32, 0.60 - 0.25 * danger)
        else:
            self._hurt_sound_cooldown = min(self._hurt_sound_cooldown, 0.08)

        # The hood follows the player's aim direction.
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

        screen_warn = max(0.0, 1.0 - fraction / 0.55)
        self.renderer.screen_warn = max(0.0, screen_warn * 0.5)
        self.renderer.reticle_show = 1.0
        self.renderer.reticle_blocked = 1.0 if (aim is not None and world.is_lit_at(*aim)) else 0.0
        hover_interact = 0.0
        if self._grabbing or self._aiming_lamp:
            hover_interact = 1.0
        elif aim is not None:
            ax, az = aim
            px, pz = float(player.pos.x), float(player.pos.z)
            if any(
                math.hypot(b.pos.x - ax, b.pos.z - az) <= 1.2 and math.hypot(b.pos.x - px, b.pos.z - pz) <= config.GRAB_RANGE + 0.3
                for b in world.blocks if b.alive
            ) or any(
                l.shatterable and math.hypot(l.pos.x - ax, l.pos.z - az) <= 1.0
                for l in world.lamps if l.alive
            ) or any(
                l.aimable and math.hypot(l.pos.x - ax, l.pos.z - az) <= 1.2 and math.hypot(l.pos.x - px, l.pos.z - pz) <= config.GRAB_RANGE + 0.3
                for l in world.lamps if l.alive
            ) or any(
                s.type == "switch" and math.hypot(s.pos.x - ax, s.pos.z - az) <= max(config.GRAB_RANGE, s.radius + 0.6)
                and math.hypot(s.pos.x - px, s.pos.z - pz) <= max(config.GRAB_RANGE, s.radius + 0.6)
                for s in world.signals
            ):
                hover_interact = 0.75
        self.renderer.reticle_interact = max(hover_interact, min(1.0, self._bolt_flash))
        self.renderer.reticle_hurt = 1.0 if lit else 0.0
        self.renderer.ui_veil = self._fade_alpha
        self.renderer.ui_prompt_pulse = 0.0
        self.renderer.ui_pause_btn = 1.0
        self.renderer.ui_top_bar = self._top_bar_open

        # --- exit + room skip -----------------------------------------------
        # N takes precedence over reaching an exit in the same frame so one
        # input/update can never advance two rooms. The fade guard stops the
        # exit from re-firing every frame while the player still stands on it.
        exit_lit = self._is_exit_lit()
        if world.at_exit() and not lit and not exit_lit and self._fade_dir == 0:
            self.audio.play("exit")
            self._advance_room()

        # Subtle exit pulse when near an unlit (active) exit (fires once every 4.0s)
        self._exit_pulse_cooldown = max(0.0, self._exit_pulse_cooldown - dt)
        if not lit and not exit_lit and self._fade_dir == 0:
            player = self.world.player
            exit_x, exit_z = self.room.exit.x, self.room.exit.z
            dist = math.hypot(player.pos.x - exit_x, player.pos.z - exit_z)
            if dist < 6.0 and self._exit_pulse_cooldown <= 0.0:
                self.audio.play("exit_pulse", 0.22)
                self._exit_pulse_cooldown = 4.0

        # --- meta keys ------------------------------------------------------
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
        # Physical exposure shrink works in darkness without false damage cues.
        exp_scale = 0.76 + 0.24 * float(player.meter.fraction)
        bob_y = 0.008 * math.sin(self.time * 2.2) * (1.0 - sink) * (1.0 - move_ratio)
        lean = 0.42 if dashing else (0.14 * move_ratio)
        stretch_z = (2.05 if dashing else (1.0 + 0.08 * move_ratio)) * exp_scale
        squash_y = (0.24 if dashing else 1.12 * (1.0 - 0.26 * sink)) * exp_scale
        width_x = (0.72 if dashing else 1.0) * exp_scale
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

        for instance, block in zip(self.block_instances, world.blocks):
            instance.model = glm.translate(
                glm.mat4(1.0), glm.vec3(block.pos.x, 0.5, block.pos.z)
            ) * glm.rotate(block.angle, glm.vec3(0.0, 1.0, 0.0))

        non_aimable_lamps = [l for l in world.lamps if not l.aimable]
        for orbit, lamp in zip(self.lamp_orbs, non_aimable_lamps):
            if lamp.shatter_left > 0.0:
                level = 0.10 if lamp.shatter_left > config.LAMP_FLICKER_TIME else 0.5
                orbit.emissive = 0.15 + 0.5 * abs(
                    math.sin(self.time * 40.0)
                ) * level
            else:
                orbit.emissive = 3.6 + 0.5 * math.sin(self.time * 2.2)

        # The threshold answers a shadow, not a lamp: its ash inlay only lifts
        # as an unlit player closes in, then flares once on entry so the cut
        # reads during the fade out.
        exit = self.room.exit
        exit_lit = self._is_exit_lit()
        if exit_lit:
            # Dimmed light-orange ring signals the finish is sealed while light falls on it
            dimmed_orange = (0.85, 0.50, 0.24)
            self.exit_disc.color = dimmed_orange
            self.exit_disc.rim = dimmed_orange
            self.exit_disc.emissive = 0.06
        else:
            self.exit_disc.color = ASH_SILVER
            self.exit_disc.rim = ASH_SILVER
            exit_dist = math.hypot(player.pos.x - exit.x, player.pos.z - exit.z)
            enter = 1.0 if (exit_dist <= exit.radius and not self._player_lit) else 0.0
            reach = 0.0
            if not self._player_lit:
                reach = max(0.0, 1.0 - max(0.0, exit_dist - exit.radius) / 3.0)
                reach = reach * reach * (3.0 - 2.0 * reach)
            breath = 0.78 + 0.22 * math.sin(self.time * 2.4)
            self.exit_disc.emissive = (0.15 * reach + 0.50 * enter) * breath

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
                    emissive=0.85,
                    rim=VOID_RIM,
                    id=600.0 + bolt.id,
                    mode=4,
                )
            )
            # Two dim afterimage shards trail the bolt; neither is self-lit cyan.
            for step in range(1, 3):
                lag = step * 0.22
                scale = 0.72 - step * 0.16
                bolt_instances.append(
                    Instance(
                        self.bolt_mesh,
                        glm.translate(
                            glm.mat4(1.0),
                            glm.vec3(bolt.pos.x - dx * lag, 0.52, bolt.pos.z - dz * lag),
                        )
                        * glm.rotate(yaw, glm.vec3(0.0, 1.0, 0.0))
                        * glm.scale(glm.mat4(1.0), glm.vec3(scale * 0.78, scale * 0.78, scale)),
                        BOLT_TRAIL,
                        emissive=0.34 * scale,
                        rim=VOID_RIM,
                        id=650.0 + bolt.id * 3 + step,
                        mode=4,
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

        instances = [
            self.floor,
            *self.wall_instances,
            *self.block_instances,
            *self.lamp_poles,
            *self.lamp_orbs,
            *self.lamp_housings,
            *self.gate_instances,
            *self.plate_instances,
            *self.switch_base_instances,
            *self.switch_instances,
            *self.sensor_instances,
            self.exit_disc,
            *bolt_instances,
            *dash_ghosts,
            self.player_cloak_pool,
            self.player_mesh,
        ]
        # Menus are clean slates: never show the live level behind the title,
        # the chapter menu, or a pause bar opened from either of them.
        hide_world = self._ui_mode in ("title", "levels") or (
            self._ui_mode == "paused"
            and self._pause_return in ("title", "levels")
        )
        draw_instances = [] if hide_world else instances
        self.renderer.draw(draw_instances, self.camera, self.time)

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
        self._draw_ui_shapes(width, height, hud_frame)
        self._draw_minimal_ui_text(width, height)
        if self.audio.muted and not self._settings_open:
            self._draw_right_aligned_text("AUDIO MUTED", 108.0, 2, CYAN)
        if self.god_mode and self.state.state is not GameState.VICTORY:
            self._draw_right_aligned_text("GOD MODE", height - 34.0, 2, HOT)
        if self.debug:
            self._draw_debug_stats(height, shadow_quads)
        if self._ui_mode != "playing" or self.state.state is GameState.PAUSED:
            # Menus hide the composite reticle (the settings panel would cover
            # it); this SDF pass draws the identical cursor over every layer.
            self.renderer.draw_cursor(self.time)

    def _build_hud_frame(self, width: int, height: int) -> HudFrame:
        state = self.state.state
        if state is GameState.PAUSED:
            hud_state = HudState.PAUSED
        elif state is GameState.VICTORY:
            hud_state = HudState.VICTORY
        elif state is GameState.DEAD:
            hud_state = HudState.DEAD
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
        return frame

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

    def _draw_ui_shapes(self, width: int, height: int, hud_frame: HudFrame) -> None:
        """Draw pause-bar icons and the settings panel with procedural shapes."""
        ui = self.renderer.ui_shapes
        ui.begin()
        ring = hud_frame.exposure_ring
        if self._ui_mode == "playing" and ring is not None:
            danger = 1.0 - ring.exposure_fraction
            fizzle = min(1.0, self._dash_fizzle_flash / 0.28)
            if (
                ring.exposure_fraction < EXPOSURE_RING_SHOW_THRESHOLD
                or fizzle > 0.0
            ):
                alpha = max(min(0.85, danger * 3.0), fizzle * 0.6)
                color = tuple(
                    glm.mix(
                        glm.vec3(*EYE_GREY),
                        glm.vec3(*HOT),
                        min(1.0, danger * 0.90),
                    )
                )
                start = -math.pi * 0.5
                end = start + math.tau * ring.exposure_fraction
                x, y = self.renderer.reticle
                ui.ring(
                    x,
                    y,
                    EXPOSURE_RING_RADIUS_PX,
                    EXPOSURE_RING_WIDTH_PX,
                    color,
                    alpha,
                    segments=EXPOSURE_RING_SEGMENTS,
                    start=start,
                    end=end,
                )
        if self._ui_mode == "paused" or self.state.state is GameState.PAUSED:
            self._draw_pause_bar_shapes(ui, width, height)
        ui.draw(width, height)

    def _draw_pause_bar_shapes(self, ui, width: int, height: int) -> None:
        alpha = min(1.0, max(0.0, self._top_bar_open))
        if alpha > 0.02:
            for name, rect in self._pause_bar_buttons(width, height).items():
                self._draw_bar_icon(ui, name, rect, alpha)
        if self._quit_confirm:
            self._draw_quit_prompt_shapes(ui, width, height)
        if self._settings_open:
            self._draw_settings_shapes(ui, width, height)

    def _draw_bar_icon(self, ui, name: str, rect, alpha: float) -> None:
        cx = (rect[0] + rect[2]) * 0.5
        cy = (rect[1] + rect[3]) * 0.5
        colour = ASH_SILVER
        if self._bar_hover == name:
            ui.rect(
                rect[0] - 5.0,
                rect[1] - 5.0,
                rect[2] + 5.0,
                rect[3] + 5.0,
                (0.55, 0.60, 0.68),
                0.12 * alpha,
            )
        if name == "close":
            ui.line(cx - 7.0, cy - 7.0, cx + 7.0, cy + 7.0, 2.0, colour, alpha)
            ui.line(cx - 7.0, cy + 7.0, cx + 7.0, cy - 7.0, 2.0, colour, alpha)
        elif name == "restart":
            start = math.radians(40.0)
            end = math.radians(320.0)
            ui.ring(cx, cy, 8.0, 2.0, colour, alpha, segments=28, start=start, end=end)
            ex = cx + 8.0 * math.cos(end)
            ey = cy + 8.0 * math.sin(end)
            tx = ex + 4.5 * -math.sin(end)
            ty = ey + 4.5 * math.cos(end)
            ux, uy = -math.cos(end), -math.sin(end)
            ui.line(tx, ty, ex + ux * 3.4, ey + uy * 3.4, 2.0, colour, alpha)
            ui.line(tx, ty, ex - ux * 3.4, ey - uy * 3.4, 2.0, colour, alpha)
        elif name == "settings":
            ui.ring(cx, cy, 6.2, 2.0, colour, alpha, segments=24)
            for tooth in range(8):
                angle = math.tau * tooth / 8.0
                ui.line(
                    cx + 6.8 * math.cos(angle),
                    cy + 6.8 * math.sin(angle),
                    cx + 9.6 * math.cos(angle),
                    cy + 9.6 * math.sin(angle),
                    2.2,
                    colour,
                    alpha,
                )
            ui.circle(cx, cy, 1.8, colour, alpha, segments=12)
        elif name == "leave":
            ui.line(cx - 9.0, cy - 8.0, cx - 9.0, cy + 8.0, 2.0, colour, alpha)
            ui.line(cx - 9.0, cy + 8.0, cx + 2.0, cy + 8.0, 2.0, colour, alpha)
            ui.line(cx - 9.0, cy - 8.0, cx + 2.0, cy - 8.0, 2.0, colour, alpha)
            ui.line(cx - 3.0, cy, cx + 9.0, cy, 2.0, colour, alpha)
            ui.line(cx + 9.0, cy, cx + 4.0, cy + 4.0, 2.0, colour, alpha)
            ui.line(cx + 9.0, cy, cx + 4.0, cy - 4.0, 2.0, colour, alpha)
        elif name == "quit":
            ui.ring(
                cx,
                cy - 1.0,
                7.0,
                2.0,
                colour,
                alpha,
                segments=26,
                start=math.radians(55.0),
                end=math.radians(305.0),
            )
            ui.line(cx, cy + 2.0, cx, cy + 10.0, 2.0, colour, alpha)

    def _draw_quit_prompt_shapes(self, ui, width: int, height: int) -> None:
        yes, no = self._quit_prompt_buttons(width, height)
        top = max(yes[3], no[3]) + 38.0
        bottom = min(yes[1], no[1]) - 18.0
        strip = (width * 0.5 - 300.0, bottom, width * 0.5 + 300.0, top)
        ui.rect(*strip, (0.024, 0.030, 0.042), 0.94)
        ui.frame(*strip, 1.4, ASH_SILVER, 0.35)
        for rect, active in ((yes, False), (no, False)):
            ui.rect(*rect, (0.55, 0.60, 0.68), 0.10)
            ui.frame(*rect, 1.4, ASH_SILVER, 0.45)

    def _draw_settings_shapes(self, ui, width: int, height: int) -> None:
        layout = self._settings_layout(width, height)
        x0, y0, x1, y1 = layout["panel"]
        ui.rect(0.0, 0.0, width, height, (0.0, 0.0, 0.0), 0.24)
        ui.rect(x0, y0, x1, y1, (0.024, 0.030, 0.042), 0.97)
        ui.frame(x0, y0, x1, y1, 1.5, ASH_SILVER, 0.42)
        ui.line(x0 + 26.0, y1 - 62.0, x1 - 26.0, y1 - 62.0, 1.0, ASH_SILVER, 0.28)

        rows = layout["rows"]
        if self._controls_open:
            # Controls sub-view: divider above Debug/Dev section + Back button frame
            ui.line(x0 + 26.0, y0 + 228.0, x1 - 26.0, y0 + 228.0, 1.0, ASH_SILVER, 0.18)
            back = rows["back"]
            ui.rect(*back, ASH_SILVER, 0.07)
            ui.frame(*back, 1.3, ASH_SILVER, 0.45)
            return

        for row_id, rect in rows.items():
            if row_id == "back":
                continue
            ui.line(rect[0], rect[1], rect[2], rect[1], 1.0, ASH_SILVER, 0.06)

        row_ids = self._settings_row_ids()
        selected = rows[row_ids[self._settings_row]]
        ui.rect(
            selected[0] - 10.0,
            selected[1] + 3.0,
            selected[2] + 8.0,
            selected[3] - 3.0,
            (0.55, 0.60, 0.68),
            0.055,
        )
        ui.rect(
            selected[0] - 10.0,
            selected[1] + 7.0,
            selected[0] - 8.0,
            selected[3] - 7.0,
            ASH_SILVER,
            0.55,
        )

        vx0, vy0, vx1, vy1 = layout["volume"]
        mid = (vy0 + vy1) * 0.5
        ui.rect(vx0, mid - 2.0, vx1, mid + 2.0, (0.55, 0.60, 0.68), 0.24)
        knob_x = vx0 + (vx1 - vx0) * self.settings.master_volume
        ui.rect(vx0, mid - 2.0, knob_x, mid + 2.0, ASH_SILVER, 0.80)
        ui.circle(knob_x, mid, 6.0, ASH_SILVER, 0.95, segments=16)

        for row_id, on in (
            ("mute", self.settings.muted),
            ("vsync", self.settings.vsync),
        ):
            tx0, ty0, tx1, ty1 = layout["toggles"][row_id]
            cy = (ty0 + ty1) * 0.5
            radius = (ty1 - ty0) * 0.5
            if on:
                ui.rect(tx0 + radius, ty0, tx1 - radius, ty1, ASH_SILVER, 0.62)
                ui.circle(tx0 + radius, cy, radius, ASH_SILVER, 0.62, segments=14)
                ui.circle(tx1 - radius, cy, radius, ASH_SILVER, 0.62, segments=14)
                ui.circle(tx1 - radius, cy, radius - 4.0, (0.04, 0.05, 0.07), 0.95, segments=14)
            else:
                ui.frame(tx0, ty0, tx1, ty1, 1.3, ASH_SILVER, 0.32)
                ui.circle(tx0 + radius, cy, radius - 5.0, ASH_SILVER, 0.35, segments=12)

        for mode, chip in layout["chips"].items():
            active = self.settings.display_mode == mode
            if active:
                ui.rect(*chip, ASH_SILVER, 0.12)
                ui.rect(chip[0], chip[1], chip[2], chip[1] + 2.0, ASH_SILVER, 0.70)
            ui.frame(*chip, 1.2, ASH_SILVER, 0.45 if active else 0.18)

        for key, direction in (
            ("resolution_prev", -1),
            ("resolution_next", 1),
        ):
            rect = layout[key]
            cx = (rect[0] + rect[2]) * 0.5
            cy = (rect[1] + rect[3]) * 0.5
            enabled = self.settings.display_mode != "borderless"
            ui.arrow(
                cx,
                cy,
                direction,
                5.0,
                2.0,
                ASH_SILVER,
                0.72 if enabled else 0.18,
            )

        # Refresh rate arrows only controllable in windowed mode
        refresh_controllable = layout.get("refresh_controllable", False)
        if "refresh_prev" in layout:
            for key, direction in (
                ("refresh_prev", -1),
                ("refresh_next", 1),
            ):
                rect = layout[key]
                cx = (rect[0] + rect[2]) * 0.5
                cy = (rect[1] + rect[3]) * 0.5
                ui.arrow(
                    cx,
                    cy,
                    direction,
                    5.0,
                    2.0,
                    ASH_SILVER,
                    0.72 if refresh_controllable else 0.18,
                )

        back = rows["back"]
        ui.rect(*back, ASH_SILVER, 0.08)
        ui.frame(*back, 1.3, ASH_SILVER, 0.42)

    def _draw_text_centred_at(
        self,
        text: str,
        centre_x: float,
        y: float,
        size: int,
        color: tuple[float, float, float],
    ) -> None:
        """Draw one bitmap-font line centred on an arbitrary x coordinate."""
        x = centre_x - len(text) * 6 * size * 0.5
        self.text.draw(text, max(0.0, x), y, size, color)

    def _draw_text_right_at(
        self,
        text: str,
        right_x: float,
        y: float,
        size: int,
        color: tuple[float, float, float],
    ) -> None:
        """Draw one bitmap-font line ending at an arbitrary x coordinate."""
        self.text.draw(text, right_x - len(text) * 6 * size, y, size, color)

    def _draw_settings_text(self, width: int, height: int) -> None:
        """Draw labels and values for the settings panel (or Controls sub-view)."""
        layout = self._settings_layout(width, height)
        x0, y0, x1, y1 = layout["panel"]
        rows = layout["rows"]

        if self._controls_open:
            self._draw_centered_text("CONTROLS", y1 - 42.0, 3, ASH_SILVER)
            gameplay_binds = (
                ("WASD", "MOVE"),
                ("MOUSE", "AIM RETICLE"),
                ("LMB", "SHADOW BOLT - SHATTER LAMP"),
                ("RMB HOLD", "GRAB BLOCK OR AIM LAMP"),
                ("SCROLL", "ROTATE BLOCK OR AIM LAMP"),
                ("SPACE", "SHADOW DASH"),
                ("E / RMB", "TOGGLE SWITCH LEVER"),
                ("R / M / P", "RESTART / MUTE / PAUSE"),
            )
            debug_binds = (
                ("F2", "DEBUG OVERLAY"),
                ("F2 THEN U", "UNLOCK ALL ROOMS"),
                ("G / N", "GOD MODE / SKIP ROOM"),
                ("F3 / F4", "SHADOW SENSE / BACKDROP FOG"),
                ("F5", "RELOAD ROOM AND SHADERS"),
            )
            y = y1 - 92.0
            self.text.draw("GAMEPLAY", x0 + 34.0, y, 2, ASH_SILVER)
            y -= 28.0
            for key, desc in gameplay_binds:
                self.text.draw(key, x0 + 38.0, y, 2, ASH_SILVER)
                self._draw_text_right_at(desc, x1 - 38.0, y, 2, UI_MUTED)
                y -= 25.0

            y = y0 + 200.0
            self.text.draw("DEBUG / DEV", x0 + 34.0, y, 2, ASH_SILVER)
            y -= 26.0
            for key, desc in debug_binds:
                self.text.draw(key, x0 + 38.0, y, 2, ASH_SILVER)
                self._draw_text_right_at(desc, x1 - 38.0, y, 2, UI_MUTED)
                y -= 23.0

            back = rows["back"]
            self._draw_text_centred_at(
                "BACK",
                (back[0] + back[2]) * 0.5,
                (back[1] + back[3]) * 0.5 - 7.0,
                2,
                ASH_SILVER,
            )
            return

        self._draw_centered_text("SETTINGS", y1 - 42.0, 3, ASH_SILVER)

        row_ids = self._settings_row_ids()
        selected = row_ids[self._settings_row]
        labels = {
            "volume": "MASTER VOLUME",
            "mute": "MUTE",
            "mode": "DISPLAY MODE",
            "resolution": "RESOLUTION",
            "vsync": "VSYNC",
            "controls": "CONTROLS",
        }
        if "refresh" in rows:
            labels["refresh"] = "REFRESH RATE"
        for row_id, label in labels.items():
            rect = rows[row_id]
            cy = (rect[1] + rect[3]) * 0.5
            colour = ASH_SILVER if row_id == selected else UI_MUTED
            self.text.draw(label, x0 + 38.0, cy - 7.0, 2, colour)

        ctrl_cy = (rows["controls"][1] + rows["controls"][3]) * 0.5
        self._draw_text_right_at(
            "VIEW",
            x1 - 36.0,
            ctrl_cy - 7.0,
            2,
            ASH_SILVER if selected == "controls" else UI_MUTED,
        )

        volume_cy = (rows["volume"][1] + rows["volume"][3]) * 0.5
        # The 5x7 atlas has no '%' glyph, so show a bare integer percentage.
        self._draw_text_right_at(
            f"{round(self.settings.master_volume * 100):d}",
            x1 - 36.0,
            volume_cy - 7.0,
            2,
            ASH_SILVER,
        )

        for row_id, on in (
            ("mute", self.settings.muted),
            ("vsync", self.settings.vsync),
        ):
            toggle = layout["toggles"][row_id]
            cy = (rows[row_id][1] + rows[row_id][3]) * 0.5
            self._draw_text_right_at(
                "ON" if on else "OFF",
                toggle[0] - 14.0,
                cy - 7.0,
                2,
                ASH_SILVER if on else UI_MUTED,
            )

        mode_cy = (rows["mode"][1] + rows["mode"][3]) * 0.5
        for mode, chip in layout["chips"].items():
            active = self.settings.display_mode == mode
            self._draw_text_centred_at(
                DISPLAY_MODE_LABELS[mode],
                (chip[0] + chip[2]) * 0.5,
                mode_cy - 7.0,
                2,
                ASH_SILVER if active else UI_MUTED,
            )

        resolution_rect = layout["resolution_value"]
        resolution_cy = (rows["resolution"][1] + rows["resolution"][3]) * 0.5
        resolution_enabled = self.settings.display_mode != "borderless"
        self._draw_text_centred_at(
            self._resolution_label(),
            (resolution_rect[0] + resolution_rect[2]) * 0.5,
            resolution_cy - 7.0,
            2,
            ASH_SILVER if resolution_enabled else UI_MUTED,
        )

        # Refresh rate - always shown, but dimmed in borderless (not controllable)
        if "refresh" in rows:
            refresh_rect = layout["refresh_value"]
            refresh_cy = (rows["refresh"][1] + rows["refresh"][3]) * 0.5
            refresh_controllable = layout.get("refresh_controllable", False)
            self._draw_text_centred_at(
                self._refresh_label(),
                (refresh_rect[0] + refresh_rect[2]) * 0.5,
                refresh_cy - 7.0,
                2,
                ASH_SILVER if refresh_controllable else UI_MUTED,
            )

        back = rows["back"]
        self._draw_text_centred_at(
            "BACK",
            (back[0] + back[2]) * 0.5,
            (back[1] + back[3]) * 0.5 - 7.0,
            2,
            ASH_SILVER,
        )

    def _draw_minimal_ui_text(self, width: int, height: int) -> None:
        """Render minimalist Monument Valley typography for title, intro, pause bar, levels, and ending."""
        if self._ui_mode == "title":
            # Text breathes in over the clean slate instead of popping on.
            t = min(1.0, self._title_elapsed / config.TITLE_TEXT_FADE_TIME)
            self._draw_centered_text(
                "LIGHT-BENDER", height * 0.58, 5, self._faded_color(ASH_SILVER, 1.0 - t)
            )
            self._draw_centered_text(
                "THE LAST LIGHTHOUSE",
                height * 0.50,
                2,
                self._faded_color(UI_MUTED, 1.0 - t),
            )
            return

        if self._ui_mode == "level_intro":
            numeral = _ROMAN[self.room_index] if self.room_index < len(_ROMAN) else str(self.room_index + 1)
            title = f"{numeral}   {self.room.name.upper()}"
            whisper = _ROOM_WHISPERS.get(self.room.name, self.room.hint.upper())
            # Fade the chapter card in as the camera settles, then out on start.
            in_t = min(1.0, self._intro_elapsed / 0.6)
            out_t = 1.0 - self._intro_fade_out if self._intro_fade_out > 0.0 else 0.0
            hide = max(1.0 - in_t, out_t)
            self._draw_centered_text(
                title, height * 0.55, 4, self._faded_color(ASH_SILVER, hide)
            )
            self._draw_centered_text(
                whisper, height * 0.47, 2, self._faded_color(UI_MUTED, hide)
            )
            return

        if self._ui_mode == "paused":
            if self._settings_open:
                self._draw_settings_text(width, height)
                return
            if self._bar_hover and not self._quit_confirm:
                label = self._bar_label(self._bar_hover)
                rect = self._pause_bar_buttons(width, height).get(self._bar_hover)
                if rect is not None:
                    cx = (rect[0] + rect[2]) * 0.5
                    # For right-side buttons, align label to left of icon; for left-side, right of icon
                    if cx > width * 0.5:
                        # Right side: right-align label to icon's left edge minus gap
                        self._draw_text_right_at(
                            label,
                            rect[0] - 8.0,
                            height - config.UI_BAR_HEIGHT - 24.0,
                            2,
                            ASH_SILVER,
                        )
                    else:
                        # Left side: left-align label to icon's right edge plus gap
                        self._draw_text_centred_at(
                            label,
                            cx,
                            height - config.UI_BAR_HEIGHT - 24.0,
                            2,
                            ASH_SILVER,
                        )
            if self._quit_confirm:
                yes, no = self._quit_prompt_buttons(width, height)
                cy = (yes[1] + yes[3]) * 0.5
                self._draw_centered_text("QUIT TO DESKTOP?", cy + 32.0, 2, UI_AMBER)
                self._draw_text_centred_at("YES", (yes[0] + yes[2]) * 0.5, cy - 7.0, 2, ASH_SILVER)
                self._draw_text_centred_at("NO", (no[0] + no[2]) * 0.5, cy - 7.0, 2, ASH_SILVER)
            return

        if self._ui_mode == "levels":
            self._draw_centered_text("CHAPTERS", height * 0.72, 3, UI_MUTED)
            count = len(config.ROOM_SEQUENCE)
            spacing = min(280.0, (width - 240.0) / max(1, count))
            start_x = width * 0.5 - spacing * (count - 1) * 0.5
            cy = height * 0.52
            for idx, name in enumerate(self._room_names_cache):
                nx = start_x + idx * spacing
                numeral = _ROMAN[idx] if idx < len(_ROMAN) else str(idx + 1)
                unlocked = idx < self._unlocked_rooms
                done = idx in self._completed_rooms
                col = ASH_SILVER if unlocked else SLATE
                adv_n = 6 * 4
                self.text.draw(numeral, nx - len(numeral) * adv_n * 0.5, cy + 16.0, 4, col)
                adv_s = 6 * 2
                label = f"{name}" + ("  ." if done else "")
                self.text.draw(label, nx - len(label) * adv_s * 0.5, cy - 22.0, 2, col if unlocked else SLATE)
            self._draw_centered_text("TITLE", 66.0, 2, UI_MUTED)
            return

        if self._ui_mode == "victory" or self.state.state is GameState.VICTORY:
            self._draw_centered_text("THE LAST LIGHTHOUSE", height * 0.64, 3, ASH_SILVER)
            self._draw_centered_text("THE LIGHTHOUSE KEEPS WHAT THE SEA FORGETS", height * 0.54, 2, UI_MUTED)
            self._draw_centered_text("BELOW THE DROWNED LAMPS STILL REMEMBER", height * 0.49, 2, UI_MUTED)
            self._draw_centered_text("FOLLOW THE SHADOW HOME", height * 0.44, 2, ASH_SILVER)
            return

        if self.state.state is GameState.DEAD:
            self._draw_centered_text("BLEACHED", height * 0.52, 4, UI_AMBER)
            return

        # Active gameplay: zero persistent HUD text; Room 1 tutorial whisper ONLY on first grab.
        if self._ui_mode == "playing" and self.room_index == 0 and self._grabbing and not self._tutorial_rotated:
            self._draw_centered_text("SCROLL TO ROTATE", 36.0, 2, UI_MUTED)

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

    @staticmethod
    def _faded_color(
        color: tuple[float, float, float], t: float
    ) -> tuple[float, float, float]:
        """Lerp a UI colour toward the dark veil so text can fade without alpha."""
        veil = (0.018, 0.022, 0.030)
        t = max(0.0, min(1.0, t))
        return tuple(c + (v - c) * t for c, v in zip(color, veil))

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
            # Restore system cursor
            try:
                glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_NORMAL)
            except Exception:
                pass
            self._closed = True

    # -- QA ------------------------------------------------------------------
    def selftest(self, frames: int = 120) -> None:
        self._ui_mode = "playing"
        self._fade_alpha = 0.0
        self._fade_dir = 0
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
