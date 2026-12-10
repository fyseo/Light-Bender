"""Gate 3 verbs: aim, grab/slide/rotate, bolt, dash, movement, bolt stepping.

Pure w.r.t. the world object passed in; no OpenGL imports (``camera`` is pure
math); no module-level mutable state. Positions are XZ (feet at y=0); angles
are radians, CCW from +Y, ``(sin a, cos a)`` = look direction.
"""
from __future__ import annotations

import math
import sys

import glm

from lightbender import config
from lightbender.game.collision import (
    Box,
    box_from_block,
    circle_penetration,
    move_and_slide,
    overlaps_any,
    segment_box_hit,
    snap_to_cell,
)
from lightbender.game.entities import Block, Bolt, Lamp, Player

# --- contract constants (from config; task-fixed literals named here) -------
GRAB_RANGE = float(config.GRAB_RANGE)
ROTATE_STEP_RAD = math.radians(float(config.ROTATE_STEP_DEG))
BOLT_COST = float(config.BOLT_COST)
BOLT_COOLDOWN = float(config.BOLT_COOLDOWN)
BOLT_SPEED = float(config.BOLT_SPEED)
BOLT_SNAP_CONE_DEG = float(config.BOLT_SNAP_CONE_DEG)
BOLT_SNAP_RANGE = float(config.BOLT_SNAP_RANGE)
DASH_DISTANCE = float(config.DASH_DISTANCE)
DASH_TIME = float(config.DASH_TIME)
DASH_COOLDOWN = float(config.DASH_COOLDOWN)
DASH_COST = float(config.DASH_COST)
MOVE_SPEED = float(config.MOVE_SPEED)
ACCEL = float(config.ACCEL)
DECEL = float(config.DECEL)
PLAYER_RADIUS = float(config.PLAYER_RADIUS)

BOLT_LIFE = 0.6          # contract: bolt life in seconds
BOLT_SPAWN_OFFSET = 0.6  # spawn this far ahead of the player
BOLT_HIT_PAD = 0.15      # generous hitbox padding
BOLT_HIT_RADIUS = 0.35   # lamp hit radius
GRAB_CLAMP_EXTRA = 0.5   # update_grab target clamp slack beyond GRAB_RANGE

_EPS = 1e-9
_COLLIDE_EPS = 1e-4      # "small epsilon" for resolved-vs-attempted
_BOUNDS_MARGIN = 1e-3    # dash landing must be inside bounds by this margin
_TWO_PI = 2.0 * math.pi


# --- small helpers -----------------------------------------------------------

def _vec_xz(value, default: tuple[float, float] = (0.0, 0.0)) -> tuple[float, float]:
    """Extract (x, z) from a glm vec2/vec3, 2/3-tuple, or None."""
    if value is None:
        return default
    x_attr = getattr(value, "x", None)
    if x_attr is not None and not isinstance(value, (tuple, list)):
        z_attr = getattr(value, "z", None)
        if z_attr is None:
            z_attr = getattr(value, "y", 0.0)
        return (float(x_attr), float(z_attr))
    seq = list(value)
    if len(seq) == 0:
        return default
    x = float(seq[0])
    z = float(seq[1]) if len(seq) > 1 else 0.0
    return (x, z)


def _aim_xz(aim) -> tuple[float, float] | None:
    """Aim point as (x, z); None if aim is None or non-finite."""
    if aim is None:
        return None
    try:
        x, z = _vec_xz(aim)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(x) and math.isfinite(z)):
        return None
    return (x, z)


def _player_xz(player: Player) -> tuple[float, float]:
    return (float(player.pos.x), float(player.pos.z))


def _player_radius(world) -> float:
    radius = getattr(world.player, "radius", None)
    if radius:
        return float(radius)
    return PLAYER_RADIUS


def _norm2(x: float, z: float) -> tuple[float, float] | None:
    """Unit XZ vector, or None if (near) zero length."""
    length = math.hypot(x, z)
    if length < _EPS:
        return None
    return (x / length, z / length)


# --- point-in-polygon (convex, CCW in XZ) ------------------------------------

def _point_in_convex(poly, x: float, z: float, eps: float = 1e-9) -> bool:
    """True if (x, z) is inside or on a convex CCW polygon."""
    n = len(poly)
    if n < 3:
        return False
    for i in range(n):
        ax, az = float(poly[i][0]), float(poly[i][1])
        bx, bz = float(poly[(i + 1) % n][0]), float(poly[(i + 1) % n][1])
        cross = (bx - ax) * (z - az) - (bz - az) * (x - ax)
        if cross < -eps:
            return False
    return True


# --- oriented box overlap (separating axis theorem) --------------------------

def _box_corners(box: Box) -> list[tuple[float, float]]:
    """4 corners of an OBB in world XZ (same convention as collision/entities)."""
    cx, cz = float(box.center[0]), float(box.center[1])
    hx, hz = abs(float(box.half[0])), abs(float(box.half[1]))
    angle = float(box.angle)
    c = math.cos(angle)
    s = math.sin(angle)
    out = []
    for lx, lz in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)):
        out.append((cx + c * lx + s * lz, cz - s * lx + c * lz))
    return out


def _sat_axes(box: Box) -> list[tuple[float, float]]:
    """Unit edge normals of an OBB."""
    angle = float(box.angle)
    return [(math.cos(angle), -math.sin(angle)), (math.sin(angle), math.cos(angle))]


def _boxes_overlap(a: Box, b: Box, eps: float = 1e-9) -> bool:
    """True if two oriented rectangles overlap (touching does not count)."""
    ca = _box_corners(a)
    cb = _box_corners(b)
    for ax, az in _sat_axes(a) + _sat_axes(b):
        pa = [px * ax + pz * az for px, pz in ca]
        pb = [px * ax + pz * az for px, pz in cb]
        if max(pa) <= min(pb) + eps or max(pb) <= min(pa) + eps:
            return False
    return True


def _other_boxes(world, block: Block) -> list[Box]:
    """All collision boxes except ``block`` itself: walls, closed gates, and other live blocks."""
    boxes: list[Box] = list(world.walls)
    closed_gates = getattr(world, "closed_gate_boxes", None)
    if callable(closed_gates):
        boxes.extend(closed_gates())
    for other in world.blocks:
        if other is block or other.id == block.id:
            continue
        if not getattr(other, "alive", True):
            continue
        boxes.append(box_from_block(other))
    return boxes


def _placement_legal(world, block: Block, cell: tuple[int, int], angle: float) -> bool:
    """Cell placement legality: no wall/block overlap; player not on top."""
    new_box = Box(
        center=(float(cell[0]), float(cell[1])),
        half=(float(block.size[0]) * 0.5, float(block.size[1]) * 0.5),
        angle=float(angle),
    )
    for other in _other_boxes(world, block):
        if _boxes_overlap(new_box, other):
            return False
    px, pz = _player_xz(world.player)
    if overlaps_any((px, pz), _player_radius(world), [new_box]):
        return False
    return True


