"""Circle-vs-OBB collision on the XZ gameplay plane. Pure Python + math; no GL, no I/O."""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from lightbender.game.entities import Block

Vec2 = tuple[float, float]

# Outward nudge applied after push-out so a resolved circle sits strictly
# outside every box (never exactly on, never inside, despite float rounding).
PUSH_EPSILON = 1e-9
_EPS = 1e-9


@dataclass(frozen=True, slots=True)
class Box:
    """Oriented box on XZ: centre, half-extents, CCW angle in radians."""

    center: tuple[float, float]
    half: tuple[float, float]
    angle: float = 0.0


def segment_box_hit(
    a: tuple[float, float], b: tuple[float, float], box: Box
) -> float | None:
    """Return the first segment parameter where ``a``→``b`` hits ``box``.

    The segment and box use world XZ coordinates. The segment is transformed
    into box-local space using the same inverse rotation as the other box
    collision routines, then intersected with the local axis-aligned slabs.
    Returns ``0.0`` when the segment starts inside or on the box, otherwise
    the smallest hit ``t`` in ``[0, 1]``; returns None when there is no hit.
    """
    center_x = float(box.center[0])
    center_z = float(box.center[1])
    inverse_angle = -float(box.angle)
    ax, az = _rotate(float(a[0]) - center_x, float(a[1]) - center_z, inverse_angle)
    bx, bz = _rotate(float(b[0]) - center_x, float(b[1]) - center_z, inverse_angle)
    dx = bx - ax
    dz = bz - az
    hx = abs(float(box.half[0]))
    hz = abs(float(box.half[1]))

    t_enter = -math.inf
    t_exit = math.inf
    for origin, delta, half in ((ax, dx, hx), (az, dz, hz)):
        if delta == 0.0:
            if origin < -half or origin > half:
                return None
            continue
        near = (-half - origin) / delta
        far = (half - origin) / delta
        if near > far:
            near, far = far, near
        t_enter = max(t_enter, near)
        t_exit = min(t_exit, far)
        if t_enter > t_exit:
            return None

    if t_exit < 0.0 or t_enter > 1.0:
        return None
    return max(0.0, t_enter)


def _clamp(value: float, lo: float, hi: float) -> float:
    """Clamp ``value`` to [lo, hi]."""
    return lo if value < lo else hi if value > hi else value


def _rotate(x: float, z: float, angle: float) -> Vec2:
    """Rotate a 2D XZ vector by ``angle`` radians (CCW viewed from +Y)."""
    c = math.cos(angle)
    s = math.sin(angle)
    return (c * x + s * z, -s * x + c * z)


def box_from_block(block: Block) -> Box:
    """Project a :class:`Block` (feet at y=0) onto an oriented collision :class:`Box`."""
    width = float(block.size[0])
    depth = float(block.size[1])
    return Box(
        center=(float(block.pos.x), float(block.pos.z)),
        half=(width * 0.5, depth * 0.5),
        angle=float(block.angle),
    )


def circle_penetration(
    pos: tuple[float, float], radius: float, box: Box
) -> tuple[Vec2, float] | None:
    """Return ``(normal, depth)`` pushing the circle out of ``box``, or None.

    Work in the box's local space: rotate the circle centre by ``-angle``,
    clamp to the half-extents, and push along the local normal rotated back
    to world. ``normal`` is a unit XZ vector pointing out of the box;
    ``depth`` is how far to move along it to make the circle touch.
    A circle whose centre is inside the box is pushed along the shortest
    axis to the nearest face. Returns None when not overlapping.
    """
    radius = float(radius)
    px = float(pos[0])
    pz = float(pos[1])
    cx = float(box.center[0])
    cz = float(box.center[1])
    hx = abs(float(box.half[0]))
    hz = abs(float(box.half[1]))
    angle = float(box.angle)

    # Circle centre in box-local space (box at origin, axis-aligned).
    lx, lz = _rotate(px - cx, pz - cz, -angle)

    # Closest point on the box (local), then the centre-to-box offset.
    qx = _clamp(lx, -hx, hx)
    qz = _clamp(lz, -hz, hz)
    ex = lx - qx
    ez = lz - qz
    dist_sq = ex * ex + ez * ez

    if dist_sq >= radius * radius:
        return None  # touching or clear of the box

    if dist_sq > 0.0:
        # Circle centre outside; push out along the closest-point normal.
        dist = math.sqrt(dist_sq)
        n_local = (ex / dist, ez / dist)
        depth = radius - dist
    else:
        # Circle centre inside (or exactly on the boundary); push along the
        # shortest axis to the nearest face. Deterministic face order.
        d_pos_x = hx - lx      # distance to the +x face
        d_neg_x = hx + lx      # distance to the -x face
        d_pos_z = hz - lz      # distance to the +z face
        d_neg_z = hz + lz      # distance to the -z face
        face = min(
            (d_pos_x, (1.0, 0.0)),
            (d_neg_x, (-1.0, 0.0)),
            (d_pos_z, (0.0, 1.0)),
            (d_neg_z, (0.0, -1.0)),
            key=lambda item: item[0],
        )
        n_local = face[1]
        depth = face[0] + radius

    nx, nz = _rotate(n_local[0], n_local[1], angle)
    return ((nx, nz), depth)


