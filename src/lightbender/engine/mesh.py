"""Procedural geometry: chamfered boxes, extruded footprints, screen quad.

Owner: D1 Engine. Zero external assets — every mesh is generated here.

Vertex layout (10 floats): position(3) normal(3) colour(3) ao(1).
Hard per-face normals are achieved by duplicating vertices per face, which is
exactly what gives the Monument Valley look its crisp facets.
"""
from __future__ import annotations

import ctypes
from typing import Iterable, Sequence

import numpy as np
from OpenGL import GL

FLOATS_PER_VERTEX = 10
STRIDE = FLOATS_PER_VERTEX * 4  # bytes


def _contiguous_f32(values: Sequence[Sequence[float]]) -> np.ndarray:
    if isinstance(values, np.ndarray):
        # Rule B.15: never silently upload float64 or a strided view. Fail loudly
        # here instead of producing garbage vertices three files away.
        if values.dtype != np.float32:
            raise ValueError(f"vertex array must be float32, got {values.dtype}")
        if not values.flags.c_contiguous:
            raise ValueError("vertex array must be C-contiguous")
        array = values
    else:
        array = np.asarray(values, dtype=np.float32)
    if array.ndim != 2 or array.shape[1] != FLOATS_PER_VERTEX:
        raise ValueError(f"vertex buffer must be (N, {FLOATS_PER_VERTEX}), got {array.shape}")
    return array


class Mesh:
    """A VAO/VBO/EBO pair built from a contiguous float32 array."""

    def __init__(self, vertices: Sequence[Sequence[float]], indices: Sequence[int], name: str = "") -> None:
        self.name = name
        self.vertex_data = _contiguous_f32(vertices)
        self.index_data = np.asarray(indices, dtype=np.uint32)
        if self.index_data.ndim != 1:
            raise ValueError("indices must be 1D")
        self.index_count = int(self.index_data.size)

        self.vao = int(GL.glGenVertexArrays(1))
        self.vbo = int(GL.glGenBuffers(1))
        self.ebo = int(GL.glGenBuffers(1))

        GL.glBindVertexArray(self.vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, self.vertex_data.nbytes, self.vertex_data, GL.GL_STATIC_DRAW)
        GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, self.index_data.nbytes, self.index_data, GL.GL_STATIC_DRAW)

        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 3, GL.GL_FLOAT, GL.GL_FALSE, STRIDE, ctypes.c_void_p(0))
        GL.glEnableVertexAttribArray(1)
        GL.glVertexAttribPointer(1, 3, GL.GL_FLOAT, GL.GL_FALSE, STRIDE, ctypes.c_void_p(12))
        GL.glEnableVertexAttribArray(2)
        GL.glVertexAttribPointer(2, 3, GL.GL_FLOAT, GL.GL_FALSE, STRIDE, ctypes.c_void_p(24))
        GL.glEnableVertexAttribArray(3)
        GL.glVertexAttribPointer(3, 1, GL.GL_FLOAT, GL.GL_FALSE, STRIDE, ctypes.c_void_p(36))

        GL.glBindVertexArray(0)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)

    def draw(self) -> None:
        GL.glBindVertexArray(self.vao)
        GL.glDrawElements(GL.GL_TRIANGLES, self.index_count, GL.GL_UNSIGNED_INT, None)

    def destroy(self) -> None:
        GL.glDeleteBuffers(1, [self.vbo])
        GL.glDeleteBuffers(1, [self.ebo])
        GL.glDeleteVertexArrays(1, [self.vao])


class ScreenQuad:
    """Two triangles covering NDC, for full-screen passes. Attribute 0 = vec2."""

    def __init__(self) -> None:
        quad = np.array([-1, -1, 1, -1, 1, 1, -1, 1], dtype=np.float32)
        indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)
        self.vao = int(GL.glGenVertexArrays(1))
        self.vbo = int(GL.glGenBuffers(1))
        self.ebo = int(GL.glGenBuffers(1))
        GL.glBindVertexArray(self.vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, quad.nbytes, quad, GL.GL_STATIC_DRAW)
        GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, GL.GL_STATIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 2 * 4, ctypes.c_void_p(0))
        GL.glBindVertexArray(0)

    def draw(self) -> None:
        GL.glBindVertexArray(self.vao)
        GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)


