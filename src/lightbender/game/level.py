"""Headless level schema, validation and light-geometry helpers.

Owner: D4.  This module is pure data: it never imports OpenGL and never touches
the window or the running game.  The manager turns a :class:`Room` into D3
entities and feeds :func:`room_cones` / :func:`room_casters` into D2's lightmap.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lightbender import config
from lightbender.render.shadow_volume import Cone, is_lit

Vec2 = tuple[float, float]
Vec3 = tuple[float, float, float]
Bounds = tuple[float, float, float, float]

_BOUNDS_EPS = 1e-9
_WALL_OVERLAP_EPS = 1e-6
_ROTATE_STEP_DEG = 15.0


class LevelError(Exception):
    """Raised when a level file violates the room schema."""


@dataclass(slots=True)
class Exit:
    """The exit disk on the floor."""

    x: float
    z: float
    radius: float


@dataclass(slots=True)
class Wall:
    """An axis-aligned wall box, centred at ``(x, z)``."""

    x: float
    z: float
    w: float
    d: float
    h: float


@dataclass(slots=True)
class BlockSpec:
    """A movable 1u-grid block footprint."""

    x: float
    z: float
    w: float
    d: float
    angle_deg: float


@dataclass(slots=True)
class LampSpec:
    """A static floor spotlight."""

    x: float
    z: float
    dir: Vec2
    cone_deg: float
    range: float
    color: Vec3
    sweep_deg: float = 0.0
    sweep_speed: float = 0.0
    shatterable: bool = True
    aimable: bool = False
    aim_arc_deg: float = 120.0
    aim_speed_deg: float = 90.0


@dataclass(slots=True)
class SignalSpec:
    """A signal source that can drive gate state."""

    id: str
    type: str          # "switch" | "plate" | "sensor" | "timer"
    x: float = 0.0
    z: float = 0.0
    radius: float = 1.0
    mode: str = "hold"         # switch: "latch"|"momentary"; plate: "hold"; timer: "oneshot"
    want: str = "dark"         # sensor: "dark"|"lit"
    seconds: float = 4.0       # timer: duration
    trigger: str = ""          # timer: signal id that starts it


@dataclass(slots=True)
class GateSpec:
    """A conditional wall/gate that opens when its required signals are satisfied."""

    x: float
    z: float
    w: float
    d: float
    h: float
    requires: list[str]        # signal ids that must be satisfied
    op: str = "and"            # "and" | "or" over requires


@dataclass(slots=True)
class BackdropSpec:
    """Optional per-room backdrop fog/atmosphere settings."""

    fog_start: float = 0.25   # units beyond the bounds where fog begins
    fog_end: float = 6.0      # units beyond the bounds where fog is opaque
    wall_fade: float = 0.0    # wall top fade height 0..1.2 (0 = no fade)


@dataclass(slots=True)
class Room:
    """Plain data read from one JSON level file."""

    name: str
    hint: str
    bounds: Bounds
    spawn: Vec2
    exit: Exit
    walls: list[Wall]
    blocks: list[BlockSpec]
    lamps: list[LampSpec]
    signals: list[SignalSpec]
    gates: list[GateSpec]
    backdrop: BackdropSpec


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------
def _require(data: dict[str, Any], key: str, path: str) -> Any:
    if key not in data:
        raise LevelError(f"{path}{key} is required (missing)")
    return data[key]


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LevelError(f"{path} must be a number (got {value!r})")
    result = float(value)
    if not math.isfinite(result):
        raise LevelError(f"{path} must be finite (got {value!r})")
    return result


def _string(data: dict[str, Any], key: str, path: str) -> str:
    value = _require(data, key, path)
    if not isinstance(value, str) or not value.strip():
        raise LevelError(f"{path}{key} must be a non-empty string (got {value!r})")
    return value


def _vector(value: Any, path: str, length: int) -> tuple[float, ...]:
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise LevelError(f"{path} must be a list of {length} numbers (got {value!r})")
    return tuple(_number(item, f"{path}[{index}]") for index, item in enumerate(value))


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise LevelError(f"{path} must be an object (got {value!r})")
    return value


def _inside(x: float, z: float, bounds: Bounds) -> bool:
    xmin, xmax, zmin, zmax = bounds
    return (
        xmin - _BOUNDS_EPS <= x <= xmax + _BOUNDS_EPS
        and zmin - _BOUNDS_EPS <= z <= zmax + _BOUNDS_EPS
    )


def _wall_aabb(wall: Wall) -> Bounds:
    half_w, half_d = wall.w * 0.5, wall.d * 0.5
    return (wall.x - half_w, wall.x + half_w, wall.z - half_d, wall.z + half_d)


def _wall_footprint(wall: Wall) -> list[Vec2]:
    """Return an axis-aligned wall box as four corners, CCW in XZ."""
    hw, hd = wall.w * 0.5, wall.d * 0.5
    return [
        (wall.x - hw, wall.z - hd),
        (wall.x + hw, wall.z - hd),
        (wall.x + hw, wall.z + hd),
        (wall.x - hw, wall.z + hd),
    ]


def _block_footprint(block: BlockSpec) -> list[Vec2]:
    """Return the block's four corners, CCW in XZ, rotated about its centre."""
    half_w, half_d = block.w * 0.5, block.d * 0.5
    angle = math.radians(block.angle_deg)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    corners = (
        (-half_w, -half_d),
        (half_w, -half_d),
        (half_w, half_d),
        (-half_w, half_d),
    )
    return [
        (
            block.x + x * cos_a + z * sin_a,
            block.z - x * sin_a + z * cos_a,
        )
        for x, z in corners
    ]


