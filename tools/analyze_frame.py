"""Quantitative check of a captured frame against the backdrop requirements.

Usage: .\.venv\Scripts\python.exe tools/analyze_frame.py captures/frame_room1.png [more.png]
Prints border-ring brightness (should be dark, not white), ring high-frequency
energy (fog 'parts' = texture, flat fog = ~0), and center brightness.
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image


def analyze(path: str) -> None:
    img = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0
    lum = img.mean(axis=2)
    h, w = lum.shape
    ring = np.concatenate([
        lum[: int(h * 0.08)].ravel(),
        lum[-int(h * 0.08):].ravel(),
        lum[:, : int(w * 0.08)].ravel(),
        lum[:, -int(w * 0.08):].ravel(),
    ])
    cy, cx = h // 2, w // 2
    center = lum[cy - int(h * 0.15): cy + int(h * 0.15), cx - int(w * 0.15): cx + int(w * 0.15)]
    left_strip = lum[:, : int(w * 0.08)]
    hf = float(np.abs(np.diff(left_strip, axis=1)).mean())
    print(f"{path}")
    print(f"  frame_mean={lum.mean():.4f}  ring_mean={ring.mean():.4f} ring_max={ring.max():.4f} "
          f"ring_std={ring.std():.4f}")
    print(f"  center_mean={center.mean():.4f}  ring_highfreq={hf:.5f} (0=flat, >0=parted fog)")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analyze(p)