def _rotation_legal(world, block: Block, new_angle: float) -> bool:
    """Rotation legality: rotated box overlaps no wall or other block."""
    new_box = Box(
        center=(float(block.pos.x), float(block.pos.z)),
        half=(float(block.size[0]) * 0.5, float(block.size[1]) * 0.5),
        angle=float(new_angle),
    )
    for other in _other_boxes(world, block):
        if _boxes_overlap(new_box, other):
            return False
    return True


def _find_block(world, block_id) -> Block | None:
    """Find a live block by id."""
    for block in world.blocks:
        if block.id == block_id and getattr(block, "alive", True):
            return block
    return None


def _clamp_cell_within(
    cell: tuple[int, int], px: float, pz: float, max_dist: float
) -> tuple[int, int]:
    """Clamp an integer cell so its centre is within ``max_dist`` of (px, pz)."""
    req = (int(cell[0]), int(cell[1]))
    cx, cz = req
    for _ in range(8):
        dx = cx - px
        dz = cz - pz
        d = math.hypot(dx, dz)
        if d <= max_dist + _EPS:
            break
        scale = (max_dist - _EPS) / d
        cx, cz = snap_to_cell((px + dx * scale, pz + dz * scale))
    if math.hypot(cx - px, cz - pz) > max_dist + _EPS:
        # Fallback: nearest in-range cell to the originally requested one.
        base = snap_to_cell((px, pz))
        reach = int(math.ceil(max_dist)) + 1
        best: tuple[tuple[float, float], tuple[int, int]] | None = None
        for ix in range(base[0] - reach, base[0] + reach + 1):
            for iz in range(base[1] - reach, base[1] + reach + 1):
                dd = math.hypot(ix - px, iz - pz)
                if dd > max_dist + _EPS:
                    continue
                score = ((ix - req[0]) ** 2 + (iz - req[1]) ** 2, dd)
                if best is None or score < best[0]:
                    best = (score, (ix, iz))
        if best is not None:
            cx, cz = best[1]
    return (int(cx), int(cz))


# --- 1. aim -------------------------------------------------------------------

def aim_point(camera, mouse_px, viewport) -> tuple[float, float] | None:
    """Ground (y=0) point under the cursor, or None if the ray misses.

    ``viewport`` = (width_px, height_px); ``mouse_px`` GLFW top-left origin.
    NDC: ``nx = mx/w*2-1``, ``ny = 1 - my/h*2``; delegates to
    ``camera.ground_point(nx, ny, w/h)``; returns ``(x, z)``.
    """
    try:
        width = float(viewport[0])
        height = float(viewport[1])
    except (TypeError, ValueError, IndexError):
        return None
    if width <= 0.0 or height <= 0.0:
        return None
    mx, my = _vec_xz(mouse_px)
    nx = mx / width * 2.0 - 1.0
    ny = 1.0 - my / height * 2.0
    aspect = width / height
    point = camera.ground_point(nx, ny, aspect)
    if point is None:
        return None
    return (float(point.x), float(point.z))


# --- 2. grab / slide ----------------------------------------------------------

def try_grab(world, aim) -> int | None:
    """Grab the nearest unheld block within GRAB_RANGE that the cursor is on.

    Cursor is "on" a block when its footprint contains ``aim`` or ``aim`` is
    within GRAB_RANGE of its centre. On success ``player.held = block.id``,
    ``block.held = True``; returns the id, else None.
    """
    aim_xz = _aim_xz(aim)
    if aim_xz is None:
        return None
    player = world.player
    px, pz = _player_xz(player)
    ax, az = aim_xz

    best: Block | None = None
    best_dist = math.inf
    for block in world.blocks:
        if not getattr(block, "alive", True) or block.held:
            continue
        bx = float(block.pos.x)
        bz = float(block.pos.z)
        center_dist = math.hypot(bx - px, bz - pz)
        if center_dist > GRAB_RANGE + _EPS:
            continue  # centre must be within GRAB_RANGE of the player
        # Cursor must also be near the block.
        on_block = _point_in_convex(block.footprint(), ax, az)
        near_cursor = math.hypot(bx - ax, bz - az) <= GRAB_RANGE + _EPS
        if not (on_block or near_cursor):
            continue
        if center_dist < best_dist:
            best = block
            best_dist = center_dist

    if best is None:
        return None
    player.held = best.id
    best.held = True
    return best.id


def update_grab(world, aim, dt: float) -> None:
    """Slide the held block to the snapped, clamped cell under ``aim``.

    Target = ``snap_to_cell(aim)``, clamped so the cell centre stays within
    GRAB_RANGE + 0.5 of the player. Moves iff the block's box at the new cell
    overlaps no wall/other block and does not overlap the player's circle;
    rejected moves leave the block unchanged. No tween. ``dt`` unused.

    Held block currently occupies its cell; when nothing is held this is a
    no-op.
    """
    del dt  # no tween; instant placement
    aim_xz = _aim_xz(aim)
    if aim_xz is None:
        return
    player = world.player
    if player.held is None:
        return
    block = _find_block(world, player.held)
    if block is None:
        return

    px, pz = _player_xz(player)
    raw_cell = snap_to_cell(aim_xz)
    cell = _clamp_cell_within(raw_cell, px, pz, GRAB_RANGE + GRAB_CLAMP_EXTRA)

    if not _placement_legal(world, block, cell, block.angle):
        return  # rejecting a move leaves the block where it was
    block.pos = glm.vec3(float(cell[0]), 0.0, float(cell[1]))
    block.cell = (int(cell[0]), int(cell[1]))


def release_grab(world) -> None:
    """Snap the held block to the nearest cell (if legal); clear held flags."""
    player = world.player
    held_id = player.held
    if held_id is not None:
        block = _find_block(world, held_id)
        if block is not None:
            cell = snap_to_cell((float(block.pos.x), float(block.pos.z)))
            if _placement_legal(world, block, cell, block.angle):
                block.pos = glm.vec3(float(cell[0]), 0.0, float(cell[1]))
                block.cell = (int(cell[0]), int(cell[1]))
            block.held = False
    player.held = None


# --- 3. rotate ----------------------------------------------------------------