def _normalise(vector: Iterable[float]) -> tuple[float, float, float]:
    v = np.asarray(tuple(vector), dtype=np.float64)
    length = float(np.linalg.norm(v))
    if length < 1e-9:
        return (0.0, 1.0, 0.0)
    v = v / length
    return (float(v[0]), float(v[1]), float(v[2]))


def make_chamfered_box(
    width: float,
    height: float,
    depth: float,
    bevel: float = 0.06,
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ao_floor: float = 0.65,
) -> Mesh:
    """Build a box with 45-degree chamfers on all 12 edges and 8 corners.

    The chamfers catch a specular glint on every edge, which is most of the
    "expensive looking" impression for zero texture cost.
    """
    hx, hy, hz = width * 0.5, height * 0.5, depth * 0.5
    b = min(bevel, min(hx, hy, hz) * 0.45)
    verts: list[tuple[float, ...]] = []
    idx: list[int] = []

    def _vertex(point, normal) -> None:
        y = point[1]
        t = max(0.0, min(1.0, (y + hy) / 0.35))
        ao = ao_floor + (1.0 - ao_floor) * t
        verts.append(
            (
                point[0], point[1], point[2],
                normal[0], normal[1], normal[2],
                color[0], color[1], color[2], ao,
            )
        )

    def quad(p0, p1, p2, p3, normal) -> None:
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        pts = [p0, p1, p2, p3]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            pts = [p3, p2, p1, p0]
        base = len(verts)
        for point in pts:
            _vertex(point, normal)
        idx.extend((base, base + 1, base + 2, base, base + 2, base + 3))

    def tri(p0, p1, p2, normal) -> None:
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        pts = [p0, p1, p2]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            pts = [p2, p1, p0]
        base = len(verts)
        for point in pts:
            _vertex(point, normal)
        idx.extend((base, base + 1, base + 2))

    # --- 6 large faces, inset by the bevel --------------------------------
    for sy in (-1.0, 1.0):
        quad(
            (-hx + b, sy * hy, -hz + b),
            (hx - b, sy * hy, -hz + b),
            (hx - b, sy * hy, hz - b),
            (-hx + b, sy * hy, hz - b),
            (0.0, sy, 0.0),
        )
    for sx in (-1.0, 1.0):
        quad(
            (sx * hx, -hy + b, -hz + b),
            (sx * hx, -hy + b, hz - b),
            (sx * hx, hy - b, hz - b),
            (sx * hx, hy - b, -hz + b),
            (sx, 0.0, 0.0),
        )
    for sz in (-1.0, 1.0):
        quad(
            (-hx + b, -hy + b, sz * hz),
            (hx - b, -hy + b, sz * hz),
            (hx - b, hy - b, sz * hz),
            (-hx + b, hy - b, sz * hz),
            (0.0, 0.0, sz),
        )

    # --- 12 edge chamfers -------------------------------------------------
    for sy in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            quad(
                (-hx + b, sy * hy, sz * (hz - b)),
                (hx - b, sy * hy, sz * (hz - b)),
                (hx - b, sy * (hy - b), sz * hz),
                (-hx + b, sy * (hy - b), sz * hz),
                _normalise((0.0, sy, sz)),
            )
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            quad(
                (sx * hx, -hy + b, sz * (hz - b)),
                (sx * hx, hy - b, sz * (hz - b)),
                (sx * (hx - b), hy - b, sz * hz),
                (sx * (hx - b), -hy + b, sz * hz),
                _normalise((sx, 0.0, sz)),
            )
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            quad(
                (sx * (hx - b), sy * hy, -hz + b),
                (sx * (hx - b), sy * hy, hz - b),
                (sx * hx, sy * (hy - b), hz - b),
                (sx * hx, sy * (hy - b), -hz + b),
                _normalise((sx, sy, 0.0)),
            )

    # --- 8 corner triangles ----------------------------------------------
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                tri(
                    (sx * (hx - b), sy * hy, sz * (hz - b)),
                    (sx * hx, sy * (hy - b), sz * (hz - b)),
                    (sx * (hx - b), sy * (hy - b), sz * hz),
                    _normalise((sx, sy, sz)),
                )

    return Mesh(verts, idx, name=f"box_{width:g}x{height:g}x{depth:g}")