# ---------------------------------------------------------------------------
# Parsers (each parser also validates its own fields)
# ---------------------------------------------------------------------------
def _parse_exit(data: dict[str, Any], bounds: Bounds) -> Exit:
    raw = _object(_require(data, "exit", ""), "exit")
    x = _number(_require(raw, "x", "exit."), "exit.x")
    z = _number(_require(raw, "z", "exit."), "exit.z")
    radius = _number(_require(raw, "radius", "exit."), "exit.radius")
    if radius <= 0.0:
        raise LevelError(f"exit.radius must be > 0 (got {radius})")
    if not _inside(x, z, bounds):
        raise LevelError(f"exit must be inside bounds (got x={x}, z={z})")
    return Exit(x=x, z=z, radius=radius)


def _parse_wall(value: Any, index: int, bounds: Bounds) -> Wall:
    path = f"walls[{index}]."
    raw = _object(value, f"walls[{index}]")
    x = _number(_require(raw, "x", path), f"{path}x")
    z = _number(_require(raw, "z", path), f"{path}z")
    w = _number(_require(raw, "w", path), f"{path}w")
    d = _number(_require(raw, "d", path), f"{path}d")
    h = _number(_require(raw, "h", path), f"{path}h")
    for name, amount in (("w", w), ("d", d), ("h", h)):
        if amount <= 0.0:
            raise LevelError(f"{path}{name} must be > 0 (got {amount})")
    xmin, xmax, zmin, zmax = bounds
    if (
        x - w * 0.5 < xmin - _BOUNDS_EPS
        or x + w * 0.5 > xmax + _BOUNDS_EPS
        or z - d * 0.5 < zmin - _BOUNDS_EPS
        or z + d * 0.5 > zmax + _BOUNDS_EPS
    ):
        raise LevelError(
            f"{path}must be fully inside bounds "
            f"(got x={x}, z={z}, w={w}, d={d})"
        )
    return Wall(x=x, z=z, w=w, d=d, h=h)


