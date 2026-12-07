r"""Measure whether the backdrop fog slides when the player walks.

Run from the repo root:

    $env:PYTHONPATH="src"; .\.venv\Scripts\python.exe tools/verify_fog_world_anchor.py

The tool loads room index 1 ("The Seam"), renders the backdrop pass only (no
room geometry) at player positions (0, 0) and (1, 0), and phase-correlates the
fog texture in the two HDR captures. Because the fixed-yaw camera follows the
player, moving the player +1 world unit also moves the camera +1 world unit.

The current fog is a level-anchored ground plane, so the intended result is a
near-zero screen shift: the grain is sampled from the room centre, not from a
nearby world layer. A large shift means the pattern is riding a close layer and
sliding opposite the player, which is the regression this tool guards against.
The two tonemapped captures are written to captures/.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import glm
import numpy as np
from PIL import Image
from OpenGL import GL

from lightbender.app import App

ROOM_INDEX = 1
POSITIONS = ((0.0, 0.0), (1.0, 0.0))
# Freeze shader time so the only difference between captures is camera motion.
FROZEN_TIME = 12.345
# Measure the fog curtain in the upper half of the frame. Keep the ROI above
# the water horizon (ray.y = 0 sits near the screen centre) so the world-anchored
# water ripple cannot bias the result with its own parallax.
ROI_TOP = 0.08
ROI_BOTTOM = 0.46
# Stability thresholds, in pixels, for a ~1.0 world-unit camera move.
STABLE_MAX_PX = 3.0
SLIDING_MIN_PX = 8.0
MIN_CONFIDENCE = 0.50


def _capture_backdrop(app: App, x: float, z: float) -> np.ndarray:
    """Render only the backdrop pass at player (x, z) and return the HDR pixels.

    `Renderer.draw([], camera, time)` still runs the backdrop pass (it is drawn
    before the instance loop), so an empty instance list is a pure backdrop.
    The camera is snapped to the new player focus with settling disabled: the
    only intended difference between captures is the 1.0-unit translation.
    """
    player = app.world.player
    player.pos.x = x
    player.pos.z = z
    player.velocity = glm.vec3(0.0)

    app.camera.begin_settle(0.0)
    app.camera.snap_to(app._focus())

    app.renderer.draw([], app.camera, FROZEN_TIME)

    width, height = app.renderer.width, app.renderer.height
    GL.glBindTexture(GL.GL_TEXTURE_2D, app.renderer.scene.color)
    hdr = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT)
    return np.frombuffer(hdr, dtype=np.float32).reshape(height, width, 4)[:, :, :3].copy()


def _save_preview(hdr: np.ndarray, path: Path) -> None:
    """Tonemap, gamma-correct and save a GL-bottom-up capture as a PNG."""
    pixels = 1.0 - np.exp(-hdr * 1.2)
    pixels = np.clip(pixels, 0.0, 1.0) ** (1.0 / 2.2)
    img = Image.fromarray((pixels * 255.0).astype(np.uint8), "RGB")
    img = img.transpose(Image.FLIP_TOP_BOTTOM)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path))


def _luma_top_down(hdr: np.ndarray) -> np.ndarray:
    """Grayscale luminance in display orientation (row 0 = top of image)."""
    rgb = hdr[::-1]
    return rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722


def _phase_shift(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """Phase-correlate two same-size images.

    Returns (shift_x, shift_y, confidence). The shift describes how far the
    pattern moved from `a` to `b`, in pixels, with +x right and +y down (display
    orientation). Confidence is derived from the peak-to-sidelobe ratio of the
    phase-correlation surface, in 0..1.
    """
    height, width = a.shape
    y0 = int(round(height * ROI_TOP))
    y1 = int(round(height * ROI_BOTTOM))
    a = a[y0:y1]
    b = b[y0:y1]

    # Hann window suppresses the circular wrap seam. Phase correlation is
    # invariant to linear filtering, so no high-pass is applied.
    window = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    a = (a - a.mean()) * window
    b = (b - b.mean()) * window

    spectrum = np.fft.fft2(a) * np.conj(np.fft.fft2(b))
    spectrum /= np.abs(spectrum) + 1e-12
    corr = np.fft.fftshift(np.fft.ifft2(spectrum).real)

    peak_y, peak_x = np.unravel_index(int(np.argmax(corr)), corr.shape)
    peak = float(corr[peak_y, peak_x])

    # Parabolic subpixel refinement around the integer peak.
    def subpixel(center: float, before: float, after: float) -> float:
        denom = before - 2.0 * center + after
        if abs(denom) < 1e-12:
            return 0.0
        return float(np.clip(0.5 * (before - after) / denom, -0.5, 0.5))

    dy = subpixel(
        peak,
        corr[(peak_y - 1) % corr.shape[0], peak_x],
        corr[(peak_y + 1) % corr.shape[0], peak_x],
    )
    dx = subpixel(
        peak,
        corr[peak_y, (peak_x - 1) % corr.shape[1]],
        corr[peak_y, (peak_x + 1) % corr.shape[1]],
    )

    # ifft(F * conj(G)) peaks at -(movement from A to B); negate so + means the
    # visible pattern moved right/down between the captures.
    shift_x = -((peak_x - corr.shape[1] // 2) + dx)
    shift_y = -((peak_y - corr.shape[0] // 2) + dy)

    # A raw phase-correlation peak is low when the shift varies across the
    # frame (parallax), so score it against the rest of the correlation surface:
    # peak-to-sidelobe ratio. Independent-noise images score ~6-7 here; a real
    # moving fog texture scores far above that.
    yy, xx = np.ogrid[: corr.shape[0], : corr.shape[1]]
    sidelobes = corr[((yy - peak_y) ** 2 + (xx - peak_x) ** 2) > 36]
    psr = (peak - float(sidelobes.mean())) / (float(sidelobes.std()) + 1e-12)
    confidence = float(np.clip(1.0 - np.exp(-max(psr - 6.0, 0.0) / 8.0), 0.0, 1.0))
    return shift_x, shift_y, confidence


def _classify(shift_x: float, shift_y: float, confidence: float) -> str:
    """Map the measured shift onto STABLE / SLIDING / UNCLEAR."""
    if confidence < MIN_CONFIDENCE:
        return "UNCLEAR"
    magnitude = float(np.hypot(shift_x, shift_y))
    if magnitude <= STABLE_MAX_PX:
        return "STABLE"
    if magnitude >= SLIDING_MIN_PX:
        return "SLIDING"
    return "UNCLEAR"


def main() -> None:
    app = App()
    try:
        from lightbender.game.state import GameState

        app.state.transition(GameState.PLAYING)
        app.title_card_time_left = 0.0
        app._load_room(ROOM_INDEX)

        # Let the room/lighting/backdrop settle with at least one normal frame.
        for _ in range(8):
            app.update(1.0 / 60.0)
            app.render(0.0)

        captures = []
        for index, (x, z) in enumerate(POSITIONS):
            hdr = _capture_backdrop(app, x, z)
            out = ROOT / "captures" / f"fog_anchor_{'ab'[index]}.png"
            _save_preview(hdr, out)
            captures.append(hdr)
            print(f"[fog-anchor] saved {out} player=({x:.2f}, {z:.2f})")

        gray_a = _luma_top_down(captures[0])
        gray_b = _luma_top_down(captures[1])
        shift_x, shift_y, confidence = _phase_shift(gray_a, gray_b)
        result = _classify(shift_x, shift_y, confidence)
        print(
            f"FOG_STABILITY_TEST shift_x={shift_x:+.2f} shift_y={shift_y:+.2f} "
            f"confidence={confidence:.3f} result={result}"
        )
    finally:
        app.text.destroy()
        import glfw

        glfw.terminate()
        app.close()


if __name__ == "__main__":
    main()
