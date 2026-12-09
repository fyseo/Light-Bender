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


# Kept for import compatibility with the earlier hooded-body prototype.
SHADOW_BODY_EYE_OFFSETS: tuple[
    tuple[float, float, float], tuple[float, float, float]
] = ()


def make_shadow_body() -> Mesh:
    """Build a faceless shadow phantom with a distinct hood and mantle (~0.72 u).

    The torso narrows at the neck before flaring into a forward-canted cowl,
    giving the small silhouette a readable hood without adding eyes or limbs.
    Smooth shared normals keep the form organic; the grounded hem stays within
    the 0.35 u collision radius.
    """
    sides = 20
    # Grounded hem -> broad shoulders -> narrow neck -> flared hood/cowl.
    profile = (
        # (y, rx, rz_front, rz_back, z_center, ao)
        (0.004, 0.318, 0.302, 0.325, -0.008, 0.12),  # floor-kissing hem
        (0.085, 0.292, 0.278, 0.307, -0.010, 0.30),  # broad lower mantle
        (0.200, 0.240, 0.232, 0.260, -0.004, 0.52),  # tapered torso
        (0.325, 0.208, 0.202, 0.222,  0.008, 0.70),  # shoulders
        (0.405, 0.142, 0.145, 0.140,  0.018, 0.82),  # narrow neck
        (0.465, 0.160, 0.174, 0.140,  0.038, 0.88),  # forward cowl flare
        (0.540, 0.132, 0.148, 0.118,  0.050, 0.94),  # hood
        (0.635, 0.082, 0.098, 0.080,  0.045, 0.98),  # crown
        (0.690, 0.038, 0.045, 0.038,  0.030, 1.00),
    )

    # Build grid of positions first so we can compute smooth per-vertex normals.
    rings: list[list[np.ndarray]] = []
    for y, rx, rz_f, rz_b, zc, _ao in profile:
        ring: list[np.ndarray] = []
        for i in range(sides):
            angle = 2.0 * np.pi * i / sides
            sx = np.sin(angle)
            cz = np.cos(angle)
            rz = rz_f if cz >= 0.0 else rz_b
            # A restrained three-fold hem breaks the bell-like footprint.
            wave = 1.0 + (0.06 * np.sin(angle * 3.0) if y < 0.15 else 0.0)
            ring.append(np.array([rx * sx * wave, y, zc + rz * cz * wave], dtype=np.float64))
        rings.append(ring)

    crown = np.array([0.0, 0.72, 0.035], dtype=np.float64)

    # Assemble indexed positions & accumulate smooth outward normals.
    positions: list[np.ndarray] = []
    aos: list[float] = []
    for layer_idx, ring in enumerate(rings):
        ao_val = profile[layer_idx][5]
        for pt in ring:
            positions.append(pt)
            aos.append(ao_val)
    crown_idx = len(positions)
    positions.append(crown)
    aos.append(1.0)

    tris: list[tuple[int, int, int]] = []
    for layer in range(len(rings) - 1):
        r0 = layer * sides
        r1 = (layer + 1) * sides
        for i in range(sides):
            j = (i + 1) % sides
            p0, p1, p2, p3 = r0 + i, r0 + j, r1 + j, r1 + i
            # Verify outward winding against radial direction
            for a, b, c in ((p0, p1, p2), (p0, p2, p3)):
                n = np.cross(positions[b] - positions[a], positions[c] - positions[a])
                mid = (positions[a] + positions[b] + positions[c]) / 3.0
                if float(np.dot(n, np.array([mid[0], 0.15, mid[2]]))) < 0.0:
                    tris.append((a, c, b))
                else:
                    tris.append((a, b, c))

    top_base = (len(rings) - 1) * sides
    for i in range(sides):
        j = (i + 1) % sides
        a, b, c = top_base + i, top_base + j, crown_idx
        n = np.cross(positions[b] - positions[a], positions[c] - positions[a])
        if float(n[1]) < 0.0:
            tris.append((a, c, b))
        else:
            tris.append((a, b, c))

    accum_n = [np.zeros(3, dtype=np.float64) for _ in positions]
    for a, b, c in tris:
        fn = np.cross(positions[b] - positions[a], positions[c] - positions[a])
        accum_n[a] += fn
        accum_n[b] += fn
        accum_n[c] += fn

    vertices: list[tuple[float, ...]] = []
    for idx_v, pt in enumerate(positions):
        n = _normalise(accum_n[idx_v])
        vertices.append(
            (
                float(pt[0]), float(pt[1]), float(pt[2]),
                float(n[0]), float(n[1]), float(n[2]),
                1.0, 1.0, 1.0, float(aos[idx_v]),
            )
        )

    indices: list[int] = []
    for a, b, c in tris:
        indices.extend((a, b, c))
    return Mesh(vertices, indices, name="shadow_body")