def overlaps_any(
    pos: tuple[float, float], radius: float, boxes: Sequence[Box]
) -> bool:
    """Return True when the circle at ``pos`` penetrates any box."""
    return any(circle_penetration(pos, radius, box) is not None for box in boxes)


def _push_out_all(
    px: float, pz: float, radius: float, boxes: Sequence[Box], max_iter: int
) -> Vec2:
    """Resolve every penetrating box, iterating until clear or ``max_iter``."""
    for _ in range(max_iter):
        moved = False
        for box in boxes:
            pen = circle_penetration((px, pz), radius, box)
            if pen is None:
                continue
            n, depth = pen
            push = depth + PUSH_EPSILON
            px += n[0] * push
            pz += n[1] * push
            moved = True
        if not moved:
            break
    return (px, pz)


def move_and_slide(
    pos: tuple[float, float],
    delta: tuple[float, float],
    radius: float,
    boxes: Sequence[Box],
    iterations: int = 4,
) -> tuple[float, float]:
    """Move a circle by ``delta`` against OBBs, sliding along walls; never inside.

    Per iteration (up to ``iterations``): move by the remaining delta, push
    out of every overlapping box along its penetration normal, subtract the
    normal component from the remaining delta (tangential motion is kept,
    no snagging), repeat. A start position already inside a box is pushed
    out first. Result is guaranteed not inside any box.
    """
    boxes = list(boxes)
    radius = float(radius)
    iters = max(1, int(iterations))
    px = float(pos[0])
    pz = float(pos[1])
    dx = float(delta[0])
    dz = float(delta[1])

    # Start-inside recovery: push out before moving, not an early return.
    px, pz = _push_out_all(px, pz, radius, boxes, iters)

    if dx == 0.0 and dz == 0.0:
        return _push_out_all(px, pz, radius, boxes, iters * 2 + 1)

    remaining = (dx, dz)
    for _ in range(iters):
        if math.hypot(remaining[0], remaining[1]) <= _EPS:
            break

        # Move by the remaining delta.
        px += remaining[0]
        pz += remaining[1]

        # Resolve every penetrating box along its push-out normal. Pushing
        # out along the normal removes exactly the normal component; the
        # tangential component is left untouched (sliding, no snag). Repeat
        # in case one push-out creates another overlap.
        for _ in range(iters):
            hit_any = False
            for box in boxes:
                pen = circle_penetration((px, pz), radius, box)
                if pen is None:
                    continue
                n, depth = pen
                push = depth + PUSH_EPSILON
                px += n[0] * push
                pz += n[1] * push
                hit_any = True
            if not hit_any:
                break

        # Normal component removed; nothing remains to repeat.
        remaining = (0.0, 0.0)

    # Final hard guarantee: never return a position inside a box.
    px, pz = _push_out_all(px, pz, radius, boxes, iters * 2 + 1)
    return (px, pz)


def snap_to_cell(pos: tuple[float, float]) -> tuple[int, int]:
    """Snap an XZ position to the nearest 1u cell (round half up)."""
    return (math.floor(float(pos[0]) + 0.5), math.floor(float(pos[1]) + 0.5))


# --- Self-test ---------------------------------------------------------------

def _selftest() -> None:
    """Deterministic collision checks; print exactly one result line."""
    try:
        _run_checks()
    except Exception as error:  # noqa: BLE001 - report any failure uniformly
        print(f"COLLISION_TEST_FAIL: {error}")
        sys.exit(1)