def _parse_block(value: Any, index: int, bounds: Bounds) -> BlockSpec:
    path = f"blocks[{index}]."
    raw = _object(value, f"blocks[{index}]")
    x = _number(_require(raw, "x", path), f"{path}x")
    z = _number(_require(raw, "z", path), f"{path}z")
    w = _number(_require(raw, "w", path), f"{path}w")
    d = _number(_require(raw, "d", path), f"{path}d")
    angle_deg = _number(_require(raw, "angle_deg", path), f"{path}angle_deg")
    for name, amount in (("w", w), ("d", d)):
        if amount <= 0.0:
            raise LevelError(f"{path}{name} must be > 0 (got {amount})")
    notches = angle_deg / _ROTATE_STEP_DEG
    if abs(notches - round(notches)) > 1e-9:
        raise LevelError(
            f"{path}angle_deg must be a multiple of {_ROTATE_STEP_DEG:g} "
            f"(got {angle_deg})"
        )
    block = BlockSpec(x=x, z=z, w=w, d=d, angle_deg=angle_deg)
    for corner_x, corner_z in _block_footprint(block):
        if not _inside(corner_x, corner_z, bounds):
            raise LevelError(
                f"{path}footprint must be inside bounds "
                f"(got x={x}, z={z}, w={w}, d={d}, angle_deg={angle_deg})"
            )
    return block


def _parse_lamp(value: Any, index: int) -> LampSpec:
    path = f"lamps[{index}]."
    raw = _object(value, f"lamps[{index}]")
    x = _number(_require(raw, "x", path), f"{path}x")
    z = _number(_require(raw, "z", path), f"{path}z")
    direction = _vector(_require(raw, "dir", path), f"{path}dir", 2)
    cone_deg = _number(_require(raw, "cone_deg", path), f"{path}cone_deg")
    light_range = _number(_require(raw, "range", path), f"{path}range")
    color = _vector(_require(raw, "color", path), f"{path}color", 3)
    sweep_deg = _number(raw["sweep_deg"], f"{path}sweep_deg") if "sweep_deg" in raw else 0.0
    sweep_speed = _number(raw["sweep_speed"], f"{path}sweep_speed") if "sweep_speed" in raw else 0.0
    shatterable = raw.get("shatterable", True)
    if not isinstance(shatterable, bool):
        raise LevelError(f"{path}shatterable must be true or false (got {shatterable!r})")

    aimable = raw.get("aimable", False)
    if not isinstance(aimable, bool):
        raise LevelError(f"{path}aimable must be true or false (got {aimable!r})")

    aim_arc_deg = _number(raw.get("aim_arc_deg", 120.0), f"{path}aim_arc_deg")
    if aim_arc_deg < 0.0 or aim_arc_deg > 360.0:
        raise LevelError(f"{path}aim_arc_deg must be within 0..360 (got {aim_arc_deg})")

    aim_speed_deg = _number(raw.get("aim_speed_deg", 90.0), f"{path}aim_speed_deg")
    if aim_speed_deg <= 0.0:
        raise LevelError(f"{path}aim_speed_deg must be > 0 (got {aim_speed_deg})")

    if math.hypot(direction[0], direction[1]) == 0.0:
        raise LevelError(f"{path}dir must be non-zero (got {list(direction)})")
    if not 1.0 <= cone_deg <= 360.0:
        raise LevelError(f"{path}cone_deg must be within 1..360 (got {cone_deg})")
    if light_range <= 0.0:
        raise LevelError(f"{path}range must be > 0 (got {light_range})")
    if any(channel < 0.0 or channel > 1.0 for channel in color):
        raise LevelError(
            f"{path}color must be 3 floats in 0..1 (got {list(color)})"
        )
    if sweep_deg < 0.0 or sweep_deg > 360.0:
        raise LevelError(
            f"{path}sweep_deg must be within 0..360 (got {sweep_deg})"
        )
    if sweep_deg > 0.0 and sweep_speed <= 0.0:
        raise LevelError(
            f"{path}sweep_speed must be > 0 when sweep_deg is used "
            f"(got {sweep_speed})"
        )

    return LampSpec(
        x=x,
        z=z,
        dir=(direction[0], direction[1]),
        cone_deg=cone_deg,
        range=light_range,
        color=(color[0], color[1], color[2]),
        sweep_deg=sweep_deg,
        sweep_speed=sweep_speed,
        shatterable=shatterable,
        aimable=aimable,
        aim_arc_deg=aim_arc_deg,
        aim_speed_deg=aim_speed_deg,
    )


