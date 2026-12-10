"""Procedural Light-Bender app icon: the "beam-cut grid" mark.

One normalised spec drives every surface: the live window icon, exported PNG
sizes and the multi-size `.ico`. Nothing is loaded from disk (RULES B.14) and
the rasteriser is numpy-only (RULES B.35), so the icon cannot drift from the
game's palette or depend on an external asset.

The mark is the game's thesis in three shapes: a warm lamp cone, a black
lighthouse cut out of it, and the floor grid surviving only inside the light.
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

import numpy as np

# sRGB, matching the in-game material roles: obsidian field, amber lamp.
FIELD = (5, 7, 11)
AMBER_TOP = (255, 187, 116)
AMBER_BOTTOM = (116, 70, 32)

TILE_RADIUS = 88.0 / 512.0
GRID_STEP = 150.0 / 512.0
GRID_HALF = 1.5 / 512.0
GRID_SHADE = 0.78

# Normalised master geometry (0..1 on the tile). The cone's apex sits behind
# the lantern; the tower is a black cut-out, so the mark reads as a shadow
# standing in light rather than a lamp icon.
CONE = (
    (300.0 / 512.0, 236.0 / 512.0),
    (-90.0 / 512.0, 540.0 / 512.0),
    (570.0 / 512.0, 540.0 / 512.0),
)
TOWER = (
    (240.0 / 512.0, 540.0 / 512.0),
    (270.0 / 512.0, 262.0 / 512.0),
    (330.0 / 512.0, 262.0 / 512.0),
    (360.0 / 512.0, 540.0 / 512.0),
)
LANTERN = (260.0 / 512.0, 208.0 / 512.0, 340.0 / 512.0, 262.0 / 512.0)
SLIT = (278.0 / 512.0, 220.0 / 512.0, 322.0 / 512.0, 240.0 / 512.0)

WINDOW_SIZES = (16, 24, 32, 48, 64)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _fill(points_px, res: int) -> np.ndarray:
    """Even-odd scanline fill of a pixel-space polygon."""
    mask = np.zeros((res, res), dtype=bool)
    count = len(points_px)
    for row in range(res):
        y = row + 0.5
        crossings: list[float] = []
        for i in range(count):
            x0, y0 = points_px[i]
            x1, y1 = points_px[(i + 1) % count]
            if (y0 <= y < y1) or (y1 <= y < y0):
                crossings.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        if not crossings:
            continue
        crossings.sort()
        for lo, hi in zip(crossings[0::2], crossings[1::2]):
            a = max(0, int(math.floor(lo + 0.5)))
            b = min(res, int(math.floor(hi + 0.5)))
            if b > a:
                mask[row, a:b] = True
    return mask


def _polygon(points_norm, res: int) -> np.ndarray:
    return _fill([(x * res, y * res) for x, y in points_norm], res)


def _rect(rect_norm, res: int) -> np.ndarray:
    x0, y0, x1, y1 = rect_norm
    return _polygon(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), res)


def _tile(res: int) -> np.ndarray:
    """Rounded-square tile polygon, inset by the icon radius."""
    radius = TILE_RADIUS * res
    corners = (
        (res - radius, radius, -90.0),
        (res - radius, res - radius, 0.0),
        (radius, res - radius, 90.0),
        (radius, radius, 180.0),
    )
    points: list[tuple[float, float]] = []
    for cx, cy, start in corners:
        for step in range(17):
            angle = math.radians(start + step * 90.0 / 16.0)
            points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    return _fill(points, res)


def _grid(res: int) -> np.ndarray:
    """45-degree floor grid, thin enough to vanish at small sizes."""
    half = GRID_HALF * res
    if half < 0.5:
        return np.zeros((res, res), dtype=bool)
    axis = np.arange(res, dtype=np.int32)
    diagonal = axis[None, :] + axis[:, None]
    anti = axis[None, :] - axis[:, None]
    step = GRID_STEP * res
    mask = np.zeros((res, res), dtype=bool)
    low = int(math.floor(-res / step)) - 1
    high = int(math.ceil((2 * res) / step)) + 1
    for index in range(low, high + 1):
        mask |= np.abs(diagonal - (0.5 * step + index * step)) <= half
        mask |= np.abs(anti - index * step) <= half
    return mask


def render_icon(size: int, supersample: int = 4) -> np.ndarray:
    """Return the mark as an RGBA `uint8` array of `size x size`."""
    size = int(size)
    if size <= 0:
        raise ValueError("icon size must be positive")
    if supersample < 1:
        raise ValueError("supersample must be >= 1")

    res = size * supersample
    ramp = (np.arange(res, dtype=np.float32) + 0.5) / res
    top = np.asarray(AMBER_TOP, dtype=np.float32)
    bottom = np.asarray(AMBER_BOTTOM, dtype=np.float32)
    grad = top[None, :] * (1.0 - ramp[:, None]) + bottom[None, :] * ramp[:, None]

    image = np.empty((res, res, 3), dtype=np.float32)
    image[:] = np.asarray(FIELD, dtype=np.float32)

    cone = _polygon(CONE, res)
    image[cone] = np.broadcast_to(grad[:, None, :], image.shape)[cone]

    # The floor grid exists only where the lamp reaches it.
    image[_grid(res) & cone] *= GRID_SHADE

    image[_polygon(TOWER, res)] = 0.0
    image[_rect(LANTERN, res)] = 0.0
    image[_rect(SLIT, res)] = top

    alpha = _tile(res).astype(np.float32)
    if supersample > 1:
        image = image.reshape(size, supersample, size, supersample, 3).mean(axis=(1, 3))
        alpha = alpha.reshape(size, supersample, size, supersample).mean(axis=(1, 3))

    out = np.empty((size, size, 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(image + 0.5, 0.0, 255.0).astype(np.uint8)
    out[:, :, 3] = np.clip(alpha * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    return out


def window_images(sizes: tuple[int, ...] = WINDOW_SIZES):
    """GLFW-ready `(width, height, pixels)` images for the OS window icon."""
    return [(size, size, render_icon(size).tolist()) for size in sizes]


def _png_bytes(rgba: np.ndarray) -> bytes:
    height, width = rgba.shape[:2]
    raw = b"".join(b"\x00" + rgba[row].tobytes() for row in range(height))

    def chunk(tag: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def write_png(path: str | Path, rgba: np.ndarray) -> Path:
    """Write one rendered icon as an RGBA PNG."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(_png_bytes(rgba))
    return target


