"""Headless D4 room geometry and gameplay-evidence checks."""
from __future__ import annotations

import argparse
import contextlib
import heapq
import io
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lightbender import config  # noqa: E402
from lightbender.game.collision import (  # noqa: E402
    Box,
    box_from_block,
    move_and_slide,
    overlaps_any,
)
from lightbender.game.level import load_room  # noqa: E402
from lightbender.game.verbs import (  # noqa: E402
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
from lightbender.game.world import World  # noqa: E402

STEP = 0.5
PLAYER_RADIUS = config.PLAYER_RADIUS
FRAME = 1.0 / 60.0
# Prefer walking routes. A dash edge is useful only when it actually shortens
# the path; without this cost the search happily chains 13 "free" dashes along
# a wall and reports a route the real exposure meter cannot survive.
DASH_ROUTE_PENALTY = 40.0


def _grid(room) -> list[tuple[float, float]]:
    xmin, xmax, zmin, zmax = room.bounds
    return [
        (ix * STEP, iz * STEP)
        for ix in range(math.ceil(xmin / STEP), math.floor(xmax / STEP) + 1)
        for iz in range(math.ceil(zmin / STEP), math.floor(zmax / STEP) + 1)
    ]


def _clear(world: World, point: tuple[float, float]) -> bool:
    return not overlaps_any(point, PLAYER_RADIUS, world.collision_boxes())


def _edge_clear(
    world: World, start: tuple[float, float], end: tuple[float, float]
) -> bool:
    dx, dz = end[0] - start[0], end[1] - start[1]
    distance = math.hypot(dx, dz)
    count = max(1, math.ceil(distance / 0.2))
    for index in range(1, count + 1):
        scale = index / count
        point = (start[0] + dx * scale, start[1] + dz * scale)
        moved = move_and_slide(start, (dx * scale, dz * scale), PLAYER_RADIUS,
                               world.collision_boxes())
        if math.hypot(moved[0] - point[0], moved[1] - point[1]) > 0.04:
            return False
    return True


def _route(world: World, start, goal, *, dash: bool = False):
    """Find a collision-aware dark route; optional dash edges use live verb checks.

    Dijkstra rather than BFS: a dash edge carries ``DASH_ROUTE_PENALTY`` so the
    search first tries walking routes, then the fewest useful dashes. The old
    BFS treated every 4.5u hop as free and returned long dash chains that the
    exposure meter rejected on replay.
    """
    nodes = set(_grid(world.room))
    start = tuple(round(v / STEP) * STEP for v in start)
    goal = tuple(round(v / STEP) * STEP for v in goal)
    if start not in nodes or goal not in nodes:
        return None
    points = {p for p in nodes if _clear(world, p) and not world.is_lit_at(*p)}
    if start not in points or goal not in points:
        return None

    steps = [(STEP, 0), (-STEP, 0), (0, STEP), (0, -STEP),
             (STEP, STEP), (STEP, -STEP), (-STEP, STEP), (-STEP, -STEP)]
    dash_steps = ((4.5, 0), (-4.5, 0), (0, 4.5), (0, -4.5))
    best = {start: 0.0}
    previous = {start: None}
    queue = [(0.0, start)]
    while queue:
        cost, here = heapq.heappop(queue)
        if cost > best.get(here, math.inf) + 1e-12:
            continue
        if here == goal:
            break
        candidates = [((here[0] + dx, here[1] + dz), dx, dz, False)
                      for dx, dz in steps]
        if dash:
            candidates += [((here[0] + dx, here[1] + dz), dx, dz, True)
                           for dx, dz in dash_steps]
        for nxt, dx, dz, is_dash in candidates:
            if nxt not in points:
                continue
            length = math.hypot(dx, dz)
            if not _edge_clear(world, here, nxt):
                continue
            if is_dash:
                player = world.player
                player.pos.x, player.pos.z = here
                player.dash_left = 0.0
                player.dash_cooldown = 0.0
                player.meter.value = config.EXPOSURE_MAX
                if not try_dash(world, (dx, dz)):
                    continue
                player.dash_left = 0.0
                player.dash_cooldown = 0.0
            edge_cost = length + (DASH_ROUTE_PENALTY if is_dash else 0.0)
            new_cost = cost + edge_cost
            if new_cost + 1e-12 < best.get(nxt, math.inf):
                best[nxt] = new_cost
                previous[nxt] = here
                heapq.heappush(queue, (new_cost, nxt))
    if goal not in previous:
        return None
    path = []
    current = goal
    while current is not None:
        path.append(current)
        current = previous[current]
    path.reverse()
    distance = sum(math.dist(a, b) for a, b in zip(path, path[1:]))
    return path, distance


def _boundary_coverage(room, walls: list[Box]) -> bool:
    """Sample the inside face of each bound to detect missing perimeter walls."""
    xmin, xmax, zmin, zmax = room.bounds
    for low, high, point in (
        (xmin, xmax, lambda t: (t, zmin + 0.25)),
        (xmin, xmax, lambda t: (t, zmax - 0.25)),
        (zmin, zmax, lambda t: (xmin + 0.25, t)),
        (zmin, zmax, lambda t: (xmax - 0.25, t)),
    ):
        count = math.ceil((high - low) / 0.25)
        if any(
            not any(
                abs(point(low + (high - low) * i / count)[0] - wall.center[0])
                <= wall.half[0]
                and abs(point(low + (high - low) * i / count)[1] - wall.center[1])
                <= wall.half[1]
                for wall in walls
            )
            for i in range(count + 1)
        ):
            return False
    return True


def _geometry(world: World) -> list[str]:
    room = world.room
    errors = []
    spawn = room.spawn
    if not _clear(world, spawn):
        errors.append("spawn collision")
    if not _boundary_coverage(room, world.walls):
        errors.append("perimeter not closed")
    boxes = list(world.walls)
    for index, block in enumerate(world.blocks):
        block_box = box_from_block(block)
        if any(
            max(abs(block_box.center[0] - box.center[0]),
                abs(block_box.center[1] - box.center[1])) < 1e-9
            for box in boxes
        ):
            errors.append(f"block[{index}] overlaps wall/block")
        # Exact rectangle collision, not just centre distance.
        from lightbender.game.verbs import _boxes_overlap
        if any(_boxes_overlap(block_box, box) for box in boxes):
            errors.append(f"block[{index}] overlaps wall/block")
        if overlaps_any(spawn, PLAYER_RADIUS, [block_box]):
            errors.append(f"spawn overlaps block[{index}]")
        boxes.append(block_box)
    return errors


def _find_stand(
    world: World,
    spawn: tuple[float, float],
    block,
    target: tuple[float, float],
) -> tuple[float, float] | None:
    """Nearest dark, clear, reachable cell that can grab ``block`` and seat it.

    The block start is where the room authors it; the player must be able to
    stand in the dark, within grab range of the block, and close enough to the
    target cell for ``update_grab`` to accept the placement.
    """
    bx = float(block.pos.x)
    bz = float(block.pos.z)
    reach = config.GRAB_RANGE + 0.5
    best: tuple[float, tuple[float, float]] | None = None
    xmin, xmax, zmin, zmax = world.room.bounds
    ix = math.ceil((bx - config.GRAB_RANGE) / STEP) * STEP
    while ix <= bx + config.GRAB_RANGE:
        iz = math.ceil((bz - config.GRAB_RANGE) / STEP) * STEP
        while iz <= bz + config.GRAB_RANGE:
            node = (ix, iz)
            if (
                math.hypot(ix - bx, iz - bz) <= config.GRAB_RANGE + 1e-9
                and math.hypot(ix - target[0], iz - target[1]) <= reach + 1e-9
                and xmin <= ix <= xmax
                and zmin <= iz <= zmax
                and not world.is_lit_at(ix, iz)
                and _clear(world, node)
                and _route(world, spawn, node) is not None
            ):
                score = math.hypot(ix - target[0], iz - target[1])
                if best is None or score < best[0]:
                    best = (score, node)
            iz += STEP
        ix += STEP
    return None if best is None else best[1]


def _fire_at_lamp(world: World, lamp_index: int = 0) -> bool:
    lamp = world.lamps[lamp_index]
    p = world.player.pos
    aim = (float(lamp.pos.x), float(lamp.pos.z))
    bolt = try_bolt(world, aim)
    if bolt is None:
        return False
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(60):
            update_bolts(world, FRAME)
            if lamp.shatter_left > 0.0:
                return True
    return False


def _tick(world: World) -> None:
    world.update_signals_and_gates(FRAME)
    for lamp in world.lamps:
        lamp.update(FRAME, world)


def _compress_path(path):
    """Keep corners and dash landings while dropping redundant grid samples."""
    if len(path) < 3:
        return path
    result = [path[0]]
    previous_direction = None
    for index in range(1, len(path)):
        a, b = path[index - 1], path[index]
        dx, dz = b[0] - a[0], b[1] - a[1]
        distance = math.hypot(dx, dz)
        direction = (round(dx / distance, 6), round(dz / distance, 6))
        if previous_direction is not None and direction != previous_direction:
            result.append(a)
        if math.isclose(distance, config.DASH_DISTANCE, abs_tol=0.01):
            if result[-1] != a:
                result.append(a)
            result.append(b)
            previous_direction = None
        else:
            previous_direction = direction
    if result[-1] != path[-1]:
        result.append(path[-1])
    return result


def _replay_path(world: World, path, exposure: float = config.EXPOSURE_MAX):
    """Replay a candidate with movement, dash, lamp timers, and exposure APIs."""
    player = world.player
    player.pos.x, player.pos.z = path[0]
    player.velocity.x = player.velocity.z = 0.0
    player.dash_left = 0.0
    player.dash_cooldown = 0.0
    player.meter.reset(exposure)
    elapsed = 0.0
    dashes = 0

    def frame(direction) -> bool:
        nonlocal elapsed
        step_player(world, FRAME, direction)
        _tick(world)
        elapsed += FRAME
        return player.meter.update(FRAME, world.is_lit_at(player.pos.x, player.pos.z))

    path = _compress_path(path)
    for start, target in zip(path, path[1:]):
        distance = math.dist(start, target)
        dx, dz = target[0] - start[0], target[1] - start[1]
        if math.isclose(distance, config.DASH_DISTANCE, abs_tol=0.01):
            if math.dist((player.pos.x, player.pos.z), start) > 0.6:
                return False, elapsed, player.meter.value, dashes
            launched = try_dash(world, (dx, dz))
            for _ in range(round(config.DASH_COOLDOWN / FRAME)):
                if launched:
                    break
                if player.dash_cooldown <= 0.0:
                    return False, elapsed, player.meter.value, dashes
                if frame((0.0, 0.0)):
                    return False, elapsed, player.meter.value, dashes
                launched = try_dash(world, (dx, dz))
            if not launched:
                return False, elapsed, player.meter.value, dashes
            dashes += 1
            for _ in range(math.ceil(config.DASH_TIME / FRAME) + 1):
                if frame((0.0, 0.0)):
                    return False, elapsed, player.meter.value, dashes
                if player.dash_left <= 0.0:
                    break
            if math.dist((player.pos.x, player.pos.z), target) > 0.6:
                return False, elapsed, player.meter.value, dashes
            continue

        for _ in range(360):
            remaining_x = target[0] - player.pos.x
            remaining_z = target[1] - player.pos.z
            remaining = math.hypot(remaining_x, remaining_z)
            if remaining <= 0.3:
                break
            if frame((remaining_x / remaining, remaining_z / remaining)):
                return False, elapsed, player.meter.value, dashes
        else:
            return False, elapsed, player.meter.value, dashes
    return True, elapsed, player.meter.value, dashes


def _advance_lamps(world: World, seconds: float) -> None:
    for _ in range(round(seconds / FRAME)):
        _tick(world)


def _walk_to(world: World, target, timeout: float = 4.0) -> bool:
    player = world.player
    player.meter.reset()
    for _ in range(round(timeout / FRAME)):
        dx = target[0] - player.pos.x
        dz = target[1] - player.pos.z
        distance = math.hypot(dx, dz)
        if distance <= 0.12:
            return _clear(world, (player.pos.x, player.pos.z))
        step_player(world, FRAME, (dx / distance, dz / distance))
        _tick(world)
        if player.meter.update(FRAME, world.is_lit_at(player.pos.x, player.pos.z)):
            return False
    return False


def validate_room_file(path: Path) -> tuple[list[str], list[str]]:
    room = load_room(path)
    world = World(room)
    errors = _geometry(world)
    evidence = [
        f"{room.name}: bounds={room.bounds} walls={len(room.walls)} "
        f"blocks={len(room.blocks)} lamps={len(room.lamps)}"
    ]
    if errors:
        return errors, evidence

    start = room.spawn
    goal = (room.exit.x, room.exit.z)
    direct = _route(world, start, goal)
    dash_route = _route(world, start, goal, dash=True)
    world.player.pos.x, world.player.pos.z = start
    world.player.velocity.x = world.player.velocity.z = 0.0
    world.player.dash_left = 0.0
    world.player.dash_cooldown = 0.0
    evidence.append(
        f"base dark route={direct is not None}; dash-enabled={dash_route is not None}"
    )
    if direct is not None:
        evidence.append(f"base route length={direct[1]:.1f}u time={direct[1] / config.MOVE_SPEED:.1f}s")

    if path.name == "room02.json":
        # Beat check for "The Seam": the doorway is lit until a block is seated
        # in the beam. The player must reach a dark stand cell, grab the block
        # from there, and slide it into the beam in one placement.
        if direct is not None or dash_route is not None:
            errors.append("Room 2 has a no-block walking/dash bypass")
        if _fire_at_lamp(World(room)):
            errors.append("Room 2 lamp can be bolt-shattered as a block bypass")
            evidence.append("spawn bolt hit lamp (bypass)")
        else:
            evidence.append("lamp cannot be extinguished; no bolt bypass")
        block = world.blocks[0] if world.blocks else None
        if block is None:
            errors.append("Room 2 has no block")
            return errors, evidence
        target = (-2.0, -2.0)  # the beam cell that shadows the doorway's west half
        stand = _find_stand(world, room.spawn, block, target)
        if stand is None:
            errors.append("Room 2 has no dark stand cell that can seat the block")
        else:
            trial = World(room)
            trial.player.pos.x, trial.player.pos.z = stand
            seat = trial.blocks[0]
            if try_grab(trial, (float(seat.pos.x), float(seat.pos.z))) is None:
                errors.append("Room 2 block is not grabbable from the dark stand")
            else:
                update_grab(trial, target, FRAME)
                placed = (
                    round(float(seat.pos.x)),
                    round(float(seat.pos.z)),
                ) == (round(target[0]), round(target[1]))
                solved = _route(trial, start, goal)
                evidence.append(
                    f"stand=({stand[0]:.1f},{stand[1]:.1f}) target={target} "
                    f"placed={placed} dark route={solved is not None}"
                )
                if not placed or solved is None:
                    errors.append("Room 2 block-shadow seam does not solve")
                else:
                    duration = solved[1] / config.MOVE_SPEED
                    evidence.append(
                        f"seam route={solved[1]:.1f}u {duration:.2f}s"
                    )
                    if duration <= 5.0:
                        errors.append("Room 2 route is not longer than five seconds")
                    for value in (100.0, config.EXPOSURE_RESPAWN):
                        replay = World(room)
                        replay.blocks[0].pos.x = target[0]
                        replay.blocks[0].pos.z = target[1]
                        replay.blocks[0].cell = (int(target[0]), int(target[1]))
                        route = _route(replay, start, goal)
                        result = (
                            _replay_path(replay, route[0], value)
                            if route
                            else (False, 0, 0, 0)
                        )
                        evidence.append(
                            f"seam route exposure={value:.0f} replay={result[0]} "
                            f"time={result[1]:.2f}s remaining={result[2]:.1f}"
                        )
                        if not result[0]:
                            errors.append(f"Room 2 route fails at exposure {value:.0f}")

    if path.name == "room03.json":
        if len(world.blocks) != 1:
            errors.append("Room 3 must have exactly one prism")
        if not world.blocks:
            return errors, evidence
        initial = World(room)
        bypass_shot = _fire_at_lamp(initial)
        evidence.append(f"bolt-before-rotation shatters lamp={bypass_shot}")
        if bypass_shot:
            errors.append("Room 3 lamp can be bypass-shattered before prism rotation")
        rotated = try_rotate(world, 5)
        moved = rotated and _walk_to(world, (-11.0, -8.5))
        shot = moved and _fire_at_lamp(world)
        evidence.append(
            f"prism +75deg={rotated}; walk-to-shot={moved}; rotated shot hit={shot}"
        )
        if not rotated:
            errors.append("Room 3 prescribed prism rotation is illegal")
        if not moved:
            errors.append("Room 3 firing position is not movement-reachable")
        if not shot:
            errors.append("Room 3 reproducible bolt did not shatter its lamp")
        else:
            usable = max(0.0, world.lamps[0].shatter_left - config.LAMP_FLICKER_TIME)
            solved = _route(
                world, (world.player.pos.x, world.player.pos.z), goal
            )
            crossing = solved[1] / config.MOVE_SPEED if solved else math.inf
            evidence.append(
                f"full-dark window={usable:.2f}s; collision route="
                f"{crossing:.2f}s"
            )
            if usable < 3.0:
                errors.append("Room 3 has less than 3s usable dark window")
            for value in (100.0, config.EXPOSURE_RESPAWN):
                replay = World(room)
                replay.blocks[0].angle = world.blocks[0].angle
                replay.player.pos.x, replay.player.pos.z = (
                    world.player.pos.x, world.player.pos.z
                )
                replay.lamps[0].shatter_left = config.LAMP_SHATTER_TIME + config.LAMP_FLICKER_TIME
                route = _route(
                    replay, (replay.player.pos.x, replay.player.pos.z), goal
                )
                result = _replay_path(replay, route[0], value) if route else (False, 0, 0, 0)
                evidence.append(
                    f"crossing exposure={value:.0f} success={result[0]} "
                    f"time={result[1]:.2f}s remaining={result[2]:.1f}"
                )
                if not result[0]:
                    errors.append(f"Room 3 crossing fails at exposure {value:.0f}")

    if path.name == "room04.json":
        islands = sum(
            1 for wall in room.walls
            if abs(wall.x) < max(abs(room.bounds[0]), abs(room.bounds[1])) - 1.0
            and abs(wall.z) < max(abs(room.bounds[2]), abs(room.bounds[3])) - 1.0
        )
        if islands != 3:
            errors.append(f"Room 4 needs three shadow islands (found {islands})")
        for seconds in (0.0, 3.0):
            trial = World(room)
            _advance_lamps(trial, seconds)
            route = _route(trial, start, goal, dash=True)
            if route is None:
                evidence.append(f"sweep t={seconds:.1f}s: no dash route")
                errors.append(f"Room 4 no live-sweep route at {seconds:.1f}s")
                continue
            result = _replay_path(trial, route[0], config.EXPOSURE_RESPAWN)
            evidence.append(
                f"sweep t={seconds:.1f}s: route={route[1]:.1f}u "
                f"replay={result[0]} dashes={result[3]} "
                f"time={result[1]:.2f}s exposure={result[2]:.1f}"
            )
            if not result[0] or result[3] == 0:
                errors.append(f"Room 4 sweep route fails replay at {seconds:.1f}s")

    if path.name == "room05.json":
        if len(world.blocks) < 2 or len(world.lamps) < 2:
            errors.append("Room 5 requires two prisms and two live lamps")
        else:
            for lamp in world.lamps:
                lamp.shatter_left = (
                    config.LAMP_SHATTER_TIME + config.LAMP_FLICKER_TIME
                )
            both_shattered = _route(world, start, goal)
            duration = (
                both_shattered[1] / config.MOVE_SPEED
                if both_shattered else math.inf
            )
            evidence.append(
                f"both lamps disabled: route={duration:.2f}s "
                f"usable window={config.LAMP_SHATTER_TIME:.2f}s"
            )
            errors.append(
                "Room 5 has no reproducible combined prism/bolt/dash doorway route"
            )

    if path.name == "lockworks.json":
        if direct is not None or dash_route is not None:
            errors.append("Lockworks has a no-action walking/dash bypass")
        # Zone 0: switch s0 opens G0
        trial = World(room)
        g0, g1, g2, g3, g4 = trial.gates
        sig_states = lambda w: {s.spec_id: s._state for s in w.signals}
        if g0.is_open(sig_states(trial)):
            errors.append("Lockworks G0 must start closed")
        if not g1.is_open(sig_states(trial)):
            errors.append("Lockworks G1 must start open")
        if g2.is_open(sig_states(trial)) or g3.is_open(sig_states(trial)) or g4.is_open(sig_states(trial)):
            errors.append("Lockworks G2/G3/G4 must start closed")
        trial.player.pos.x, trial.player.pos.z = (-15.0, -10.0)
        if try_toggle_switch(trial) is None:
            errors.append("Lockworks switch s0 could not be toggled")
        trial.update_signals_and_gates(FRAME)
        if not g0.is_open(sig_states(trial)):
            errors.append("Lockworks G0 did not open after s0 toggle")
        # Zone A: B0 rotated to 0 deg at (-7, -7) creates dark path to G1
        trial.blocks[0].angle = 0.0
        trial.blocks[0].pos.x, trial.blocks[0].pos.z = (-7.0, -7.0)
        trial.blocks[0].cell = (-7, -7)
        trial.update_signals_and_gates(FRAME)
        if _route(trial, start, (-1.0, -5.0)) is None:
            errors.append("Lockworks Zone A solved plank does not reach G1 in shadow")
        # Zone B: B1 on p1 + shatter L3 opens G2 and clears corridor within timer
        trial.blocks[1].pos.x, trial.blocks[1].pos.z = (2.0, -11.0)
        trial.blocks[1].cell = (2, -11)
        trial.update_signals_and_gates(FRAME)
        if not g2.is_open(sig_states(trial)):
            errors.append("Lockworks G2 did not open when B1 weighted p1")
        trial.player.pos.x, trial.player.pos.z = (3.0, -12.5)
        if not _fire_at_lamp(trial, 2):
            errors.append("Lockworks L3 could not be shattered from dark alcove")
        zone_b_route = _route(trial, (3.0, -12.5), (9.0, 0.0))
        if zone_b_route is None or zone_b_route[1] / config.MOVE_SPEED > 4.0:
            errors.append("Lockworks Zone B timed run failed")
        # Zone C: L4 armored (bolt must fail), aiming L4 darkens r1 and opens G3
        trial.player.pos.x, trial.player.pos.z = (11.2, -10.0)
        if _fire_at_lamp(trial, 3):
            errors.append("Lockworks L4 was shattered (must be armored)")
        if try_grab_lamp(trial, (12.5, -10.0)) is None:
            errors.append("Lockworks L4 not grabbable from dark stand")
        else:
            try_aim_lamp(trial, -3)  # -45 deg away from r1 and G3
            release_lamp(trial)
        trial.update_signals_and_gates(FRAME)
        if not g3.is_open(sig_states(trial)):
            errors.append("Lockworks G3 did not open after aiming L4 away from r1")
        # Zone D: B2 shadows r2 + player on p2 opens G4; dash=False fails, dash=True passes
        trial.blocks[2].pos.x, trial.blocks[2].pos.z = (19.0, 0.0)
        trial.blocks[2].cell = (19, 0)
        trial.player.pos.x, trial.player.pos.z = (19.5, 11.0)
        trial.update_signals_and_gates(FRAME)
        if not g4.is_open(sig_states(trial)):
            errors.append("Lockworks G4 did not open with B2 on r2 and player on p2")
        if _route(trial, (19.5, 11.0), goal, dash=False) is not None:
            errors.append("Lockworks Zone D has a no-dash bypass across L5")
        zone_d_dash = _route(trial, (19.5, 11.0), goal, dash=True)
        if zone_d_dash is None:
            errors.append("Lockworks Zone D dash route to exit failed")
        else:
            evidence.append(
                f"lockworks zones 0-D solved; Zone D dash route={zone_d_dash[1]:.1f}u"
            )

    return errors, evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rooms", nargs="*", type=Path, help="room JSON files (default: room02–05)")
    args = parser.parse_args()
    paths = args.rooms or [ROOT / "levels" / f"room0{i}.json" for i in range(2, 6)]
    failed = False
    for path in paths:
        try:
            errors, evidence = validate_room_file(path.resolve())
        except Exception as error:  # report a failed evidence run, never accept silently
            errors, evidence = [f"validator error: {error}"], []
        for line in evidence:
            print(line)
        if errors:
            failed = True
            for error in errors:
                print(f"FAIL {path.name}: {error}")
        else:
            print(f"PASS {path.name}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