# ---------------------------------------------------------------------------
# Signal / Gate parsers
# ---------------------------------------------------------------------------
def _parse_signal(value: Any, index: int) -> SignalSpec:
    path = f"signals[{index}]."
    raw = _object(value, f"signals[{index}]")

    signal_id = _string(raw, "id", path)
    if not signal_id:
        raise LevelError(f"{path}id must be a non-empty string")

    signal_type = _string(raw, "type", path)
    if signal_type not in ("switch", "plate", "sensor", "timer"):
        raise LevelError(
            f"{path}type must be 'switch', 'plate', 'sensor', or 'timer' "
            f"(got {signal_type!r})"
        )

    x = _number(raw.get("x", 0.0), f"{path}x")
    z = _number(raw.get("z", 0.0), f"{path}z")
    radius = _number(raw.get("radius", 1.0), f"{path}radius")
    if radius <= 0.0:
        raise LevelError(f"{path}radius must be > 0 (got {radius})")

    mode = raw.get("mode", "hold")
    if signal_type == "switch":
        if mode not in ("latch", "momentary"):
            raise LevelError(
                f"{path}mode must be 'latch' or 'momentary' for switch "
                f"(got {mode!r})"
            )
    elif signal_type == "plate":
        if mode != "hold":
            raise LevelError(
                f"{path}mode must be 'hold' for plate (got {mode!r})"
            )
    elif signal_type == "timer":
        if mode != "oneshot":
            raise LevelError(
                f"{path}mode must be 'oneshot' for timer (got {mode!r})"
            )
    elif signal_type == "sensor":
        # sensors are continuous; mode field not used
        pass

    want = raw.get("want", "dark")
    if signal_type == "sensor":
        if want not in ("dark", "lit"):
            raise LevelError(
                f"{path}want must be 'dark' or 'lit' for sensor "
                f"(got {want!r})"
            )

    seconds = _number(raw.get("seconds", 4.0), f"{path}seconds")
    if signal_type == "timer" and seconds <= 0.0:
        raise LevelError(f"{path}seconds must be > 0 for timer (got {seconds})")

    trigger = raw.get("trigger", "")
    if signal_type == "timer" and not trigger:
        raise LevelError(f"{path}trigger is required for timer (signal id)")

    return SignalSpec(
        id=signal_id,
        type=signal_type,
        x=x,
        z=z,
        radius=radius,
        mode=mode,
        want=want,
        seconds=seconds,
        trigger=trigger,
    )