def make_floor(
    size_x: float,
    size_z: float | None = None,
    center_x: float = 0.0,
    center_z: float = 0.0,
) -> Mesh:
    """Flat quad on y=0 with an up normal. The grid is drawn in the shader."""
    if size_z is None:
        size_z = size_x
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    x0 = center_x - half_x
    x1 = center_x + half_x
    z0 = center_z - half_z
    z1 = center_z + half_z
    verts = [
        (x0, 0.0, z0, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
        (x0, 0.0, z1, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
        (x1, 0.0, z1, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
        (x1, 0.0, z0, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
    ]
    return Mesh(verts, (0, 1, 2, 0, 2, 3), name="floor")


def make_pillar(radius: float, height: float, sides: int = 8, color=(1.0, 1.0, 1.0)) -> Mesh:
    """Extruded regular prism, used for the player obelisk and decorative towers."""
    verts: list[tuple[float, ...]] = []
    idx: list[int] = []
    half = height * 0.5
    ring: list[tuple[float, float]] = []
    for i in range(sides):
        angle = (i / sides) * np.pi * 2.0
        ring.append((radius * np.cos(angle), radius * np.sin(angle)))

    # side faces
    for i in range(sides):
        x0, z0 = ring[i]
        x1, z1 = ring[(i + 1) % sides]
        normal = _normalise((x0 + x1, 0.0, z0 + z1))
        base = len(verts)
        for px, pz in ((x0, z0), (x1, z1)):
            for py in (-half, half):
                verts.append((px, py, pz, normal[0], normal[1], normal[2], *color, 1.0))
        # base+0=(x0,-h) base+1=(x0,+h) base+2=(x1,-h) base+3=(x1,+h)
        idx.extend((base, base + 3, base + 2, base, base + 1, base + 3))

    # top and bottom fans
    for sy in (1.0, -1.0):
        centre = len(verts)
        verts.append((0.0, sy * half, 0.0, 0.0, sy, 0.0, *color, 1.0))
        start = len(verts)
        for px, pz in ring:
            verts.append((px, sy * half, pz, 0.0, sy, 0.0, *color, 1.0))
        for i in range(sides):
            a = start + i
            b = start + (i + 1) % sides
            if sy > 0:
                idx.extend((centre, b, a))
            else:
                idx.extend((centre, a, b))

    return Mesh(verts, idx, name=f"prism_{sides}")


SHADOW_BODY_EYE_OFFSETS: tuple[
    tuple[float, float, float], tuple[float, float, float]
] = ((-0.065, 1.405, 0.075), (0.065, 1.405, 0.075))


def make_shadow_body() -> Mesh:
    """Build a low-poly hooded shadow-body with a recessed, forward-facing void.

    The cloak has no legs: its faceted panels narrow toward a ragged, dark hem.
    Facing 0 points along +Z, where the hood aperture and eye anchors sit.
    """
    vertices: list[tuple[float, ...]] = []
    indices: list[int] = []

    def emit_triangle(points, toward, shade: float, ao: float) -> None:
        p0, p1, p2 = (np.asarray(point, dtype=np.float64) for point in points)
        normal = np.cross(p1 - p0, p2 - p0)
        if float(np.dot(normal, toward)) < 0.0:
            p1, p2 = p2, p1
            normal = -normal
        normal = np.asarray(_normalise(normal), dtype=np.float64)
        base = len(vertices)
        for point in (p0, p1, p2):
            vertices.append(
                (
                    float(point[0]), float(point[1]), float(point[2]),
                    float(normal[0]), float(normal[1]), float(normal[2]),
                    shade, shade, shade, max(0.0, min(1.0, ao)),
                )
            )
        indices.extend((base, base + 1, base + 2))

    def emit_quad(points, toward, shade: float, ao: float) -> None:
        p0, p1, p2, p3 = points
        emit_triangle((p0, p1, p2), toward, shade, ao)
        emit_triangle((p0, p2, p3), toward, shade, ao)

    # Twelve-sided cloak rings. The base is deliberately narrower than the
    # collision radius and its deterministic height/radius offsets break up the
    # hem into shallow points without allowing any vertex to leave the footprint.
    sides = 12
    hem_y = (0.018, 0.055, 0.027, 0.012, 0.043, 0.020, 0.060, 0.016, 0.031, 0.010, 0.048, 0.022)
    hem_r = (0.270, 0.292, 0.278, 0.263, 0.286, 0.270, 0.296, 0.266, 0.281, 0.260, 0.289, 0.272)
    body_rings: list[list[tuple[float, float, float]]] = []
    for layer in range(4):
        ring: list[tuple[float, float, float]] = []
        for i in range(sides):
            angle = 2.0 * np.pi * i / sides
            if layer == 0:
                radius, y = hem_r[i], hem_y[i]
            elif layer == 1:
                radius, y = 0.225 + (0.008 if i % 3 == 0 else 0.0), 0.43 + 0.012 * (i % 2)
            elif layer == 2:
                radius, y = 0.235 + (0.008 if i % 4 == 1 else 0.0), 0.88 + 0.018 * (i % 3)
            else:
                radius, y = 0.245 + (0.010 if i % 3 == 1 else 0.0), 1.16 + 0.014 * (i % 2)
            ring.append((radius * np.sin(angle), y, radius * np.cos(angle)))
        body_rings.append(ring)

    for layer in range(len(body_rings) - 1):
        lower, upper = body_rings[layer], body_rings[layer + 1]
        mid_y = (sum(point[1] for point in lower) + sum(point[1] for point in upper)) / (2 * sides)
        shade = 0.40 + 0.22 * min(1.0, mid_y / 1.15)
        ao = 0.24 + 0.66 * min(1.0, mid_y / 1.16)
        for i in range(sides):
            j = (i + 1) % sides
            p0, p1, p2, p3 = lower[i], lower[j], upper[j], upper[i]
            centre_x = (p0[0] + p1[0] + p2[0] + p3[0]) * 0.25
            centre_z = (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25
            # A small fixed facet modulation keeps the cloak visibly planar.
            facet_shade = shade * (0.94 + 0.04 * (i % 3))
            emit_quad((p0, p1, p2, p3), (centre_x, 0.15, centre_z), facet_shade, ao)

    # The hood is a faceted rear dome, open at +Z. Its front rim surrounds an
    # ellipse; progressively smaller rings converge behind the face opening.
    hood_y = 1.385
    hood_sides = 10
    hood_rings: list[list[tuple[float, float, float]]] = []
    for rx, ry, z in ((0.225, 0.292, 0.105), (0.195, 0.252, -0.005), (0.135, 0.176, -0.112), (0.067, 0.088, -0.190)):
        ring = []
        for i in range(hood_sides):
            angle = 2.0 * np.pi * i / hood_sides
            # The slight fixed contour variation makes the hood less mechanical.
            variation = 1.0 + (0.025 if i in (1, 4, 7) else -0.012 if i in (2, 6, 9) else 0.0)
            ring.append((rx * variation * np.sin(angle), hood_y + ry * variation * np.cos(angle), z))
        hood_rings.append(ring)

    for layer in range(len(hood_rings) - 1):
        outer, inner = hood_rings[layer], hood_rings[layer + 1]
        for i in range(hood_sides):
            j = (i + 1) % hood_sides
            p0, p1, p2, p3 = outer[i], outer[j], inner[j], inner[i]
            centre = tuple(sum(point[k] for point in (p0, p1, p2, p3)) * 0.25 for k in range(3))
            emit_quad((p0, p1, p2, p3), (centre[0], centre[1] - hood_y, centre[2] + 0.015), 0.62 + 0.025 * (i % 3), 0.78)

    hood_tip = (0.0, hood_y, -0.235)
    last_ring = hood_rings[-1]
    for i in range(hood_sides):
        j = (i + 1) % hood_sides
        p0, p1 = last_ring[i], last_ring[j]
        centre = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1] + hood_tip[1]) / 3.0, (p0[2] + p1[2] + hood_tip[2]) / 3.0)
        emit_triangle((p0, p1, hood_tip), (centre[0], centre[1] - hood_y, centre[2] + 0.015), 0.64, 0.80)

    # Raised front lip and a short inward-facing tunnel make the near-black
    # backing read as a recessed void from the fixed three-quarter camera.
    outer_lip = hood_rings[0]
    inner_front = []
    inner_back = []
    for i in range(hood_sides):
        angle = 2.0 * np.pi * i / hood_sides
        shape = 1.0 + (0.025 if i in (1, 4, 7) else -0.012 if i in (2, 6, 9) else 0.0)
        inner_front.append((0.145 * shape * np.sin(angle), hood_y + 0.198 * shape * np.cos(angle), 0.105))
        inner_back.append((0.137 * shape * np.sin(angle), hood_y + 0.188 * shape * np.cos(angle), 0.028))

    for i in range(hood_sides):
        j = (i + 1) % hood_sides
        p0, p1, p2, p3 = outer_lip[i], outer_lip[j], inner_front[j], inner_front[i]
        emit_quad((p0, p1, p2, p3), (0.0, 0.0, 1.0), 0.70 + 0.025 * (i % 2), 0.88)
        q0, q1, q2, q3 = inner_front[i], inner_front[j], inner_back[j], inner_back[i]
        centre_x = sum(point[0] for point in (q0, q1, q2, q3)) * 0.25
        centre_y = sum(point[1] for point in (q0, q1, q2, q3)) * 0.25
        emit_quad((q0, q1, q2, q3), (-centre_x, hood_y - centre_y, 0.02), 0.38, 0.52)

    void_centre = (0.0, hood_y, 0.027)
    for i in range(hood_sides):
        j = (i + 1) % hood_sides
        emit_triangle((void_centre, inner_back[i], inner_back[j]), (0.0, 0.0, 1.0), 0.35, 0.62)

    return Mesh(vertices, indices, name="shadow_body")


def _cross2(a, b, c) -> float:
    """Signed area of triangle abc in the (x, z) plane. Positive = left turn."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _triangulate_2d(points: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """Ear-clip a simple CCW polygon into triangles.

    Needed because L-shaped room walls are concave; a centroid fan would spill
    triangles outside the footprint and the edge pass would draw phantom lines.
    """
    indices = list(range(len(points)))
    triangles: list[tuple[int, int, int]] = []
    guard = 0
    while len(indices) > 3 and guard < 10000:
        guard += 1
        clipped = False
        for k in range(len(indices)):
            i0 = indices[k - 1]
            i1 = indices[k]
            i2 = indices[(k + 1) % len(indices)]
            a, b, c = points[i0], points[i1], points[i2]
            if _cross2(a, b, c) <= 1e-9:
                continue  # reflex vertex, not an ear
            contains = False
            for j in indices:
                if j in (i0, i1, i2):
                    continue
                p = points[j]
                if (
                    _cross2(a, b, p) >= 0.0
                    and _cross2(b, c, p) >= 0.0
                    and _cross2(c, a, p) >= 0.0
                ):
                    contains = True
                    break
            if contains:
                continue
            triangles.append((i0, i1, i2))
            indices.pop(k)
            clipped = True
            break
        if not clipped:
            break  # degenerate input; emit whatever remains below
    if len(indices) == 3:
        triangles.append((indices[0], indices[1], indices[2]))
    return triangles


def extrude_polygon_2d(
    points: Sequence[tuple[float, float]],
    height: float,
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ao_floor: float = 0.65,
) -> Mesh:
    """Extrude a closed 2D footprint (x, z) upward from y=0 to y=height.

    Handles concave footprints (L-walls) via ear clipping. Side faces get hard
    per-edge normals; the cap is flat. Winding is auto-corrected against the
    intended normal so callers never have to reason about orientation.
    """
    pts = [(float(x), float(z)) for x, z in points]
    if len(pts) < 3:
        raise ValueError("extrude_polygon_2d needs at least 3 points")

    area = 0.0
    for i in range(len(pts)):
        x0, z0 = pts[i]
        x1, z1 = pts[(i + 1) % len(pts)]
        area += x0 * z1 - x1 * z0
    if area < 0.0:
        pts.reverse()

    verts: list[tuple[float, ...]] = []
    idx: list[int] = []

    def _push(point, normal) -> None:
        t = max(0.0, min(1.0, point[1] / 0.35))
        ao = ao_floor + (1.0 - ao_floor) * t
        verts.append(
            (
                point[0], point[1], point[2],
                normal[0], normal[1], normal[2],
                color[0], color[1], color[2], ao,
            )
        )

    def _tri(p0, p1, p2, normal) -> None:
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        tri_pts = [p0, p1, p2]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            tri_pts = [p2, p1, p0]
        base = len(verts)
        for point in tri_pts:
            _push(point, normal)
        idx.extend((base, base + 1, base + 2))

    def _quad(p0, p1, p2, p3, normal) -> None:
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        quad_pts = [p0, p1, p2, p3]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            quad_pts = [p3, p2, p1, p0]
        base = len(verts)
        for point in quad_pts:
            _push(point, normal)
        idx.extend((base, base + 1, base + 2, base, base + 2, base + 3))

    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)
    h = float(height)

    # --- side walls -------------------------------------------------------
    for i in range(len(pts)):
        x0, z0 = pts[i]
        x1, z1 = pts[(i + 1) % len(pts)]
        dx, dz = x1 - x0, z1 - z0
        nx, nz = dz, -dx
        length = float(np.hypot(nx, nz))
        if length < 1e-9:
            continue
        nx, nz = nx / length, nz / length
        mx, mz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
        if nx * (mx - cx) + nz * (mz - cz) < 0.0:
            nx, nz = -nx, -nz
        normal = (nx, 0.0, nz)
        _quad(
            (x0, 0.0, z0),
            (x1, 0.0, z1),
            (x1, h, z1),
            (x0, h, z0),
            normal,
        )

    # --- top and bottom caps ---------------------------------------------
    for triangle in _triangulate_2d(pts):
        a = pts[triangle[0]]
        b = pts[triangle[1]]
        c = pts[triangle[2]]
        _tri((a[0], h, a[1]), (b[0], h, b[1]), (c[0], h, c[1]), (0.0, 1.0, 0.0))
        _tri((a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (c[0], 0.0, c[1]), (0.0, -1.0, 0.0))

    return Mesh(verts, idx, name=f"extrude_{len(pts)}")


def _run_mesh_self_test() -> None:
    """Build geometry with GL calls stubbed and check the procedural mesh contract."""
    from unittest.mock import patch

    gl_stubs = {
        "glGenVertexArrays": lambda count: 1,
        "glGenBuffers": lambda count: 1,
        "glBindVertexArray": lambda *args: None,
        "glBindBuffer": lambda *args: None,
        "glBufferData": lambda *args: None,
        "glEnableVertexAttribArray": lambda *args: None,
        "glVertexAttribPointer": lambda *args: None,
    }
    with patch.multiple(GL, **gl_stubs):
        mesh = make_shadow_body()

    vertices = mesh.vertex_data
    assert vertices.shape[0] > 0
    assert mesh.index_count > 0 and mesh.index_count % 3 == 0
    assert np.isfinite(vertices).all()
    assert int(mesh.index_data.max()) < len(vertices)
    assert float(vertices[:, 9].min()) >= 0.0
    assert float(vertices[:, 9].max()) <= 1.0
    base = vertices[vertices[:, 1] <= 0.08]
    assert len(base) > 0
    base_radius = float(np.sqrt(base[:, 0] ** 2 + base[:, 2] ** 2).max())
    assert base_radius <= 0.35
    print(
        f"MESH_TEST_OK vertices={len(vertices)} triangles={mesh.index_count // 3} "
        f"base_radius={base_radius:.3f}"
    )


if __name__ == "__main__":
    _run_mesh_self_test()
