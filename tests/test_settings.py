"""Headless checks for persisted display/audio settings."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lightbender.core.settings import Settings, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def test_defaults_start_in_borderless_fullscreen(self) -> None:
        settings = Settings()
        self.assertEqual(settings.display_mode, "borderless")
        self.assertTrue(settings.vsync)
        self.assertFalse(settings.muted)
        self.assertGreater(settings.master_volume, 0.0)

    def test_values_are_clamped_and_mode_is_validated(self) -> None:
        settings = Settings(
            master_volume=4.0,
            display_mode="nonsense",
            window_width=10,
            window_height=99999,
            refresh_rate=-3,
        ).sanitized()
        self.assertEqual(settings.master_volume, 1.0)
        self.assertEqual(settings.display_mode, "borderless")
        self.assertEqual(settings.window_width, 640)
        self.assertEqual(settings.window_height, 4320)
        self.assertEqual(settings.refresh_rate, 0)

    def test_round_trip_through_disk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            original = Settings(
                master_volume=0.35,
                muted=True,
                display_mode="windowed",
                window_width=1280,
                window_height=720,
                refresh_rate=60,
                vsync=False,
            )
            self.assertTrue(save_settings(original, path))
            loaded = load_settings(path)
            self.assertEqual(loaded, original)

    def test_missing_or_bad_file_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.json"
            self.assertEqual(load_settings(missing), Settings())
            bad = Path(directory) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertEqual(load_settings(bad), Settings())


if __name__ == "__main__":
    unittest.main()