def try_rotate(world, notches: int) -> bool:
    """Rotate the held block (or nearest within GRAB_RANGE) by notches * step.

    +ROTATE_STEP_DEG per notch; instant (the contract's 0.1 s tween is
    deferred - rotation applies immediately and atomically). Rejected
    (return False, no change) if the rotated box would overlap a wall or
    another block. After 24 notches the angle returns to the original
    modulo 2*pi.
    """
    try:
        notches = int(notches)
    except (TypeError, ValueError):
        return False
    player = world.player

    block: Block | None = None
    if player.held is not None:
        block = _find_block(world, player.held)
    if block is None:
        px, pz = _player_xz(player)
        best_dist = math.inf
        for candidate in world.blocks:
            if not getattr(candidate, "alive", True) or candidate.held:
                continue
            d = math.hypot(float(candidate.pos.x) - px, float(candidate.pos.z) - pz)
            if d <= GRAB_RANGE + _EPS and d < best_dist:
                block = candidate
                best_dist = d
    if block is None:
        return False

    new_angle = float(block.angle) + notches * ROTATE_STEP_RAD
    if not _rotation_legal(world, block, new_angle):
        return False
    block.angle = new_angle
    # Stored angle is not renormalized; 24 notches returns to the original
    # value modulo 2*pi (within floating-point accumulation).
    return True


# --- 3b. aim lamp -------------------------------------------------------------

def try_grab_lamp(world, aim) -> int | None:
    """Grab the nearest aimable lamp within GRAB_RANGE that the cursor is on.

    Cursor is "on" a lamp when aim is within GRAB_RANGE of its centre.
    On success ``player.held_lamp = lamp.id``; returns the id, else None.
    """
    aim_xz = _aim_xz(aim)
    if aim_xz is None:
        return None
    player = world.player
    px, pz = _player_xz(player)
    ax, az = aim_xz

    best: Lamp | None = None
    best_dist = math.inf
    for lamp in world.lamps:
        if not getattr(lamp, "alive", True) or not lamp.aimable:
            continue
        lx = float(lamp.pos.x)
        lz = float(lamp.pos.z)
        center_dist = math.hypot(lx - px, lz - pz)
        if center_dist > GRAB_RANGE + _EPS:
            continue  # centre must be within GRAB_RANGE of the player
        # Cursor must also be near the lamp.
        near_cursor = math.hypot(lx - ax, lz - az) <= GRAB_RANGE + _EPS
        if not near_cursor:
            continue
        if center_dist < best_dist:
            best = lamp
            best_dist = center_dist

    if best is None:
        return None
    player.held_lamp = best.id
    return best.id


def release_lamp(world) -> None:
    """Release the currently held aimable lamp."""
    player = world.player
    player.held_lamp = None


def try_aim_lamp(world, notches: int) -> bool:
    """Rotate the held aimable lamp by notches * ROTATE_STEP_DEG (15 deg per wheel notch).

    Clamped to the lamp's ``aim_arc_deg``. Returns True if the lamp angle changed.
    """
    try:
        notches = int(notches)
    except (TypeError, ValueError):
        return False
    if notches == 0:
        return False
    player = world.player
    if player.held_lamp is None:
        return False
    lamp = _find_lamp(world, player.held_lamp)
    if lamp is None:
        return False
    before = lamp._aim_offset
    delta_deg = notches * float(config.ROTATE_STEP_DEG)
    lamp.rotate_aim(delta_deg)
    return abs(lamp._aim_offset - before) > 1e-9


def try_toggle_switch(world, aim=None):
    """Toggle the nearest switch within reach (and near ``aim`` when provided).

    Returns the toggled Signal, or None if no switch is in range.
    """
    signals = getattr(world, "signals", None)
    if not signals:
        return None
    aim_xz = _aim_xz(aim) if aim is not None else None
    px, pz = _player_xz(world.player)
    best = None
    best_dist = math.inf
    for signal in signals:
        if signal.type != "switch":
            continue
        sx, sz = float(signal.pos.x), float(signal.pos.z)
        reach = max(GRAB_RANGE, float(signal.radius) + 0.6)
        dist = math.hypot(sx - px, sz - pz)
        if dist > reach + _EPS:
            continue
        if aim_xz is not None and math.hypot(sx - aim_xz[0], sz - aim_xz[1]) > reach + _EPS:
            continue
        if dist < best_dist:
            best = signal
            best_dist = dist
    if best is None:
        return None
    best.toggle()
    return best


def _find_lamp(world, lamp_id: int) -> Lamp | None:
    for lamp in world.lamps:
        if lamp.id == lamp_id:
            return lamp
    return None


# --- 4. bolt ------------------------------------------------------------------

def _solid_boxes(world) -> list[Box]:
    """Return walls, closed gates, and live block boxes used for bolt and snap occlusion."""
    closed_gates = getattr(world, "closed_gate_boxes", None)
    gate_boxes = closed_gates() if callable(closed_gates) else []
    return [
        *world.walls,
        *gate_boxes,
        *(box_from_block(block) for block in world.blocks if getattr(block, "alive", True)),
    ]


def _snap_lamp(world, px: float, pz: float, dirx: float, dirz: float) -> Lamp | None:
    """Closest live, unobstructed lamp inside the snap cone and range."""
    cone_rad = math.radians(BOLT_SNAP_CONE_DEG)
    best: Lamp | None = None
    best_dist = math.inf
    for lamp in world.lamps:
        if not getattr(lamp, "alive", True):
            continue
        lamp_x = float(lamp.pos.x)
        lamp_z = float(lamp.pos.z)
        lx = lamp_x - px
        lz = lamp_z - pz
        dist = math.hypot(lx, lz)
        if dist < _EPS or dist > BOLT_SNAP_RANGE + _EPS:
            continue
        ux = lx / dist
        uz = lz / dist
        dot = max(-1.0, min(1.0, ux * dirx + uz * dirz))
        if math.acos(dot) > cone_rad + 1e-12:
            continue
        if any(
            segment_box_hit((px, pz), (lamp_x, lamp_z), box) is not None
            for box in _solid_boxes(world)
        ):
            continue
        if dist < best_dist:
            best = lamp
            best_dist = dist
    return best


