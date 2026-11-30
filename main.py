"""Entry point for Light-Bender.

Gate 3: playable Room 1. Fixed 3/4 camera, procedural geometry, HDR + edge +
bloom + ACES, and planar shadow volumes baked into a world-XZ lightmap. Move
from the spawn through a lethal beam by dragging the block to extend its
shadow. Controls: WASD move, mouse aim, LMB bolt, RMB grab/slide, wheel rotate
while holding, Space dash, R restart, F2 shadow overlay, F5 shader reload, ESC quit.

Run ``python main.py --selftest`` for a headless-ish render check used by QA.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow ``python main.py`` from the repo root without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from lightbender.app import App  # noqa: E402
from lightbender.core import loop  # noqa: E402


def main() -> None:
    app = App()
    if "--selftest" in sys.argv:
        app.selftest()
        return
    loop.run(app.window, app.update, app.render)


if __name__ == "__main__":
    main()