def write_ico(path: str | Path, sizes: tuple[int, ...] = ICO_SIZES) -> Path:
    """Write a multi-size ICO (PNG-compressed entries, Vista and later)."""
    images = [(int(size), _png_bytes(render_icon(size))) for size in sizes]
    if not images:
        raise ValueError("an ICO needs at least one size")
    count = len(images)
    offset = 6 + 16 * count
    entries = b""
    payload = b""
    for size, data in images:
        if size > 256:
            raise ValueError(f"ICO entries cannot exceed 256 px (got {size})")
        dimension = 0 if size == 256 else size
        entries += struct.pack(
            "<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset
        )
        offset += len(data)
        payload += data
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(struct.pack("<HHH", 0, 1, count) + entries + payload)
    return target


def _selftest() -> int:
    first = render_icon(32)
    second = render_icon(32)
    assert first.shape == (32, 32, 4), first.shape
    assert first.dtype == np.uint8, first.dtype
    assert int(first[0, 0, 3]) == 0, "tile corner must be transparent"
    assert int(first[16, 16, 3]) == 255, "tile centre must be opaque"
    assert np.array_equal(first, second), "render must be deterministic"
    warm = first[:, :, 0].astype(np.int16) - first[:, :, 2].astype(np.int16)
    assert int(warm.max()) > 40, "the beam must read warm"
    print(
        f"ICON_TEST_OK size=32 opaque={int((first[:, :, 3] > 0).sum())} "
        f"warm_delta={int(warm.max())}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_selftest())