def try_bolt(world, aim) -> Bolt | None:
    """Fire a shadow-bolt at ``aim``; snap to a nearby lamp in the aim cone.

    Returns None (nothing changes) if ``player.bolt_cooldown > 0`` or the
    meter cannot spend BOLT_COST. Direction = normalize(aim - player.xz);
    among unobstructed lamps within BOLT_SNAP_CONE_DEG of that direction and
    BOLT_SNAP_RANGE of the player, the closest is re-aimed at its XZ centre.
    Spawns at player.xz + dir*0.6 (y=0), clamped to the near face of any solid
    so a thin wall in front of the player cannot be skipped, vel = dir *
    BOLT_SPEED, life = 0.6, owner_id = player.id; appended to world.bolts;
    ``player.bolt_cooldown = BOLT_COOLDOWN``.
    """
    player = world.player
    if player.bolt_cooldown > 0.0:
        return None
    aim_xz = _aim_xz(aim)
    if aim_xz is None:
        return None
    px, pz = _player_xz(player)
    aim_dir = _norm2(aim_xz[0] - px, aim_xz[1] - pz)
    if aim_dir is None:
        return None
    dirx, dirz = aim_dir

    # Lamp snapping (aim cone measured from the pre-snap aim direction).
    snap = _snap_lamp(world, px, pz, dirx, dirz)
    if snap is not None:
        snapped = _norm2(float(snap.pos.x) - px, float(snap.pos.z) - pz)
        if snapped is not None:
            dirx, dirz = snapped

    # Cost check last: nothing above has side effects.
    if not player.meter.spend(BOLT_COST):
        return None

    muzzle_x = px + dirx * BOLT_SPAWN_OFFSET
    muzzle_z = pz + dirz * BOLT_SPAWN_OFFSET
    # The first swept hit starts at the muzzle, so spawning past a thin wall
    # would let the bolt skip it. Clamp the muzzle to the first solid contact.
    muzzle_scale = 1.0
    for box in _solid_boxes(world):
        t = segment_box_hit((px, pz), (muzzle_x, muzzle_z), box)
        if t is not None:
            muzzle_scale = min(muzzle_scale, t)
    spx = px + dirx * BOLT_SPAWN_OFFSET * muzzle_scale
    spz = pz + dirz * BOLT_SPAWN_OFFSET * muzzle_scale
    bolt = Bolt(
        id=world.new_id(),
        pos=glm.vec3(spx, 0.0, spz),
        radius=0.0,
        vel=glm.vec3(dirx * BOLT_SPEED, 0.0, dirz * BOLT_SPEED),
        life=BOLT_LIFE,
        owner_id=player.id,
    )
    world.bolts.append(bolt)
    player.facing = math.atan2(dirx, dirz)
    player.bolt_cooldown = BOLT_COOLDOWN
    return bolt


# --- 5. dash ------------------------------------------------------------------

def try_dash(world, direction) -> bool:
    """Dash DASH_DISTANCE in ``direction`` (XZ, normalized); fizzle harmlessly.

    Landing = player.xz + normalize(direction) * DASH_DISTANCE. Fizzle
    (return False; no exposure spent; no cooldown) if the dash is still on
    cooldown, landing is lit (``world.is_lit_at``), inside any collision box
    (``overlaps_any`` with PLAYER_RADIUS), or outside ``world.bounds`` (small
    margin); also if DASH_COST cannot be spent. On success
    ``meter.spend(DASH_COST)``, ``dash_left = DASH_TIME``, ``dash_dir`` (unit
    XZ), ``dash_cooldown = DASH_COOLDOWN``; return True. DASH_DISTANCE=4.5
    over DASH_TIME=0.18 s.
    """
    player = world.player
    if player.dash_cooldown > 0.0:
        return False
    dx, dz = _vec_xz(direction)
    unit = _norm2(dx, dz)
    if unit is None:
        return False
    ux, uz = unit

    px, pz = _player_xz(player)
    lx = px + ux * DASH_DISTANCE
    lz = pz + uz * DASH_DISTANCE

    # Fizzle checks happen before any exposure is spent.
    boxes = world.collision_boxes()
    if world.is_lit_at(lx, lz):
        return False
    if overlaps_any((lx, lz), _player_radius(world), boxes):
        return False
    # Reject dashes blocked mid-path by a thin wall or block so the player
    # never spends 18 exposure only to slam into an obstacle halfway across.
    if any(segment_box_hit((px, pz), (lx, lz), box) is not None for box in boxes):
        return False
    try:
        xmin, xmax, zmin, zmax = (float(v) for v in world.bounds)
    except (TypeError, ValueError):
        return False
    margin = _BOUNDS_MARGIN
    if not (xmin + margin <= lx <= xmax - margin and zmin + margin <= lz <= zmax - margin):
        return False

    if not player.meter.spend(DASH_COST):
        return False

    player.dash_left = DASH_TIME
    player.dash_dir = glm.vec3(ux, 0.0, uz)
    player.facing = math.atan2(ux, uz)
    player.dash_cooldown = DASH_COOLDOWN
    return True


# --- 6. movement --------------------------------------------------------------

def step_player(world, dt: float, move_dir) -> None:
    """Advance the player; the only place the player's position changes.

    Dash branch (``dash_left > 0``): move DASH_DISTANCE/DASH_TIME * dt along
    ``dash_dir`` (capped so total dash distance is exactly DASH_DISTANCE),
    decrement ``dash_left``, velocity = dash velocity, ignore ``move_dir``.
    Walking branch: accelerate velocity toward ``move_dir * MOVE_SPEED``
    (move_dir normalized XZ; zero stops) with ACCEL speeding up / DECEL
    slowing, move by ``velocity * dt``.
    Collide via ``move_and_slide(pos, delta, PLAYER_RADIUS, boxes)``; if the
    resolved position differs from the attempted one by more than a small
    epsilon, recompute velocity from actual displacement / dt (killing the
    into-surface component), clamped to MOVE_SPEED.
    Non-zero ``move_dir`` sets ``facing = atan2(move_dir.x, move_dir.z)``.
    Timers ``bolt_cooldown``/``dash_cooldown``/``respawn_freeze`` tick down
    (Player.update equivalent; app drives no separate player tick). Exposure
    is never modified here.
    """
    dt = max(0.0, float(dt))
    player = world.player
    px, pz = _player_xz(player)
    radius = _player_radius(world)
    boxes = world.collision_boxes()

    md_x, md_z = _vec_xz(move_dir)
    move_len = math.hypot(md_x, md_z)
    moving = move_len > _EPS
    # normalized move direction for target speed; facing uses raw move_dir
    if moving:
        md_nx = md_x / move_len
        md_nz = md_z / move_len
    else:
        md_nx = md_nz = 0.0

    if player.dash_left > 0.0:
        # --- dash branch -------------------------------------------------
        speed = DASH_DISTANCE / DASH_TIME if DASH_TIME > 0.0 else 0.0
        dash_left = float(player.dash_left)
        used = min(dt, dash_left)
        ddx = player.dash_dir.x * speed * used
        ddz = player.dash_dir.z * speed * used
        attempted = (px + ddx, pz + ddz)
        resolved = move_and_slide((px, pz), (ddx, ddz), radius, boxes)
        player.dash_left = max(0.0, dash_left - used)
        base_vel = (player.dash_dir.x * speed, player.dash_dir.z * speed)
    else:
        # --- walking branch ----------------------------------------------
        tgt_x = md_nx * MOVE_SPEED
        tgt_z = md_nz * MOVE_SPEED
        cur_x = float(player.velocity.x)
        cur_z = float(player.velocity.z)
        tgt_mag = math.hypot(tgt_x, tgt_z)
        cur_mag = math.hypot(cur_x, cur_z)
        rate = ACCEL if tgt_mag > cur_mag + _EPS else DECEL
        delta_x = tgt_x - cur_x
        delta_z = tgt_z - cur_z
        dist = math.hypot(delta_x, delta_z)
        if dist <= _EPS:
            new_vx, new_vz = tgt_x, tgt_z
        else:
            step = min(rate * dt, dist)
            new_vx = cur_x + delta_x / dist * step
            new_vz = cur_z + delta_z / dist * step

        attempted = (px + new_vx * dt, pz + new_vz * dt)
        resolved = move_and_slide((px, pz), (new_vx * dt, new_vz * dt), radius, boxes)
        base_vel = (new_vx, new_vz)

    # Collided: resolved position differs from attempted by more than epsilon.
    collided = math.hypot(resolved[0] - attempted[0], resolved[1] - attempted[1]) > _COLLIDE_EPS

    # Store position; re-push-out so float32 rounding can't leave the player
    # microscopically inside a box (move_and_slide guarantees only in float64).
    store_x, store_z = _push_out_f32(resolved[0], resolved[1], radius, boxes)
    player.pos = glm.vec3(store_x, 0.0, store_z)

    if collided:
        # Kill into-surface component: velocity from actual displacement / dt,
        # clamped to MOVE_SPEED.
        recomputed = _vel_from_displacement(store_x - px, store_z - pz, dt)
        final_vel = recomputed
    else:
        final_vel = glm.vec3(base_vel[0], 0.0, base_vel[1])
    player.velocity = glm.vec3(final_vel.x, 0.0, final_vel.z)

    if moving:
        player.facing = math.atan2(md_x, md_z)

    # Timer ticks (mirrors Player.update; called once per step).
    if dt > 0.0:
        player.bolt_cooldown = max(0.0, float(player.bolt_cooldown) - dt)
        player.dash_cooldown = max(0.0, float(player.dash_cooldown) - dt)
        player.respawn_freeze = max(0.0, float(player.respawn_freeze) - dt)


