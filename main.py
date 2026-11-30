"""Entry point for Light-Bender.

Gate 0 behaviour: open a 1600x900 OpenGL 3.3 core window, clear to obsidian,
quit on ESC. D1/D2/D3 replace ``on_frame`` during the first three days.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow ``python main.py`` from the repo root without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from lightbender import config  # noqa: E402
from lightbender.engine.window import create_window, run  # noqa: E402


def on_frame(window, dt: float) -> None:
    """Per-frame callback. Deliberately empty until Gate 1."""
    return


def main() -> None:
    window = create_window(config.WINDOW_WIDTH, config.WINDOW_HEIGHT, config.WINDOW_TITLE)
    run(window, on_frame)


if __name__ == "__main__":
    main()