def make_shadow_cloak_pool(
    sides: int = 28, radius_scale: float = 1.0, name: str = "shadow_cloak_pool"
) -> Mesh:
    """Build an upward-facing (CCW +Y) floor-hugging shadow tendril mesh (`mode = 2`).

    `ao` encodes radial weight (1.0 at centre -> 0.0 at outer edge) so
    `geometry.frag` animates curling shadow tendrils & floor ripples in real time.
    Visual only — never casts a shadow (RULES C.27).
    """
    vertices: list[tuple[float, ...]] = []
    indices: list[int] = []

    ring_defs = (
        (0.00, 0.014, 1.00),
        (0.24 * radius_scale, 0.013, 0.74),
        (0.42 * radius_scale, 0.012, 0.36),
        (0.58 * radius_scale, 0.011, 0.00),
    )

    vertices.append((0.0, ring_defs[0][1], 0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, ring_defs[0][2]))

    ring_starts: list[int] = []
    for r_base, y, radial_ao in ring_defs[1:]:
        ring_starts.append(len(vertices))
        for i in range(sides):
            angle = 2.0 * np.pi * i / sides
            sx = np.sin(angle)
            cz = np.cos(angle)
            trail = 1.0 + 0.22 * max(0.0, -cz)
            r = r_base * trail
            vertices.append(
                (
                    float(r * sx),
                    float(y),
                    float(r * cz),
                    0.0, 1.0, 0.0,
                    1.0, 1.0, 1.0,
                    float(radial_ao),
                )
            )

    def push_up_tri(a: int, b: int, c: int) -> None:
        pa = np.array(vertices[a][:3], dtype=np.float64)
        pb = np.array(vertices[b][:3], dtype=np.float64)
        pc = np.array(vertices[c][:3], dtype=np.float64)
        if float(np.cross(pb - pa, pc - pa)[1]) < 0.0:
            indices.extend((a, c, b))
        else:
            indices.extend((a, b, c))

    r0 = ring_starts[0]
    for i in range(sides):
        j = (i + 1) % sides
        push_up_tri(0, r0 + i, r0 + j)

    for k in range(len(ring_starts) - 1):
        a = ring_starts[k]
        b = ring_starts[k + 1]
        for i in range(sides):
            j = (i + 1) % sides
            push_up_tri(a + i, b + i, b + j)
            push_up_tri(a + i, b + j, a + j)

    return Mesh(vertices, indices, name=name)


def make_bolt_mesh() -> Mesh:
    """Build a sleek, forward-pointed (+Z) shadow-bolt shard."""
    tip = (0.0, 0.0, 0.34)
    tail = (0.0, 0.0, -0.26)
    ring = (
        (0.0, 0.075, 0.06),
        (0.095, 0.0, 0.04),
        (0.0, -0.075, 0.06),
        (-0.095, 0.0, 0.04),
    )
    vertices: list[tuple[float, ...]] = []
    indices: list[int] = []

    def add_tri(a, b, c, shade: float) -> None:
        va, vb, vc = (np.asarray(pt, dtype=np.float64) for pt in (a, b, c))
        n = _normalise(np.cross(vb - va, vc - va))
        base = len(vertices)
        for pt in (a, b, c):
            vertices.append(
                (
                    float(pt[0]), float(pt[1]), float(pt[2]),
                    float(n[0]), float(n[1]), float(n[2]),
                    shade, shade, shade, 1.0,
                )
            )
        indices.extend((base, base + 1, base + 2))

    for i in range(4):
        j = (i + 1) % 4
        add_tri(tip, ring[j], ring[i], 1.0)
        add_tri(tail, ring[i], ring[j], 0.65)
    return Mesh(vertices, indices, name="shadow_bolt")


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
    assert float(vertices[:, 1].max()) <= 0.75
    print(
        f"MESH_TEST_OK vertices={len(vertices)} "
        f"triangles={mesh.index_count // 3} base_radius={base_radius:.3f}"
    )


def make_gate_mesh(
    width: float = 2.0,
    height: float = 1.2,
    depth: float = 0.5,
    bevel: float = 0.06,
    color: tuple[float, float, float] = (0.12, 0.14, 0.18),
    ao_floor: float = 0.65,
) -> Mesh:
    """Heavy sluice-gate slab: chamfered box with industrial bevels.

    Designed to sink into the floor when open. The color is dark slate
    so it reads as machinery, not architecture.
    """
    return make_chamfered_box(width, height, depth, bevel, color, ao_floor)


