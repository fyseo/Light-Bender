"""Pure-Python 2D cone lighting and shadow-volume math for the XZ gameplay plane."""
from __future__ import annotations

from dataclasses import dataclass
from math import atan2, hypot, radians
from typing import Sequence

Vec2 = tuple[float, float]
Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class Cone:
    """A floor-plane light cone."""

    pos: Vec2
    facing: Vec2
    cone_deg: float
    range: float


def _sub(a: Vec2, b: Vec2) -> Vec2:
    return a[0] - b[0], a[1] - b[1]


def _cross(a: Vec2, b: Vec2) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _dot(a: Vec2, b: Vec2) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _area2(poly: Sequence[Vec2]) -> float:
    return sum(_cross(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def _on_segment(p: Vec2, a: Vec2, b: Vec2) -> bool:
    ab = _sub(b, a)
    ap = _sub(p, a)
    scale = max(1.0, hypot(*ab), hypot(*ap))
    if abs(_cross(ab, ap)) > 1e-10 * scale * scale:
        return False
    return (
        min(a[0], b[0]) - 1e-10 * scale <= p[0] <= max(a[0], b[0]) + 1e-10 * scale
        and min(a[1], b[1]) - 1e-10 * scale <= p[1] <= max(a[1], b[1]) + 1e-10 * scale
    )


def silhouette_edges(poly: Sequence[Vec2], lamp: Vec2) -> list[tuple[Vec2, Vec2]]:
    """Return polygon edges whose outward side faces the lamp, preserving input order.

    The polygon may be clockwise or counter-clockwise. Its winding determines
    the outward normal, and only edges with a strictly positive lamp-facing dot
    product are included.
    """
    if len(poly) < 3:
        return []
    winding = 1.0 if _area2(poly) >= 0.0 else -1.0
    result: list[tuple[Vec2, Vec2]] = []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        dx, dz = b[0] - a[0], b[1] - a[1]
        # For CCW vertices in XZ, (dz, -dx) points outward.
        outward = (winding * dz, winding * -dx)
        midpoint = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
        if _dot(outward, _sub(lamp, midpoint)) > 0.0:
            result.append((a, b))
    return result


def shadow_quad(edge: tuple[Vec2, Vec2], lamp: Vec2, extension: float) -> tuple[Vec2, Vec2, Vec2, Vec2]:
    """Extrude an edge away from the lamp by ``extension`` world units."""
    a, b = edge

    def extruded(point: Vec2) -> Vec2:
        direction = _sub(point, lamp)
        length = hypot(*direction)
        if length == 0.0:
            return point
        amount = max(0.0, extension) / length
        return point[0] + direction[0] * amount, point[1] + direction[1] * amount

    return a, b, extruded(b), extruded(a)


def shadow_quads(
    poly: Sequence[Vec2], lamp: Vec2, bounds: Bounds, extension: float = 96.0
) -> list[tuple[Vec2, Vec2, Vec2, Vec2]]:
    """Build one sufficiently long extrusion quad for each lamp-facing edge."""
    if not poly:
        return []
    xmin, xmax, zmin, zmax = bounds
    corners = ((xmin, zmin), (xmin, zmax), (xmax, zmin), (xmax, zmax))
    # The longest lamp-to-bounds-corner distance, plus the caster's offset,
    # ensures even a ray beginning outside the bounds travels beyond them.
    bounds_reach = max(hypot(c[0] - lamp[0], c[1] - lamp[1]) for c in corners)
    caster_offset = max(hypot(v[0] - lamp[0], v[1] - lamp[1]) for v in poly)
    reach = max(extension, bounds_reach + caster_offset + 1.0)
    return [shadow_quad(edge, lamp, reach) for edge in silhouette_edges(poly, lamp)]


def point_in_convex(p: Vec2, poly: Sequence[Vec2]) -> bool:
    """Return whether ``p`` is inside or on a convex polygon of either winding."""
    if len(poly) < 3:
        return False
    positive = False
    negative = False
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        value = _cross(_sub(b, a), _sub(p, a))
        if abs(value) <= 1e-10 * max(1.0, hypot(*_sub(b, a)) ** 2):
            if _on_segment(p, a, b):
                continue
        if value > 0.0:
            positive = True
        elif value < 0.0:
            negative = True
        if positive and negative:
            return False
    return True


def in_cone(p: Vec2, cone: Cone) -> bool:
    """Return whether ``p`` is within the cone's range and half-angle."""
    delta = _sub(p, cone.pos)
    distance = hypot(*delta)
    if distance == 0.0:
        return True
    if cone.range <= 0.0 or cone.cone_deg <= 0.0 or distance > cone.range:
        return False
    facing_length = hypot(*cone.facing)
    if facing_length == 0.0:
        return False
    dot = _dot(delta, cone.facing)
    angle = atan2(abs(_cross(delta, cone.facing)), dot)
    return angle <= radians(cone.cone_deg * 0.5)


def lamp_lights(p: Vec2, cone: Cone, casters: Sequence[Sequence[Vec2]], bounds: Bounds) -> bool:
    """Return whether a cone reaches ``p`` without a caster shadowing it."""
    if not in_cone(p, cone):
        return False
    return not any(
        point_in_convex(p, quad)
        for caster in casters
        for quad in shadow_quads(caster, cone.pos, bounds)
    )


def is_lit(p: Vec2, cones: Sequence[Cone], casters: Sequence[Sequence[Vec2]], bounds: Bounds) -> bool:
    """Return whether any cone lights ``p``."""
    return any(lamp_lights(p, cone, casters, bounds) for cone in cones)


def lit_count(p: Vec2, cones: Sequence[Cone], casters: Sequence[Sequence[Vec2]], bounds: Bounds) -> int:
    """Count the cones that light ``p``."""
    return sum(1 for cone in cones if lamp_lights(p, cone, casters, bounds))


def segment_hits_polygon(a: Vec2, b: Vec2, poly: Sequence[Vec2]) -> bool:
    """Return whether a segment touches or enters a simple polygon."""
    if len(poly) < 3:
        return False
    if _point_in_polygon(a, poly) or _point_in_polygon(b, poly):
        return True
    for i, c in enumerate(poly):
        d = poly[(i + 1) % len(poly)]
        if _segments_intersect(a, b, c, d):
            return True
    return False


def _point_in_polygon(p: Vec2, poly: Sequence[Vec2]) -> bool:
    inside = False
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        if _on_segment(p, a, b):
            return True
        if (a[1] > p[1]) != (b[1] > p[1]):
            crossing_x = a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if p[0] < crossing_x:
                inside = not inside
    return inside


def _segments_intersect(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> bool:
    ab, cd = _sub(b, a), _sub(d, c)
    ac, ad = _sub(c, a), _sub(d, a)
    ca, cb = _sub(a, c), _sub(b, c)
    o1, o2 = _cross(ab, ac), _cross(ab, ad)
    o3, o4 = _cross(cd, ca), _cross(cd, cb)
    if ((o1 > 0.0 and o2 < 0.0) or (o1 < 0.0 and o2 > 0.0)) and (
        (o3 > 0.0 and o4 < 0.0) or (o3 < 0.0 and o4 > 0.0)
    ):
        return True
    return (
        (abs(o1) <= 1e-10 and _on_segment(c, a, b))
        or (abs(o2) <= 1e-10 and _on_segment(d, a, b))
        or (abs(o3) <= 1e-10 and _on_segment(a, c, d))
        or (abs(o4) <= 1e-10 and _on_segment(b, c, d))
    )


def _selftest() -> None:
    """Run deterministic shadow-volume checks and print the contract result."""
    import random

    square = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    diagonal = len(silhouette_edges(square, (-5.0, -5.0)))
    axis = len(silhouette_edges(square, (-5.0, 0.5)))
    assert diagonal == 2, f"diagonal silhouette expected 2 edges, got {diagonal}"
    assert axis == 1, f"axis silhouette expected 1 edge, got {axis}"

    cone = Cone((0.0, 0.0), (1.0, 0.0), 60.0, 20.0)
    caster = [(3.0, -0.5), (4.0, -0.5), (4.0, 0.5), (3.0, 0.5)]
    bounds = (-10.0, 10.0, -10.0, 10.0)
    assert not lamp_lights((6.0, 0.0), cone, [caster], bounds), "point behind caster should be shadowed"
    assert lamp_lights((3.5, 2.0), cone, [caster], bounds), "side point should remain lit"

    randomizer = random.Random(1234)
    mismatches = 0
    for _ in range(500):
        p = (randomizer.uniform(-10.0, 10.0), randomizer.uniform(-10.0, 10.0))
        if point_in_convex(p, caster):
            continue
        expected = in_cone(p, cone) and not segment_hits_polygon(cone.pos, p, caster)
        actual = lamp_lights(p, cone, [caster], bounds)
        if actual != expected:
            mismatches += 1
    assert mismatches == 0, f"shadow-volume mismatches: {mismatches}"
    print(f"SHADOW_TEST_OK mismatches={mismatches} silhouette_diag={diagonal} silhouette_axis={axis}")


if __name__ == "__main__":
    try:
        _selftest()
    except Exception as error:
        raise SystemExit(f"SHADOW_TEST_FAIL: {error}") from error