def _push_out_f32(x: float, z: float, radius: float, boxes, margin: float = 1e-5) -> tuple[float, float]:
    """Position not inside any box, safe after rounding to float32 storage."""
    px = float(x)
    pz = float(z)
    for _ in range(16):
        pen_found = False
        for box in boxes:
            pen = circle_penetration((px, pz), radius, box)
            if pen is not None:
                n, depth = pen
                push = depth + margin
                px += n[0] * push
                pz += n[1] * push
                pen_found = True
        # Re-check on the exact float32 values that will be stored.
        rounded = glm.vec3(px, 0.0, pz)
        fx = float(rounded.x)
        fz = float(rounded.z)
        f32_pen = False
        for box in boxes:
            pen = circle_penetration((fx, fz), radius, box)
            if pen is not None:
                n, depth = pen
                push = depth + margin
                px += n[0] * push
                pz += n[1] * push
                f32_pen = True
                break
        if not pen_found and not f32_pen:
            return (fx, fz)
    rounded = glm.vec3(px, 0.0, pz)
    return (float(rounded.x), float(rounded.z))


def _vel_from_displacement(actual_dx: float, actual_dz: float, dt: float) -> glm.vec3:
    """Velocity from actual displacement; clamped to MOVE_SPEED; zero dt safe."""
    if dt <= 0.0:
        return glm.vec3(0.0, 0.0, 0.0)
    vx = actual_dx / dt
    vz = actual_dz / dt
    mag = math.hypot(vx, vz)
    if mag > MOVE_SPEED:
        vx *= MOVE_SPEED / mag
        vz *= MOVE_SPEED / mag
    return glm.vec3(vx, 0.0, vz)


# --- 7. bolt stepping ---------------------------------------------------------

def _segment_circle_hit(
    a: tuple[float, float],
    b: tuple[float, float],
    center: tuple[float, float],
    radius: float,
) -> float | None:
    """Return the earliest ``t`` where segment ``a``→``b`` hits a circle."""
    dx = float(b[0]) - float(a[0])
    dz = float(b[1]) - float(a[1])
    fx = float(a[0]) - float(center[0])
    fz = float(a[1]) - float(center[1])
    radius = abs(float(radius))
    c = fx * fx + fz * fz - radius * radius
    if c <= 0.0:
        return 0.0

    quadratic = dx * dx + dz * dz
    if quadratic == 0.0:
        return None
    linear = 2.0 * (fx * dx + fz * dz)
    discriminant = linear * linear - 4.0 * quadratic * c
    if discriminant < 0.0:
        return None
    t = (-linear - math.sqrt(discriminant)) / (2.0 * quadratic)
    return t if 0.0 <= t <= 1.0 else None


def update_bolts(world, dt: float) -> None:
    """Advance bolts and resolve the earliest swept hit against lamps/solids.

    Lamps use the existing ``BOLT_HIT_RADIUS + BOLT_HIT_PAD`` circle radius;
    walls and live blocks use segment-vs-oriented-box hits. The closest
    collision wins, with solids taking precedence on an exact tie. Only travel
    inside the bolt's remaining lifetime is tested, so an expiring bolt cannot
    hit past its life. Hit or expired bolts are removed, and the existing bolt
    list is filtered in place.
    """
    kept: list[Bolt] = []
    hit_radius = BOLT_HIT_RADIUS + BOLT_HIT_PAD
    solid_boxes = _solid_boxes(world)
    for bolt in list(world.bolts):
        start = (float(bolt.pos.x), float(bolt.pos.z))
        life_before = float(bolt.life)
        bolt.update(dt, world)
        travel = min(float(dt), max(0.0, life_before))
        end = (
            start[0] + float(bolt.vel.x) * travel,
            start[1] + float(bolt.vel.z) * travel,
        )

        # Solids are considered first so they occlude lamps when hit at the
        # exact same segment parameter.
        nearest: tuple[float, Lamp | None] | None = None
        for box in solid_boxes:
            t = segment_box_hit(start, end, box)
            if t is not None and (nearest is None or t < nearest[0]):
                nearest = (t, None)
        for lamp in world.lamps:
            if not getattr(lamp, "alive", True):
                continue
            if not getattr(lamp, "shatterable", True):
                continue  # armored lamp: bolts pass through, cannot extinguish it
            center = (float(lamp.pos.x), float(lamp.pos.z))
            t = _segment_circle_hit(start, end, center, hit_radius)
            if t is not None and (nearest is None or t < nearest[0]):
                nearest = (t, lamp)

        if nearest is not None:
            hit_t, lamp = nearest
            bolt.pos = glm.vec3(
                start[0] + (end[0] - start[0]) * hit_t,
                0.0,
                start[1] + (end[1] - start[1]) * hit_t,
            )
            if lamp is not None:
                lamp.shatter()
                print(f"[bolt] lamp {lamp.id} shattered")
            else:
                print("[bolt] blocked")
            continue
        if not bolt.alive:
            continue
        kept.append(bolt)
    # Mutate in place (preserve list identity) and write back.
    world.bolts[:] = kept