def _run_checks() -> None:
    import random

    radius = 0.35

    # 1. Axis-aligned box; repeated +x steps stop at the face.
    box = Box(center=(2.0, 0.0), half=(0.5, 0.5))
    pos = (0.0, 0.0)
    for _ in range(40):
        pos = move_and_slide(pos, (0.25, 0.0), radius, [box])
    target_x = 1.5 - 0.35
    assert abs(pos[0] - target_x) <= 1e-6, f"axis stop x={pos[0]} expected {target_x}"
    assert not overlaps_any(pos, radius, [box]), "overlaps after axis slide"

    # 2. Diagonal slide: no penetration ever; tangential motion preserved.
    pos = (0.0, 0.0)
    start_z = pos[1]
    for _ in range(30):
        pos = move_and_slide(pos, (0.30, 0.18), radius, [box])
        assert not overlaps_any(pos, radius, [box]), f"penetration at {pos}"
    z_advanced = pos[1] - start_z
    assert z_advanced >= 2.0, f"tangential slide lost: z advanced {z_advanced}"
    # final x is still blocked at the wall (cannot have passed through):
    # never inside the box; once z clears the corner x is free again.
    assert not overlaps_any(pos, radius, [box]), f"passed through wall: {pos[0]}"
    slide = z_advanced

    # 3. Rotated box; sweep a circle from (0,0) to (3,0); never penetrate,
    #    never pass through the box centre.
    rot = Box(center=(2.0, 0.0), half=(0.5, 0.5), angle=math.radians(45.0))
    pos = (0.0, 0.0)
    centre = rot.center
    step = ((3.0 - 0.0) / 60.0, 0.0)
    for _ in range(60):
        pos = move_and_slide(pos, step, radius, [rot])
        assert not overlaps_any(pos, radius, [rot]), f"rotated penetration at {pos}"
        assert math.hypot(pos[0] - centre[0], pos[1] - centre[1]) > 0.0, "passed through centre"

    # 4. Start-inside recovery with zero delta.
    inside_box = Box(center=(0.0, 0.0), half=(0.5, 0.5))
    out = move_and_slide((0.0, 0.0), (0.0, 0.0), radius, [inside_box])
    assert math.isfinite(out[0]) and math.isfinite(out[1]), f"non-finite {out}"
    assert not overlaps_any(out, radius, [inside_box]), f"start-inside not recovered: {out}"

    # 5. 200 deterministic random cases: never inside, always finite.
    rng = random.Random(1234)
    for _ in range(200):
        pos = (rng.uniform(-5.0, 5.0), rng.uniform(-5.0, 5.0))
        delta = (rng.uniform(-2.0, 2.0), rng.uniform(-2.0, 2.0))
        rand_box = Box(
            center=(rng.uniform(-5.0, 5.0), rng.uniform(-5.0, 5.0)),
            half=(rng.uniform(0.2, 1.5), rng.uniform(0.2, 1.5)),
            angle=rng.uniform(0.0, math.tau),
        )
        result = move_and_slide(pos, delta, radius, [rand_box])
        assert math.isfinite(result[0]) and math.isfinite(result[1]), f"non-finite {result}"
        assert not overlaps_any(result, radius, [rand_box]), f"penetration after random case {result} {rand_box}"

    # Segment-vs-OBB: entry, endpoint, reverse, start-inside, zero-length,
    # miss, and a rotated box (entry at the 45-degree corner).
    assert segment_box_hit((0.0, 0.0), (4.0, 0.0), box) == 0.375
    assert segment_box_hit((4.0, 0.0), (0.0, 0.0), box) == 0.375
    assert segment_box_hit((0.0, 0.0), (1.5, 0.0), box) == 1.0
    assert segment_box_hit((2.0, 0.0), (4.0, 0.0), box) == 0.0
    assert segment_box_hit((2.0, 0.0), (2.0, 0.0), box) == 0.0
    assert segment_box_hit((2.0, 1.0), (2.0, 1.0), box) is None
    assert segment_box_hit((0.0, 0.0), (0.0, 0.0), box) is None
    assert segment_box_hit((0.0, 1.0), (4.0, 1.0), box) is None
    rot_hit = segment_box_hit((0.0, 0.0), (3.0, 0.0), rot)
    assert rot_hit is not None and abs(rot_hit - (2.0 - math.sqrt(0.5)) / 3.0) < 1e-9, (
        f"rotated entry t={rot_hit}"
    )

    # snap_to_cell sanity (round half up to nearest cell).
    assert snap_to_cell((0.49, 0.51)) == (0, 1)
    assert snap_to_cell((-0.5, -1.5)) == (0, -1)

    print(f"COLLISION_TEST_OK slide={slide:.2f} penetrations=0")


if __name__ == "__main__":
    _selftest()