def make_plate_mesh(
    radius: float = 1.0,
    height: float = 0.08,
    bevel: float = 0.03,
    color: tuple[float, float, float] = (0.09, 0.11, 0.15),
    ao_floor: float = 0.55,
) -> Mesh:
    """Pressure plate: low disc with a subtle chamfered edge.

    Sits nearly flush with the floor. The dark color and slight bevel
    catch light to indicate interactivity without glowing.
    """
    return make_chamfered_box(radius * 2.0, height, radius * 2.0, bevel, color, ao_floor)


def make_switch_mesh(
    lever_length: float = 1.4,
    lever_thickness: float = 0.06,
    base_width: float = 0.3,
    base_height: float = 0.4,
    base_depth: float = 0.3,
    bevel: float = 0.04,
    color: tuple[float, float, float] = (0.10, 0.12, 0.16),
    ao_floor: float = 0.65,
) -> Mesh:
    """Wall-mounted lever switch: base box + long thin lever arm.

    The lever rotates visually when the switch toggles (latch/momentary).
    Returns a compound mesh (base + lever as one mesh for simplicity).
    """
    # For now return the base; lever rotation is handled in shader/instance transform
    # We'll model the lever as part of the base with a distinct top face
    hx = base_width * 0.5
    hy = base_height * 0.5
    hz = base_depth * 0.5
    b = min(bevel, min(hx, hy, hz) * 0.45)

    verts = []
    idx = []

    def _vertex(point, normal):
        y = point[1]
        t = max(0.0, min(1.0, (y + hy) / (hy * 2.0)))
        ao = ao_floor + (1.0 - ao_floor) * t
        verts.append(
            (
                point[0], point[1], point[2],
                normal[0], normal[1], normal[2],
                color[0], color[1], color[2], ao,
            )
        )

    def quad(p0, p1, p2, p3, normal):
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        pts = [p0, p1, p2, p3]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            pts = [p3, p2, p1, p0]
        base = len(verts)
        for point in pts:
            _vertex(point, normal)
        idx.extend((base, base + 1, base + 2, base, base + 2, base + 3))

    def tri(p0, p1, p2, normal):
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        pts = [p0, p1, p2]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            pts = [p2, p1, p0]
        base = len(verts)
        for point in pts:
            _vertex(point, normal)
        idx.extend((base, base + 1, base + 2))

    # Base box (mounted on wall at z=0, extending into room)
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

    # 12 edge chamfers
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

    # 8 corner triangles
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                tri(
                    (sx * (hx - b), sy * hy, sz * (hz - b)),
                    (sx * hx, sy * (hy - b), sz * (hz - b)),
                    (sx * (hx - b), sy * (hy - b), sz * hz),
                    _normalise((sx, sy, sz)),
                )

    # Lever arm: thin box extending in +Z from base front face
    lh = lever_length
    lt = lever_thickness
    # Lever starts at base front-top, extends forward
    lever_hx = lt * 0.5
    lever_hy = lt * 0.5
    lever_hz = lh * 0.5
    lb = min(bevel, min(lever_hx, lever_hy, lever_hz) * 0.45)

    lever_base_y = hy - lb  # top of base
    lever_center_z = hz + lever_hz  # in front of base

    # Add lever as part of same mesh (offset vertically)
    for sy in (-1.0, 1.0):
        quad(
            (-lever_hx + lb, lever_base_y + sy * lever_hy, lever_center_z - lever_hz + lb),
            (lever_hx - lb, lever_base_y + sy * lever_hy, lever_center_z - lever_hz + lb),
            (lever_hx - lb, lever_base_y + sy * lever_hy, lever_center_z + lever_hz - lb),
            (-lever_hx + lb, lever_base_y + sy * lever_hy, lever_center_z + lever_hz - lb),
            (0.0, sy, 0.0),
        )
    for sx in (-1.0, 1.0):
        quad(
            (sx * lever_hx, lever_base_y - lever_hy + lb, lever_center_z - lever_hz + lb),
            (sx * lever_hx, lever_base_y - lever_hy + lb, lever_center_z + lever_hz - lb),
            (sx * lever_hx, lever_base_y + lever_hy - lb, lever_center_z + lever_hz - lb),
            (sx * lever_hx, lever_base_y + lever_hy - lb, lever_center_z - lever_hz + lb),
            (sx, 0.0, 0.0),
        )
    for sz in (-1.0, 1.0):
        quad(
            (-lever_hx + lb, lever_base_y - lever_hy + lb, sz * lever_hz + lever_center_z),
            (lever_hx - lb, lever_base_y - lever_hy + lb, sz * lever_hz + lever_center_z),
            (lever_hx - lb, lever_base_y + lever_hy - lb, sz * lever_hz + lever_center_z),
            (-lever_hx + lb, lever_base_y + lever_hy - lb, sz * lever_hz + lever_center_z),
            (0.0, 0.0, sz),
        )

    # Lever chamfers
    for sy in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            quad(
                (-lever_hx + lb, lever_base_y + sy * lever_hy, lever_center_z + sz * (lever_hz - lb)),
                (lever_hx - lb, lever_base_y + sy * lever_hy, lever_center_z + sz * (lever_hz - lb)),
                (lever_hx - lb, lever_base_y + sy * (lever_hy - lb), lever_center_z + sz * lever_hz),
                (-lever_hx + lb, lever_base_y + sy * (lever_hy - lb), lever_center_z + sz * lever_hz),
                _normalise((0.0, sy, sz)),
            )
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            quad(
                (sx * lever_hx, lever_base_y - lever_hy + lb, lever_center_z + sz * (lever_hz - lb)),
                (sx * lever_hx, lever_base_y + lever_hy - lb, lever_center_z + sz * (lever_hz - lb)),
                (sx * (lever_hx - lb), lever_base_y + lever_hy - lb, lever_center_z + sz * lever_hz),
                (sx * (lever_hx - lb), lever_base_y - lever_hy + lb, lever_center_z + sz * lever_hz),
                _normalise((sx, 0.0, sz)),
            )
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            quad(
                (sx * (lever_hx - lb), lever_base_y + sy * lever_hy, lever_center_z - lever_hz + lb),
                (sx * (lever_hx - lb), lever_base_y + sy * lever_hy, lever_center_z + lever_hz - lb),
                (sx * lever_hx, lever_base_y + sy * (lever_hy - lb), lever_center_z + lever_hz - lb),
                (sx * lever_hx, lever_base_y + sy * (lever_hy - lb), lever_center_z - lever_hz + lb),
                _normalise((sx, sy, 0.0)),
            )
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                tri(
                    (sx * (lever_hx - lb), lever_base_y + sy * lever_hy, lever_center_z + sz * (lever_hz - lb)),
                    (sx * lever_hx, lever_base_y + sy * (lever_hy - lb), lever_center_z + sz * lever_hz),
                    (sx * (lever_hx - lb), lever_base_y + sy * (lever_hy - lb), lever_center_z + sz * lever_hz),
                    _normalise((sx, sy, sz)),
                )

    return Mesh(verts, idx, name="switch")