# --- self-test (no GL) --------------------------------------------------------

def _make_player(px: float = 0.0, pz: float = 0.0, value: float = 100.0, pid: int = 1) -> Player:
    from lightbender.game.exposure import ExposureMeter

    return Player(
        id=pid,
        pos=glm.vec3(px, 0.0, pz),
        radius=PLAYER_RADIUS,
        velocity=glm.vec3(0.0, 0.0, 0.0),
        facing=0.0,
        spawn=glm.vec3(px, 0.0, pz),
        meter=ExposureMeter(value),
    )


def _make_block(bid: int, cx: float, cz: float, angle: float = 0.0, size=(1.0, 1.0)) -> Block:
    return Block(
        id=bid,
        pos=glm.vec3(cx, 0.0, cz),
        radius=0.5,
        size=size,
        angle=angle,
        cell=(int(round(cx)), int(round(cz))),
    )


def _make_lamp(lid: int, x: float, z: float) -> Lamp:
    from lightbender.contracts import LightSource

    return Lamp(
        id=lid,
        pos=glm.vec3(x, 0.0, z),
        radius=0.0,
        source=LightSource(
            pos=glm.vec3(x, 2.3, z),
            dir=glm.vec3(1.0, 0.0, 0.0),
            cone_deg=50.0,
            range=9.0,
            color=glm.vec3(1.0, 1.0, 1.0),
        ),
        base_range=9.0,
    )


class _FakeWorld:
    """Minimal duck-typed world for the no-GL self-test."""

    def __init__(self, player, blocks=(), lamps=(), walls=(),
                 bounds=(-100.0, 100.0, -100.0, 100.0)) -> None:
        self.player = player
        self.blocks = list(blocks)
        self.lamps = list(lamps)
        self.walls = list(walls)
        self.bolts: list[Bolt] = []
        self.bounds = bounds
        self._lit = False
        self._next_id = 1000

    def is_lit_at(self, x: float, z: float) -> bool:
        return self._lit

    def light_level_at(self, x: float, z: float) -> float:
        return 1.0 if self._lit else 0.0

    def new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def collision_boxes(self) -> list[Box]:
        return [*self.walls, *(box_from_block(b) for b in self.blocks if b.alive)]


def _angle_mod_tau(a: float) -> float:
    return math.fmod(a, _TWO_PI)


