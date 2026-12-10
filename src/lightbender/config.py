"""Locked tuning constants. Owner: D0 Manager. Do not edit from a department."""
from __future__ import annotations

import sys
from pathlib import Path

# --- Paths ------------------------------------------------------------------
ROOT = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
SHADER_DIR = ROOT / "shaders"

# --- Window -----------------------------------------------------------------
WINDOW_WIDTH = 1600
WINDOW_HEIGHT = 900
WINDOW_TITLE = "Light-Bender — The Last Lighthouse"
# Windows taskbar identity. Without an explicit AppUserModelID the window is
# grouped with python.exe and inherits its icon, whatever the window sets.
TASKBAR_APP_ID = "fyseo.Light-Bender"
MAX_FRAME_DT = 0.25
CLEAR_COLOR = (7 / 255, 10 / 255, 15 / 255, 1.0)  # #070A0F

# --- Camera (fixed yaw, no rotation) ----------------------------------------
CAMERA_YAW_DEG = 45.0
CAMERA_PITCH_DEG = 52.0
CAMERA_FOV_DEG = 38.0
CAMERA_DISTANCE = 18.0
CAMERA_FOLLOW_K = 7.0
CAMERA_LOOK_AHEAD = 0.8
CAMERA_SETTLE_TIME = 0.7
# Title -> level cinematic: the camera starts lifted and cranes down into the
# locked 3/4 play view. Yaw/pitch never change; only the eye height moves.
CAMERA_REVEAL_LIFT = 6.0
CAMERA_REVEAL_TIME = 1.6
# How long the level-intro card holds after the reveal before auto-starting.
INTRO_AUTO_ADVANCE = 2.8

# --- UI / cinematic veils ----------------------------------------------------
# Alpha of the dark veil over the composite. 1.0 is a clean slate; the title
# deliberately hides the live level behind it.
UI_FADE_SPEED = 2.0
TITLE_VEIL = 1.0
MENU_VEIL = 0.72
INTRO_VEIL = 0.30
TITLE_TEXT_FADE_TIME = 0.9
# Pause bar and settings panel geometry (pixels).
UI_BAR_HEIGHT = 56.0
UI_ICON_BUTTON = 32.0
UI_ICON_SPACING = 46.0
SETTINGS_PANEL_WIDTH = 720.0
SETTINGS_PANEL_HEIGHT = 590.0
SETTINGS_ROW_HEIGHT = 50.0

# --- World ------------------------------------------------------------------
GRID_CELL = 1.0
WALL_HEIGHT = 1.2
MAX_LAMPS = 6
MAX_CASTERS = 8
LIGHTMAP_SIZE = 1024

# --- Rooms ------------------------------------------------------------------
ROOM_DIR = ROOT / "levels"
# Play order for the Gate 4 sequence. The manager appends a room here in the
# same commit that adds its JSON, so ordering is explicit and a missing file
# fails loudly at load instead of silently skipping a room (RULES D.34).
# Room 5 remains a draft outside the sequence until its combined route passes
# tools/validate_level.py and live verification (Gate 4 is not yet passed).
ROOM_SEQUENCE: tuple[str, ...] = (
    "room01.json",
    "room02.json",
    "lockworks.json",
)
ROOM_CARD_SECONDS = 2.0

# Dev flag: unlock all rooms in the sequence immediately at startup.
# Default False for normal progression; toggle live anytime in debug mode (F2 -> U).
DEV_UNLOCK_ALL_ROOMS = False

# --- Player -----------------------------------------------------------------
MOVE_SPEED = 5.4
ACCEL = 40.0
DECEL = 55.0
PLAYER_RADIUS = 0.35
PLAYER_HEIGHT = 1.7

# --- Abilities --------------------------------------------------------------
BOLT_SPEED = 22.0
BOLT_COST = 8.0
BOLT_COOLDOWN = 0.33
BOLT_SNAP_CONE_DEG = 12.0
BOLT_SNAP_RANGE = 9.0
LAMP_SHATTER_TIME = 4.0
LAMP_FLICKER_TIME = 0.5

GRAB_RANGE = 1.6
ROTATE_STEP_DEG = 15.0
DASH_DISTANCE = 4.5
DASH_TIME = 0.18
DASH_COOLDOWN = 1.2
DASH_COST = 18.0

# --- Readability ------------------------------------------------------------
# Non-light cue: unlit geometry near the player gets a faint cool lift so walls
# remain readable without pretending the area is lit or affecting is_lit().
SHADOW_SENSE_RADIUS = 5.0
SHADOW_SENSE_STRENGTH = 0.05
SHADOW_SENSE_COLOR = (0.35, 0.55, 0.78)

# --- Exposure ---------------------------------------------------------------
EXPOSURE_MAX = 100.0
# 30/s => 3.33 s from full to bleachout. At 22/s (4.55 s) no crossing in a
# 24x24 room could ever be lethal, so light stopped feeling dangerous in the
# first playtest. Gate 3 room design assumes 30/s.
EXPOSURE_DRAIN_FULL = 30.0
EXPOSURE_DRAIN_PENUMBRA = 8.0
EXPOSURE_REGEN = 30.0
EXPOSURE_REGEN_DELAY = 0.6
EXPOSURE_RESPAWN = 60.0