def make_sensor_mesh(
    radius: float = 0.8,
    height: float = 0.04,
    bevel: float = 0.02,
    color: tuple[float, float, float] = (0.05, 0.07, 0.10),
    ao_floor: float = 0.45,
) -> Mesh:
    """Floor rune sensor: thin disc that glows when lit/dark.

    The low profile and dark color make it nearly invisible until
    the shader animates a glow based on signal state.
    """
    return make_chamfered_box(radius * 2.0, height, radius * 2.0, bevel, color, ao_floor)


def make_lamp_housing_mesh(
    body_width: float = 0.35,
    body_height: float = 0.55,
    body_depth: float = 0.35,
    lens_radius: float = 0.18,
    lens_depth: float = 0.12,
    bevel: float = 0.05,
    body_color: tuple[float, float, float] = (0.12, 0.14, 0.18),
    lens_color: tuple[float, float, float] = (1.0, 0.7, 0.36),
    ao_floor: float = 0.65,
) -> Mesh:
    """Rotatable lamp housing: body box + forward lens.

    The lens face is the light emitter. The housing rotates as a unit
    when the player aims the lamp. The lens is a separate color so
    the shader can apply emissive bloom to it.
    """
    hx = body_width * 0.5
    hy = body_height * 0.5
    hz = body_depth * 0.5
    b = min(bevel, min(hx, hy, hz) * 0.45)

    verts = []
    idx = []

    def _vertex(point, normal, color):
        y = point[1]
        t = max(0.0, min(1.0, (y + hy) / (hy * 2.0)))
        ao = ao_floor + (1.0 - ao_floor) * t
        verts.append(
            (
                point[0], point[1], point[2],
                normal[0], normal[1], normal[2],
                color[0], color[1], color[2], ao,
            )
        )

    def quad(p0, p1, p2, p3, normal, color):
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        pts = [p0, p1, p2, p3]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            pts = [p3, p2, p1, p0]
        base = len(verts)
        for point in pts:
            _vertex(point, normal, color)
        idx.extend((base, base + 1, base + 2, base, base + 2, base + 3))

    def tri(p0, p1, p2, normal, color):
        a = np.subtract(p1, p0)
        c = np.subtract(p2, p0)
        pts = [p0, p1, p2]
        if float(np.dot(np.cross(a, c), normal)) < 0.0:
            pts = [p2, p1, p0]
        base = len(verts)
        for point in pts:
            _vertex(point, normal, color)
        idx.extend((base, base + 1, base + 2))

    # --- Body box (6 faces with chamfers) ---
    for sy in (-1.0, 1.0):
        quad(
            (-hx + b, sy * hy, -hz + b),
            (hx - b, sy * hy, -hz + b),
            (hx - b, sy * hy, hz - b),
            (-hx + b, sy * hy, hz - b),
            (0.0, sy, 0.0),
            body_color,
        )
    for sx in (-1.0, 1.0):
        quad(
            (sx * hx, -hy + b, -hz + b),
            (sx * hx, -hy + b, hz - b),
            (sx * hx, hy - b, hz - b),
            (sx * hx, hy - b, -hz + b),
            (sx, 0.0, 0.0),
            body_color,
        )
    for sz in (-1.0, 1.0):
        quad(
            (-hx + b, -hy + b, sz * hz),
            (hx - b, -hy + b, sz * hz),
            (hx - b, hy - b, sz * hz),
            (-hx + b, hy - b, sz * hz),
            (0.0, 0.0, sz),
            body_color,
        )

    # --- 12 edge chamfers ---
    for sy in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            quad(
                (-hx + b, sy * hy, sz * (hz - b)),
                (hx - b, sy * hy, sz * (hz - b)),
                (hx - b, sy * (hy - b), sz * hz),
                (-hx + b, sy * (hy - b), sz * hz),
                _normalise((0.0, sy, sz)),
                body_color,
            )
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            quad(
                (sx * hx, -hy + b, sz * (hz - b)),
                (sx * hx, hy - b, sz * (hz - b)),
                (sx * (hx - b), hy - b, sz * hz),
                (sx * (hx - b), -hy + b, sz * hz),
                _normalise((sx, 0.0, sz)),
                body_color,
            )
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            quad(
                (sx * (hx - b), sy * hy, -hz + b),
                (sx * (hx - b), sy * hy, hz - b),
                (sx * hx, sy * (hy - b), hz - b),
                (sx * hx, sy * (hy - b), -hz + b),
                _normalise((sx, sy, 0.0)),
                body_color,
            )

    # --- 8 corner triangles ---
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                tri(
                    (sx * (hx - b), sy * hy, sz * (hz - b)),
                    (sx * hx, sy * (hy - b), sz * (hz - b)),
                    (sx * (hx - b), sy * (hy - b), sz * hz),
                    _normalise((sx, sy, sz)),
                    body_color,
                )

    # --- Lens face (front +Z): inset disc with emissive color ---
    lh = lens_depth
    lhr = lens_radius
    lens_b = min(bevel * 0.5, lhr * 0.3)

    # Lens front face (emissive)
    for sy in (-1.0, 1.0):
        quad(
            (-lhr + lens_b, sy * lhr, hz + lh),
            (lhr - lens_b, sy * lhr, hz + lh),
            (lhr - lens_b, sy * lhr, hz),
            (-lhr + lens_b, sy * lhr, hz),
            (0.0, sy, 0.0),
            lens_color,
        )
    for sx in (-1.0, 1.0):
        quad(
            (sx * lhr, -lhr + lens_b, hz + lh),
            (sx * lhr, -lhr + lens_b, hz),
            (sx * lhr, lhr - lens_b, hz),
            (sx * lhr, lhr - lens_b, hz + lh),
            (sx, 0.0, 0.0),
            lens_color,
        )
    for sz in (-1.0, 1.0):
        quad(
            (-lhr + lens_b, -lhr + lens_b, sz * lh + hz),
            (lhr - lens_b, -lhr + lens_b, sz * lh + hz),
            (lhr - lens_b, lhr - lens_b, sz * lh + hz),
            (-lhr + lens_b, lhr - lens_b, sz * lh + hz),
            (0.0, 0.0, sz),
            lens_color,
        )

    return Mesh(verts, idx, name="lamp_housing")


if __name__ == "__main__":
    _run_mesh_self_test()