def _run_checks() -> float:
    # ---- 1. aim round-trip with a real Camera ------------------------------
    from lightbender.engine.camera import Camera

    cam = Camera()
    width, height = 800, 600
    aspect = width / height
    proj_view = cam.projection(aspect) * cam.view()

    def project_ground(px: float, pz: float) -> tuple[float, float]:
        clip = proj_view * glm.vec4(px, 0.0, pz, 1.0)
        nx = clip.x / clip.w
        ny = clip.y / clip.w
        mx = (nx + 1.0) * 0.5 * width
        my = (1.0 - ny) * 0.5 * height
        return (mx, my)

    ground_points = [(0.0, 0.0), (1.0, 0.0), (-0.5, 1.0)]
    for px, pz in ground_points:
        pixel = project_ground(px, pz)
        got = aim_point(cam, pixel, (width, height))
        assert got is not None, f"aim None for ground point {(px, pz)}"
        err = math.hypot(got[0] - px, got[1] - pz)
        assert err < 1e-3, f"aim round-trip error {err} for {(px, pz)} -> {got}"
    aim_ok = True

    # ---- 2. grab ------------------------------------------------------------
    # Block 1.2 u away, cursor on it -> grabbed.
    player = _make_player(0.0, 0.0)
    near = _make_block(2, 1.2, 0.0)
    world = _FakeWorld(player, blocks=[near])
    got = try_grab(world, (1.2, 0.0))
    assert got == 2, f"near block not grabbed: {got}"
    assert player.held == 2, f"player.held {player.held}"
    assert near.held is True, "block.held not set"

    # Block 3.0 u away, cursor on it -> NOT grabbed.
    player2 = _make_player(0.0, 0.0)
    far = _make_block(3, 3.0, 0.0)
    world2 = _FakeWorld(player2, blocks=[far])
    got2 = try_grab(world2, (3.0, 0.0))
    assert got2 is None, f"far block grabbed: {got2}"
    assert player2.held is None, "player.held set on far block"
    assert far.held is False, "far block.held set"
    grab_ok = True

    # ---- 3. clamp -----------------------------------------------------------
    player3 = _make_player(0.0, 0.0)
    held = _make_block(4, 1.0, 0.0)
    world3 = _FakeWorld(player3, blocks=[held])
    assert try_grab(world3, (1.0, 0.0)) == 4
    update_grab(world3, (10.0, 0.0), 1.0 / 60.0)
    dist = math.hypot(held.pos.x, held.pos.z)
    assert dist <= GRAB_RANGE + GRAB_CLAMP_EXTRA + 1e-6, f"clamp failed: {dist}"
    # and it actually moved toward the aim
    assert held.pos.x > 1.0, f"held block did not move: {held.pos}"

    # ---- 4. rotate ----------------------------------------------------------
    player4 = _make_player(0.0, 0.0)
    rot_block = _make_block(5, 1.0, 0.0, angle=0.0)
    world4 = _FakeWorld(player4, blocks=[rot_block])
    original_angle = rot_block.angle
    notches_done = 0
    for _ in range(24):
        ok = try_rotate(world4, 1)
        assert ok, f"notch {notches_done} rejected in open space"
        notches_done += 1
    diff = abs(_angle_mod_tau(rot_block.angle - original_angle))
    diff = min(diff, _TWO_PI - diff)
    assert diff < 1e-9, f"24 notches did not return to original: {rot_block.angle}"
    assert notches_done == 24

    # Rotation that would intersect a wall is rejected, angle unchanged.
    player5 = _make_player(0.0, 0.0)
    rot2 = _make_block(6, 1.0, 0.0, angle=0.0)
    wall = Box(center=(1.8, 0.0), half=(0.2, 0.5))
    world5 = _FakeWorld(player5, blocks=[rot2], walls=[wall])
    angle_before = rot2.angle
    ok = try_rotate(world5, 1)
    assert ok is False, "wall-intersecting rotation accepted"
    assert rot2.angle == angle_before, "rejected rotation changed angle"

    # ---- 5. bolt ------------------------------------------------------------
    player6 = _make_player(0.0, 0.0, value=50.0)
    lamp = _make_lamp(7, 3.0, 0.0)
    world6 = _FakeWorld(player6, lamps=[lamp])
    meter_before = player6.meter.value
    bolt = try_bolt(world6, (3.0, 0.0))
    assert bolt is not None, "bolt not fired"
    assert abs(player6.meter.value - (meter_before - BOLT_COST)) < 1e-9, "bolt did not cost 8"
    assert player6.bolt_cooldown == BOLT_COOLDOWN, f"cooldown {player6.bolt_cooldown}"
    assert len(world6.bolts) == 1, "bolt not pushed"
    assert bolt.life == BOLT_LIFE and bolt.owner_id == player6.id
    assert abs(glm.length(bolt.vel) - BOLT_SPEED) < 1e-6
    # cooldown blocks a second shot
    assert try_bolt(world6, (3.0, 0.0)) is None, "cooldown not enforced"
    assert len(world6.bolts) == 1

    # with 4 exposure left: returns None, spends nothing, creates no bolt
    player7 = _make_player(0.0, 0.0, value=4.0)
    world7 = _FakeWorld(player7, lamps=[_make_lamp(8, 3.0, 0.0)])
    before_value = player7.meter.value
    n_before = len(world7.bolts)
    assert try_bolt(world7, (3.0, 0.0)) is None, "bolt fired with 4 exposure"
    assert player7.meter.value == before_value, "spent exposure on failed bolt"
    assert len(world7.bolts) == n_before, "bolt created on failed shot"
    assert player7.bolt_cooldown == 0.0, "cooldown set on failed shot"

    # lamp snapping: aim slightly off the lamp within the snap cone re-aims
    player8 = _make_player(0.0, 0.0, value=50.0)
    lamp8 = _make_lamp(9, 3.0, 0.0)
    world8 = _FakeWorld(player8, lamps=[lamp8])
    snap_bolt = try_bolt(world8, (3.0, math.tan(math.radians(5.0)) * 3.0))
    assert snap_bolt is not None
    # re-aimed exactly at lamp XZ centre: velocity direction == (1,0) unit
    assert abs(snap_bolt.vel.x - BOLT_SPEED) < 1e-6 and abs(snap_bolt.vel.z) < 1e-6, \
        f"lamp snap failed: {snap_bolt.vel}"

    # A wall blocks snap acquisition and prevents a bolt from reaching a lamp.
    behind_wall_player = _make_player(0.0, 0.0, value=50.0)
    behind_wall_lamp = _make_lamp(90, 3.0, 0.0)
    snap_wall = Box(center=(1.5, 0.0), half=(0.1, 0.8))
    behind_wall_world = _FakeWorld(
        behind_wall_player, lamps=[behind_wall_lamp], walls=[snap_wall]
    )
    off_axis = (math.cos(math.radians(5.0)), math.sin(math.radians(5.0)))
    assert _snap_lamp(behind_wall_world, 0.0, 0.0, *off_axis) is None, \
        "snap selected lamp behind wall"
    blocked_bolt = try_bolt(behind_wall_world, (3.0, 0.0))
    assert blocked_bolt is not None, "wall test bolt not fired"
    for _ in range(10):
        update_bolts(behind_wall_world, 1.0 / 60.0)
        if not behind_wall_world.bolts:
            break
    assert not behind_wall_world.bolts, "wall did not remove bolt"
    assert behind_wall_lamp.shatter_left == 0.0, "wall-blocked bolt shattered lamp"

    # A live block is also solid to bolts, even though it remains a valid target.
    behind_block_player = _make_player(0.0, 0.0, value=50.0)
    behind_block_lamp = _make_lamp(91, 3.0, 0.0)
    blocker = _make_block(92, 1.5, 0.0, size=(0.2, 1.6))
    behind_block_world = _FakeWorld(
        behind_block_player, blocks=[blocker], lamps=[behind_block_lamp]
    )
    assert try_bolt(behind_block_world, (3.0, 0.0)) is not None
    for _ in range(10):
        update_bolts(behind_block_world, 1.0 / 60.0)
        if not behind_block_world.bolts:
            break
    assert not behind_block_world.bolts, "block did not remove bolt"
    assert behind_block_lamp.shatter_left == 0.0, "block-blocked bolt shattered lamp"

    # A fast diagonal bolt still hits a narrow wall during one fixed step.
    diagonal_world = _FakeWorld(
        _make_player(), walls=[Box(center=(0.18, 0.18), half=(0.02, 0.02))]
    )
    diagonal_speed = BOLT_SPEED / math.sqrt(2.0)
    diagonal_world.bolts.append(
        Bolt(
            id=diagonal_world.new_id(),
            pos=glm.vec3(0.0, 0.0, 0.0),
            radius=0.0,
            vel=glm.vec3(diagonal_speed, 0.0, diagonal_speed),
            life=BOLT_LIFE,
            owner_id=diagonal_world.player.id,
        )
    )
    update_bolts(diagonal_world, 1.0 / 60.0)
    assert not diagonal_world.bolts, "fast diagonal bolt tunneled through wall"

    # The 0.6 u muzzle offset must not spawn a bolt past a thin wall in front.
    muzzle_lamp = _make_lamp(93, 3.0, 0.0)
    muzzle_world = _FakeWorld(
        _make_player(0.0, 0.0, value=50.0),
        lamps=[muzzle_lamp],
        walls=[Box(center=(0.45, 0.0), half=(0.03, 0.8))],
    )
    muzzle_bolt = try_bolt(muzzle_world, (3.0, 0.0))
    assert muzzle_bolt is not None, "muzzle-wall bolt not fired"
    assert float(muzzle_bolt.pos.x) < 0.45, "bolt spawned past the thin wall"
    for _ in range(3):
        update_bolts(muzzle_world, 1.0 / 60.0)
        if not muzzle_world.bolts:
            break
    assert not muzzle_world.bolts, "muzzle wall did not remove bolt"
    assert muzzle_lamp.shatter_left == 0.0, "muzzle wall bolt shattered lamp"

    # A bolt may only travel inside its remaining lifetime.
    expired_lamp = _make_lamp(94, 3.0, 0.0)
    expired_world = _FakeWorld(_make_player(), lamps=[expired_lamp])
    expired_world.bolts.append(
        Bolt(
            id=expired_world.new_id(),
            pos=glm.vec3(0.0, 0.0, 0.0),
            radius=0.0,
            vel=glm.vec3(BOLT_SPEED, 0.0, 0.0),
            life=0.001,
            owner_id=expired_world.player.id,
        )
    )
    update_bolts(expired_world, 1.0)
    assert not expired_world.bolts, "expired bolt was not removed"
    assert expired_lamp.shatter_left == 0.0, "expired bolt hit past its lifetime"

    # bolt shatters a lamp (generous +0.15 hitbox), prints, removes bolt
    player9 = _make_player(0.0, 0.0, value=50.0)
    lamp9 = _make_lamp(10, 1.5, 0.0)
    world9 = _FakeWorld(player9, lamps=[lamp9])
    assert try_bolt(world9, (1.5, 0.0)) is not None
    dt = 1.0 / 60.0
    for _ in range(60):
        update_bolts(world9, dt)
        if lamp9.shatter_left > 0.0:
            break
    assert lamp9.shatter_left > 0.0, "lamp not shattered by bolt"
    assert len(world9.bolts) == 0, "shattered-lamp bolt not removed"

    # an armored lamp is immune: the bolt passes through and the lamp stays live
    player10 = _make_player(0.0, 0.0, value=50.0)
    lamp10 = _make_lamp(11, 1.5, 0.0)
    lamp10.shatterable = False
    world10 = _FakeWorld(player10, lamps=[lamp10])
    assert try_bolt(world10, (1.5, 0.0)) is not None
    for _ in range(60):
        update_bolts(world10, 1.0 / 60.0)
    assert lamp10.shatter_left == 0.0, "armored lamp was shattered"

    # expired bolts are removed
    world9.bolts.append(Bolt(id=world9.new_id(), pos=glm.vec3(0.0), radius=0.0,
                             vel=glm.vec3(0.0), life=0.001, owner_id=1))
    update_bolts(world9, 1.0)
    assert len(world9.bolts) == 0, "expired bolt not removed"
    bolt_ok = True

    # ---- 6. dash ------------------------------------------------------------
    player10 = _make_player(0.0, 0.0, value=50.0)
    world10 = _FakeWorld(player10, bounds=(-12.0, 12.0, -12.0, 12.0))
    # into a LIT landing: fizzle, exposure unchanged
    world10._lit = True
    exp_before = player10.meter.value
    assert try_dash(world10, glm.vec3(1.0, 0.0, 0.0)) is False, "dash into lit landing"
    assert player10.meter.value == exp_before, "dash spent exposure on lit fizzle"
    assert player10.dash_left == 0.0, "dash_left set on lit fizzle"
    # into a DARK landing: success, costs 18, sets dash_left
    world10._lit = False
    exp_before = player10.meter.value
    assert try_dash(world10, glm.vec3(1.0, 0.0, 0.0)) is True, "dark-landing dash failed"
    assert abs(player10.meter.value - (exp_before - DASH_COST)) < 1e-9, "dash did not cost 18"
    assert player10.dash_left == DASH_TIME, f"dash_left {player10.dash_left}"
    assert player10.dash_cooldown == DASH_COOLDOWN
    assert abs(player10.dash_dir.x - 1.0) < 1e-9
    # immediate reuse is blocked without a second exposure charge
    exp_after_dash = player10.meter.value
    assert try_dash(world10, glm.vec3(1.0, 0.0, 0.0)) is False, "dash cooldown ignored"
    assert player10.meter.value == exp_after_dash, "cooldown fizzle spent exposure"
    assert player10.dash_cooldown == DASH_COOLDOWN

    # then step_player over DASH_TIME moves 4.5 +- 0.15
    start = glm.vec3(player10.pos)
    n_steps = 12
    sub_dt = DASH_TIME / n_steps
    for _ in range(n_steps):
        step_player(world10, sub_dt, glm.vec3(0.0, 0.0, 0.0))
    dash_dist = math.hypot(player10.pos.x - start.x, player10.pos.z - start.z)
    assert abs(dash_dist - DASH_DISTANCE) <= 0.15, f"dash distance {dash_dist}"
    assert player10.dash_left == 0.0
    dash_ok = dash_dist

    # dash fizzles outside bounds and inside a box (no spend)
    player11 = _make_player(0.0, 0.0, value=50.0)
    world11 = _FakeWorld(player11, walls=[Box(center=(4.5, 0.0), half=(0.5, 0.5))],
                         bounds=(-12.0, 12.0, -12.0, 12.0))
    e = player11.meter.value
    assert try_dash(world11, glm.vec3(1.0, 0.0, 0.0)) is False, "dash into box"
    assert player11.meter.value == e
    player12 = _make_player(10.0, 0.0, value=50.0)
    world12 = _FakeWorld(player12, bounds=(-12.0, 12.0, -12.0, 12.0))
    e = player12.meter.value
    assert try_dash(world12, glm.vec3(1.0, 0.0, 0.0)) is False, "dash outside bounds"
    assert player12.meter.value == e

    # ---- 7. slide -----------------------------------------------------------
    player13 = _make_player(0.0, 0.0, value=50.0)
    slide_wall = Box(center=(2.5, 0.0), half=(0.5, 10.0))
    world13 = _FakeWorld(player13, walls=[slide_wall])
    direction = glm.normalize(glm.vec3(1.0, 0.0, 1.0))
    dt = 1.0 / 60.0
    for _ in range(60):  # 1 second
        step_player(world13, dt, direction)
    boxes = world13.collision_boxes()
    assert not overlaps_any((player13.pos.x, player13.pos.z), PLAYER_RADIUS, boxes), \
        f"player inside wall after slide: {player13.pos}"
    assert player13.pos.x < slide_wall.center[0] - slide_wall.half[0] - PLAYER_RADIUS + 1e-6, \
        f"player passed through wall: {player13.pos}"
    # moving tangentially: progress along the wall
    assert player13.pos.z > 1.0, f"no tangential slide: {player13.pos}"
    assert math.hypot(player13.velocity.x, player13.velocity.z) > 1e-3, "player not moving tangentially"

    # walking acceleration / deceleration basic sanity
    player14 = _make_player(0.0, 0.0, value=50.0)
    world14 = _FakeWorld(player14)
    step_player(world14, 0.1, glm.vec3(1.0, 0.0, 0.0))
    assert 0.0 < player14.velocity.x < MOVE_SPEED, f"accel vx {player14.velocity.x}"
    assert abs(player14.facing - math.atan2(1.0, 0.0)) < 1e-9, "facing not set"
    for _ in range(200):
        step_player(world14, 0.1, glm.vec3(0.0, 0.0, 0.0))
    assert math.hypot(player14.velocity.x, player14.velocity.z) < 1e-3, "not stopping"

    return dash_ok


def _selftest() -> None:
    """Run the no-GL self-test; print exactly one result line."""
    import contextlib
    import io

    try:
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            dash_ok = _run_checks()
        print("VERBS_TEST_OK aim=ok grab=ok rotate=24 bolt=ok dash={:.2f}".format(dash_ok))
    except Exception as error:  # noqa: BLE001 - uniform failure reporting
        print(f"VERBS_TEST_FAIL: {error}")
        sys.exit(1)


if __name__ == "__main__":
    _selftest()
