r"""Capture a screenshot of the running game to captures/ for visual review.

Run:  $env:PYTHONPATH="src"; .\.venv\Scripts\python.exe tools/capture_frame.py [room_index] [name] [x z]
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("LIGHTBENDER_WINDOWED", "1")

import glm
import numpy as np
from PIL import Image
from OpenGL import GL

from lightbender.app import App


def main() -> None:
    room_index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    name = sys.argv[2] if len(sys.argv) > 2 else f"frame_room{room_index + 1}"
    px = float(sys.argv[3]) if len(sys.argv) > 3 else None
    pz = float(sys.argv[4]) if len(sys.argv) > 4 else None

    app = App()
    try:
        # Dismiss title card, load requested room
        from lightbender.game.state import GameState
        app.state.transition(GameState.PLAYING)
        app.title_card_time_left = 0.0
        if room_index > 0:
            app._load_room(room_index)
        if px is not None and pz is not None:
            app.world.player.pos.x = px
            app.world.player.pos.z = pz
            app.world.player.velocity = glm.vec3(0.0)

        # Run a few frames so lighting/backdrop settle
        for _ in range(30):
            app.update(1.0 / 60.0)
            app.render(0.0)

        # Read the HDR scene target (QA path, not gameplay readback)
        width, height = app.renderer.width, app.renderer.height
        GL.glBindTexture(GL.GL_TEXTURE_2D, app.renderer.scene.color)
        hdr = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT)
        pixels = np.frombuffer(hdr, dtype=np.float32).reshape(height, width, 4)[:, :, :3]

        # Simple ACES-ish tonemap + gamma for preview
        pixels = 1.0 - np.exp(-pixels * 1.2)
        pixels = np.clip(pixels, 0.0, 1.0) ** (1.0 / 2.2)
        img = Image.fromarray((pixels * 255).astype(np.uint8), "RGB")
        img = img.transpose(Image.FLIP_TOP_BOTTOM)

        out = ROOT / "captures" / f"{name}.png"
        out.parent.mkdir(exist_ok=True)
        img.save(str(out))
        print(f"saved {out}")
    finally:
        app.text.destroy()
        import glfw
        glfw.terminate()
        app.close()


if __name__ == "__main__":
    main()