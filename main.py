"""Entry point for Light-Bender: The Last Lighthouse.

Five-room light-and-shadow puzzle journey. Fixed 3/4 camera, procedural
geometry, HDR + edge + bloom + ACES, and planar shadow volumes baked into a
world-XZ lightmap. Drag the block to extend its shadow across the lethal beam.
Controls: WASD move, mouse aim, LMB bolt, RMB grab/slide, wheel rotate while
holding, Space dash, P pause (Enter resumes/dismisses title), R restart, N skip,
G god mode, F2 diagnostics, F5 reload room and shaders, M mute audio, ESC quit.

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
    try:
        if "--selftest" in sys.argv:
            app.selftest()
            return
        loop.run(app.window, app.update, app.render)
    finally:
        app.close()


if __name__ == "__main__":
    main()
