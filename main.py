"""Entry point for Light-Bender.

Gate 2: shadow/light showroom. Fixed 3/4 camera, chamfered procedural geometry,
HDR + edge + bloom + ACES pipeline, and planar shadow volumes baked into a
world-XZ lightmap. WASD moves the cyan obelisk; standing in a lit pool drains
exposure, shadow restores it. R replays the room-entry settle, F2 toggles the
shadow debug overlay, F5 reloads shaders, ESC quits.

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