def _parse_gate(value: Any, index: int, bounds: Bounds) -> GateSpec:
    path = f"gates[{index}]."
    raw = _object(value, f"gates[{index}]")

    x = _number(_require(raw, "x", path), f"{path}x")
    z = _number(_require(raw, "z", path), f"{path}z")
    w = _number(_require(raw, "w", path), f"{path}w")
    d = _number(_require(raw, "d", path), f"{path}d")
    h = _number(_require(raw, "h", path), f"{path}h")
    for name, amount in (("w", w), ("d", d), ("h", h)):
        if amount <= 0.0:
            raise LevelError(f"{path}{name} must be > 0 (got {amount})")

    xmin, xmax, zmin, zmax = bounds
    if (
        x - w * 0.5 < xmin - _BOUNDS_EPS
        or x + w * 0.5 > xmax + _BOUNDS_EPS
        or z - d * 0.5 < zmin - _BOUNDS_EPS
        or z + d * 0.5 > zmax + _BOUNDS_EPS
    ):
        raise LevelError(
            f"{path}must be fully inside bounds "
            f"(got x={x}, z={z}, w={w}, d={d})"
        )

    requires = _require(raw, "requires", path)
    if not isinstance(requires, list):
        raise LevelError(f"{path}requires must be a list of signal ids (got {requires!r})")
    for req in requires:
        if not isinstance(req, str):
            raise LevelError(f"{path}requires items must be strings (got {req!r})")

    op = raw.get("op", "and")
    if op not in ("and", "or"):
        raise LevelError(f"{path}op must be 'and' or 'or' (got {op!r})")

    return GateSpec(
        x=x,
        z=z,
        w=w,
        d=d,
        h=h,
        requires=requires,
        op=op,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def validate_room(data: Any) -> None:
    """Validate a decoded JSON object against the room schema.

    Raises :class:`LevelError` with the offending field name and value.
    """
    _parse_room(data)


def _parse_room(data: Any) -> Room:
    root = _object(data, "level root")
    name = _string(root, "name", "")
    hint = _string(root, "hint", "")

    bounds_values = _vector(_require(root, "bounds", ""), "bounds", 4)
    bounds: Bounds = (
        bounds_values[0],
        bounds_values[1],
        bounds_values[2],
        bounds_values[3],
    )
    xmin, xmax, zmin, zmax = bounds
    if not (xmin < xmax and zmin < zmax):
        raise LevelError(
            f"bounds must satisfy xmin < xmax and zmin < zmax (got {list(bounds)})"
        )

    spawn_values = _vector(_require(root, "spawn", ""), "spawn", 2)
    spawn: Vec2 = (spawn_values[0], spawn_values[1])
    if not _inside(spawn[0], spawn[1], bounds):
        raise LevelError(f"spawn must be inside bounds (got {list(spawn)})")

    exit_spec = _parse_exit(root, bounds)

    raw_walls = _require(root, "walls", "")
    if not isinstance(raw_walls, list):
        raise LevelError(f"walls must be a list (got {raw_walls!r})")
    walls = [
        _parse_wall(value, index, bounds) for index, value in enumerate(raw_walls)
    ]
    for first in range(len(walls)):
        ax0, ax1, az0, az1 = _wall_aabb(walls[first])
        for second in range(first + 1, len(walls)):
            bx0, bx1, bz0, bz1 = _wall_aabb(walls[second])
            if (
                min(ax1, bx1) - max(ax0, bx0) > _WALL_OVERLAP_EPS
                and min(az1, bz1) - max(az0, bz0) > _WALL_OVERLAP_EPS
            ):
                raise LevelError(
                    f"walls[{first}] and walls[{second}] overlap "
                    f"(aabb={list(_wall_aabb(walls[first]))} vs "
                    f"{list(_wall_aabb(walls[second]))})"
                )

    raw_blocks = _require(root, "blocks", "")
    if not isinstance(raw_blocks, list):
        raise LevelError(f"blocks must be a list (got {raw_blocks!r})")
    if len(raw_blocks) > config.MAX_CASTERS:
        raise LevelError(
            f"blocks has {len(raw_blocks)} entries, MAX_CASTERS={config.MAX_CASTERS}"
        )
    blocks = [
        _parse_block(value, index, bounds) for index, value in enumerate(raw_blocks)
    ]

    raw_lamps = _require(root, "lamps", "")
    if not isinstance(raw_lamps, list):
        raise LevelError(f"lamps must be a list (got {raw_lamps!r})")
    if len(raw_lamps) > config.MAX_LAMPS:
        raise LevelError(
            f"lamps has {len(raw_lamps)} entries, MAX_LAMPS={config.MAX_LAMPS}"
        )
    lamps = [
        _parse_lamp(value, index) for index, value in enumerate(raw_lamps)
    ]

    # Optional signals (new mechanic: plates, switches, sensors, timers).
    raw_signals = root.get("signals", [])
    if not isinstance(raw_signals, list):
        raise LevelError(f"signals must be a list (got {raw_signals!r})")
    if len(raw_signals) > 32:
        raise LevelError(
            f"signals has {len(raw_signals)} entries, maximum is 32"
        )
    signals = [
        _parse_signal(value, index) for index, value in enumerate(raw_signals)
    ]
    # Check for duplicate signal IDs.
    signal_ids = [s.id for s in signals]
    if len(signal_ids) != len(set(signal_ids)):
        seen = set()
        for sid in signal_ids:
            if sid in seen:
                raise LevelError(f"duplicate signal id: {sid!r}")
            seen.add(sid)

    # Optional gates (conditional walls that open when signals are satisfied).
    raw_gates = root.get("gates", [])
    if not isinstance(raw_gates, list):
        raise LevelError(f"gates must be a list (got {raw_gates!r})")
    if len(raw_gates) > 32:
        raise LevelError(
            f"gates has {len(raw_gates)} entries, maximum is 32"
        )
    gates = [
        _parse_gate(value, index, bounds) for index, value in enumerate(raw_gates)
    ]
    # Validate that gate `requires` reference existing signal IDs.
    valid_signal_ids = set(signal_ids)
    for gate in gates:
        for req in gate.requires:
            if req not in valid_signal_ids:
                raise LevelError(
                    f"gate at ({gate.x}, {gate.z}) references unknown signal id {req!r}"
                )

    # Optional backdrop fog settings (validated loudly per RULES D.34).
    # fog_start is the distance outside the room bounds where fog begins;
    # fog_end is the distance outside the bounds where fog becomes opaque.
    backdrop: BackdropSpec = BackdropSpec()
    if "backdrop" in root:
        raw_backdrop = _object(root["backdrop"], "backdrop")
        if "fog_start" in raw_backdrop:
            fog_start = _number(raw_backdrop["fog_start"], "backdrop.fog_start")
            backdrop.fog_start = max(0.0, min(20.0, fog_start))
        if "fog_end" in raw_backdrop:
            fog_end = _number(raw_backdrop["fog_end"], "backdrop.fog_end")
            backdrop.fog_end = max(0.25, min(40.0, fog_end))
        if backdrop.fog_end <= backdrop.fog_start:
            backdrop.fog_end = backdrop.fog_start + 0.25
        if "wall_fade" in raw_backdrop:
            wall_fade = _number(raw_backdrop["wall_fade"], "backdrop.wall_fade")
            backdrop.wall_fade = max(0.0, min(1.2, wall_fade))

    return Room(
        name=name,
        hint=hint,
        bounds=bounds,
        spawn=spawn,
        exit=exit_spec,
        walls=walls,
        blocks=blocks,
        lamps=lamps,
        signals=signals,
        gates=gates,
        backdrop=backdrop,
    )


def load_room(path: str | Path) -> Room:
    """Read and validate one JSON level file."""
    source = Path(path)
    try:
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as error:
        raise LevelError(f"cannot read level file {source}: {error}") from error
    except json.JSONDecodeError as error:
        raise LevelError(f"invalid JSON in {source}: {error}") from error

    validate_room(data)
    return _parse_room(data)


def room_cones(room: Room) -> list[Cone]:
    """Project every lamp onto the floor as a D2 :class:`Cone`."""
    return [
        Cone(
            pos=(lamp.x, lamp.z),
            facing=(lamp.dir[0], lamp.dir[1]),
            cone_deg=lamp.cone_deg,
            range=lamp.range,
        )
        for lamp in room.lamps
    ]


def room_casters(room: Room) -> list[list[Vec2]]:
    """Return every static wall and starting block footprint for the lightmap.

    Walls are floor occluders even though they are short: the lightmap is a 2D
    gameplay truth, so a wall that blocks movement between the player and a lamp
    must also block that lamp's light.  Blocks remain the only *movable* casters
    and stay subject to ``MAX_CASTERS``; walls are static geometry.
    """
    return [
        *(_wall_footprint(wall) for wall in room.walls),
        *(_block_footprint(block) for block in room.blocks),
    ]


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def _line_points(start: Vec2, end: Vec2, step: float = 0.25) -> list[Vec2]:
    dx, dz = end[0] - start[0], end[1] - start[1]
    distance = math.hypot(dx, dz)
    steps = max(1, int(distance / step))
    return [
        (start[0] + dx * (index / steps), start[1] + dz * (index / steps))
        for index in range(steps + 1)
    ]


def _selftest() -> None:
    import copy

    room_path = Path(__file__).resolve().parents[3] / "levels" / "room01.json"
    room = load_room(room_path)

    assert len(room.lamps) == 1, f"room01 must have 1 lamp, got {len(room.lamps)}"
    assert 1 <= len(room.lamps) <= config.MAX_LAMPS, (
        f"lamp count {len(room.lamps)} outside 1..MAX_LAMPS={config.MAX_LAMPS}"
    )
    assert len(room.blocks) == 1, f"room01 must have 1 block, got {len(room.blocks)}"
    assert len(room.walls) <= 8, f"room01 must have at most 8 walls, got {len(room.walls)}"

    xmin, xmax, zmin, zmax = room.bounds
    for block in room.blocks:
        for corner_x, corner_z in _block_footprint(block):
            assert (
                xmin <= corner_x <= xmax and zmin <= corner_z <= zmax
            ), f"block footprint corner {(corner_x, corner_z)} outside bounds"

    with room_path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    fixtures: list[tuple[str, str, dict[str, Any]]] = []

    missing_spawn = copy.deepcopy(raw)
    missing_spawn.pop("spawn")
    fixtures.append(("missing spawn", "spawn", missing_spawn))

    spawn_outside = copy.deepcopy(raw)
    spawn_outside["spawn"] = [0.0, 100.0]
    fixtures.append(("spawn outside bounds", "spawn", spawn_outside))

    overlapping_walls = copy.deepcopy(raw)
    overlapping_walls["walls"] = [
        copy.deepcopy(overlapping_walls["walls"][0]),
        copy.deepcopy(overlapping_walls["walls"][0]),
    ]
    fixtures.append(("overlapping walls", "walls", overlapping_walls))

    too_many_lamps = copy.deepcopy(raw)
    too_many_lamps["lamps"] = [
        copy.deepcopy(too_many_lamps["lamps"][0])
        for _ in range(config.MAX_LAMPS + 1)
    ]
    fixtures.append(("too many lamps", "lamps", too_many_lamps))

    zero_cone = copy.deepcopy(raw)
    zero_cone["lamps"][0]["cone_deg"] = 0.0
    fixtures.append(("cone_deg zero", "cone_deg", zero_cone))

    negative_range = copy.deepcopy(raw)
    negative_range["lamps"][0]["range"] = -1.0
    fixtures.append(("negative range", "range", negative_range))

    errors = 0
    for label, field, corrupt in fixtures:
        try:
            validate_room(corrupt)
        except LevelError as error:
            assert field in str(error), (
                f"{label}: error did not name {field!r}: {error}"
            )
            errors += 1
        else:
            raise AssertionError(f"{label}: validate_room accepted corrupt data")
    assert errors == 6, f"expected 6 corrupt fixtures to fail, got {errors}"

    # --- Solvability check -------------------------------------------------
    from lightbender.game.exposure import ExposureMeter
    from lightbender.render.shadow_volume import in_cone, point_in_convex

    cones = room_cones(room)
    starting_casters = room_casters(room)
    assert len(starting_casters) == len(room.walls) + len(room.blocks), (
        "room_casters must include every wall and block"
    )
    # A wall between the lamp and a point must shadow that point; the same wall
    # must not darken a clear point beside it.
    assert in_cone((9.5, 3.0), cones[0]), "wall-occlusion sample is outside the cone"
    assert not is_lit((9.5, 3.0), cones, starting_casters, room.bounds), (
        "wall does not occlude the lamp"
    )
    assert is_lit((9.5, 0.0), cones, starting_casters, room.bounds), (
        "clear point was incorrectly shadowed"
    )

    solution_block_pos: Vec2 = (-7.0, -7.0)
    moved_room = copy.deepcopy(room)
    moved_room.blocks[0].x = solution_block_pos[0]
    moved_room.blocks[0].z = solution_block_pos[1]
    solved_casters = room_casters(moved_room)

    step = 0.05
    samples = _line_points(room.spawn, (room.exit.x, room.exit.z), step)
    dt = step / config.MOVE_SPEED

    def walk_bleaches(casters: list[list[Vec2]]) -> bool:
        meter = ExposureMeter()
        for point in samples:
            if meter.update(
                dt, lit=is_lit(point, cones, casters, room.bounds)
            ):
                return True
        return False

    direct_died = walk_bleaches(starting_casters)
    assert direct_died, "direct run reached the exit without bleaching out"

    meter = ExposureMeter()
    for point in samples:
        meter.update(dt, lit=is_lit(point, cones, solved_casters, room.bounds))
    solved_left = meter.value
    assert solved_left >= 35.0, (
        f"solved run reached the exit with only {solved_left:.1f} exposure"
    )

    solved_lit = sum(
        is_lit(point, cones, solved_casters, room.bounds) for point in samples
    )
    solved_pct = 100.0 * solved_lit / len(samples)
    assert solved_pct <= 5.0, (
        f"solved route is {solved_pct:.1f}% lit, need <= 5%"
    )

    # The solution must extend a shadow, not plug the lamp: sample the lamp's
    # cone bounding square at 0.25 u and keep the lit fraction of in-cone points.
    cone = cones[0]
    cone_step = 0.25
    cone_x0 = cone.pos[0] - cone.range
    cone_z0 = cone.pos[1] - cone.range
    cone_x_count = int((2.0 * cone.range) / cone_step)
    cone_z_count = int((2.0 * cone.range) / cone_step)
    in_cone_count = 0
    lit_in_cone = 0
    for x_index in range(cone_x_count + 1):
        sample_x = cone_x0 + x_index * cone_step
        for z_index in range(cone_z_count + 1):
            point = (sample_x, cone_z0 + z_index * cone_step)
            if in_cone(point, cone):
                in_cone_count += 1
                if is_lit(point, cones, solved_casters, room.bounds):
                    lit_in_cone += 1
    cone_left = (
        100.0 * lit_in_cone / in_cone_count if in_cone_count else 0.0
    )
    assert cone_left >= 25.0, (
        f"solution leaves only {cone_left:.1f}% of the lamp cone lit, need >= 25%"
    )

    def inside_wall(point: Vec2) -> bool:
        for wall in room.walls:
            half_w, half_d = wall.w * 0.5, wall.d * 0.5
            if (
                wall.x - half_w <= point[0] <= wall.x + half_w
                and wall.z - half_d <= point[1] <= wall.z + half_d
            ):
                return True
        return False

    def shadow_grab_point(
        center: Vec2, casters: list[list[Vec2]], block: BlockSpec
    ) -> Vec2 | None:
        footprint = _block_footprint(block)
        radius = 0.25
        for x_index in range(-6, 7):
            for z_index in range(-6, 7):
                point = (
                    center[0] + x_index * radius,
                    center[1] + z_index * radius,
                )
                distance = math.hypot(
                    point[0] - center[0], point[1] - center[1]
                )
                if distance < 1.0 or distance > config.GRAB_RANGE:
                    continue
                if inside_wall(point) or point_in_convex(point, footprint):
                    continue
                if not is_lit(point, cones, casters, room.bounds):
                    return point
        return None

    start_shadow = shadow_grab_point(
        (room.blocks[0].x, room.blocks[0].z),
        starting_casters,
        room.blocks[0],
    )
    assert start_shadow is not None, (
        "no shadowed, non-wall grab point within GRAB_RANGE of the block start"
    )
    solution_shadow = shadow_grab_point(
        (moved_room.blocks[0].x, moved_room.blocks[0].z),
        solved_casters,
        moved_room.blocks[0],
    )
    assert solution_shadow is not None, (
        "no shadowed, non-wall grab point within GRAB_RANGE of the solution cell"
    )

    print(
        "LEVEL_TEST_OK errors={} direct_died={} solved_left={:.1f} "
        "solved_lit={:.1f}% cone_left={:.1f}%".format(
            errors, int(direct_died), solved_left, solved_pct, cone_left
        )
    )


if __name__ == "__main__":
    import sys

    try:
        _selftest()
    except Exception as error:  # noqa: BLE001 - the CLI must report one clear line
        print(f"LEVEL_TEST_FAIL: {error}")
        sys.exit(1)
