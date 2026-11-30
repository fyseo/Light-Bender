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


def make_floor(size: float) -> Mesh:
    """Flat quad on y=0 with an up normal. The grid is drawn in the shader."""
    half = size * 0.5
    verts = [
        (-half, 0.0, -half, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
        (-half, 0.0, half, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
        (half, 0.0, half, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
        (half, 0.0, -half, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0),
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
