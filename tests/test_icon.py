"""Headless checks for the procedural app icon (no OpenGL, no GLFW)."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lightbender.engine.icon import (  # noqa: E402
    ICO_SIZES,
    render_icon,
    write_ico,
    write_png,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class IconTests(unittest.TestCase):
    def test_render_is_square_deterministic_rgba(self) -> None:
        first = render_icon(32)
        second = render_icon(32)
        self.assertEqual(first.shape, (32, 32, 4))
        self.assertEqual(first.dtype.name, "uint8")
        self.assertEqual(first.tobytes(), second.tobytes())

    def test_tile_is_rounded_and_opaque_only_inside(self) -> None:
        alpha = render_icon(48)[:, :, 3]
        self.assertEqual(int(alpha[0, 0]), 0, "corner must be transparent")
        self.assertEqual(int(alpha[-1, -1]), 0, "corner must be transparent")
        self.assertEqual(int(alpha[24, 24]), 255, "centre must be opaque")
        self.assertGreater(int((alpha > 0).sum()), 48 * 48 // 2)

    def test_mark_keeps_the_amber_beam(self) -> None:
        rgba = render_icon(64).astype(int)
        warm = (rgba[:, :, 0] - rgba[:, :, 2]).max()
        self.assertGreater(int(warm), 40, "the beam must read warm, not grey")

    def test_tower_is_a_true_black_cut_out(self) -> None:
        rgba = render_icon(64)
        centre = rgba[60, 32]
        self.assertEqual(int(centre[3]), 255, "the tower sits inside the tile")
        self.assertEqual(tuple(int(channel) for channel in centre[:3]), (0, 0, 0))
        corner = rgba[5, 5]
        self.assertEqual(int(corner[3]), 255)
        self.assertGreater(int(corner[0]) + int(corner[1]) + int(corner[2]), 0)

    def test_every_size_renders_within_budget(self) -> None:
        for size in (16, 24, 32, 48, 64, 128, 256):
            with self.subTest(size=size):
                rgba = render_icon(size)
                self.assertEqual(rgba.shape, (size, size, 4))
                self.assertEqual(int(rgba[:, :, 3].max()), 255)

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            render_icon(0)
        with self.assertRaises(ValueError):
            render_icon(16, supersample=0)

    def test_png_has_a_valid_header(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = write_png(Path(folder) / "icon.png", render_icon(32))
            data = path.read_bytes()
        self.assertTrue(data.startswith(PNG_SIGNATURE))
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (32, 32))

    def test_ico_lists_every_size_with_png_entries(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            data = write_ico(Path(folder) / "icon.ico", (16, 32, 256)).read_bytes()

        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, 3))

        offset = 6
        for expected in (16, 32, 0):  # 256 is encoded as 0 in an ICO entry
            width, height, _colors, _reserved, _planes, _bits, length, start = (
                struct.unpack("<BBBBHHII", data[offset : offset + 16])
            )
            self.assertEqual((width, height), (expected, expected))
            self.assertEqual(data[start : start + 8], PNG_SIGNATURE)
            self.assertLessEqual(start + length, len(data))
            offset += 16

    def test_default_ico_covers_the_windows_shell_sizes(self) -> None:
        self.assertIn(16, ICO_SIZES)
        self.assertIn(32, ICO_SIZES)
        self.assertIn(48, ICO_SIZES)
        self.assertIn(256, ICO_SIZES)


if __name__ == "__main__":
    unittest.main()
