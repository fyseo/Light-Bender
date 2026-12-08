"""Headless QA checks owned by D7; no OpenGL or GLFW dependency."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

from debug_overlay import OverlayStats, format_overlay_lines, format_overlay_text


class DebugOverlayTests(unittest.TestCase):
    def test_format_overlay_contains_gate4_counters(self) -> None:
        stats = OverlayStats(
            fps=59.8,
            entity_count=17,
            lamp_count=2,
            shadow_quad_count=3,
            cpu_hit_test="DARK",
        )
        lines = format_overlay_lines(stats)
        self.assertEqual(
            lines,
            (
                "FPS  59.8",
                "ENTITIES 17",
                "LAMPS 2",
                "SHADOW QUADS 3",
                "CPU HIT TEST DARK",
            ),
        )
        self.assertEqual("\n".join(lines), format_overlay_text(stats))

    def test_negative_counter_is_rejected(self) -> None:
        bad = OverlayStats(
            fps=-1.0,
            entity_count=0,
            lamp_count=0,
            shadow_quad_count=0,
            cpu_hit_test="LIT",
        )
        with self.assertRaises(ValueError):
            format_overlay_lines(bad)

    def test_unknown_cpu_hit_is_rejected(self) -> None:
        bad = OverlayStats(
            fps=60.0,
            entity_count=1,
            lamp_count=1,
            shadow_quad_count=1,
            cpu_hit_test="UNKNOWN",
        )
        with self.assertRaises(ValueError):
            format_overlay_lines(bad)


class RepositoryQATests(unittest.TestCase):
    def test_sequence_json_exists_and_drafts_are_present(self) -> None:
        config_text = (ROOT / "src" / "lightbender" / "config.py").read_text(
            encoding="utf-8"
        )
        active = ("room01.json", "room02.json")
        drafts = ("room03.json", "room04.json", "room05.json")
        for name in active:
            self.assertIn(name, config_text)
        for name in active + drafts:
            path = ROOT / "levels" / name
            self.assertTrue(path.is_file(), name)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("name", data)
            self.assertIn("spawn", data)
            self.assertIn("exit", data)
            self.assertIn("lamps", data)

    def test_demo_documents_controls_and_m_verification(self) -> None:
        demo = (ROOT / "docs" / "DEMO.md").read_text(encoding="utf-8")
        for control in ("Enter", "P", "R", "N", "G", "F2", "F5", "M"):
            self.assertIn(control, demo)
        self.assertIn("clean black title", demo.lower())
        self.assertIn("crane-down reveal", demo.lower())
        self.assertIn("pause bar", demo.lower())
        self.assertIn("Audio.toggle_mute()", demo)
        self.assertIn("live effect is **[UNVERIFIED]**", demo)
        self.assertNotIn("M` mute is **NOT VERIFIED", demo)
        self.assertNotIn("pending D5 app integration", demo)

    def test_no_glreadpixels_in_source(self) -> None:
        matches = []
        for path in (ROOT / "src").rglob("*"):
            if path.is_file() and path.suffix in {".py", ".vert", ".frag"}:
                if "glReadPixels" in path.read_text(encoding="utf-8", errors="ignore"):
                    matches.append(str(path.relative_to(ROOT)))
        self.assertEqual(matches, [])

    def test_manager_app_mute_integration_is_present_not_live_verified(self) -> None:
        app = (ROOT / "src" / "lightbender" / "app.py").read_text(encoding="utf-8")
        self.assertIn("KEY_M", app)
        self.assertIn("self.audio.toggle_mute()", app)

    def test_d4_room_validator_accepts_room1(self) -> None:
        validator = ROOT / "tools" / "validate_level.py"
        if not validator.is_file():
            self.skipTest("D4 validator is not available")
        if sys.platform == "win32":
            python = ROOT / ".venv" / "Scripts" / "python.exe"
        else:
            python = ROOT / ".venv" / "bin" / "python"
        if not python.is_file():
            python = Path(sys.executable)
        result = subprocess.run(
            [str(python), str(validator), str(ROOT / "levels" / "room01.json")],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"D4 validator failed:\n{result.stdout}",
        )

    def test_no_placeholder_video_created_by_this_task(self) -> None:
        captures = ROOT / "captures"
        recordings = [
            path
            for pattern in ("*.mp4", "*.gif", "*.webm", "*.mov")
            for path in captures.glob(pattern)
        ]
        self.assertEqual(recordings, [])


if __name__ == "__main__":
    unittest.main()
