r"""Region-wise luminance check for captured frames.

Usage: .\.venv\Scripts\python.exe tools/analyze_regions.py captures/frame_room2_edge.png
Prints mean luminance for a grid of screen regions so we can tell backdrop
(dark fog) from lit geometry (bright) and check the fog gradient.
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image


def analyze(path: str, rows: int = 6, cols: int = 8) -> None:
    img = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0
    lum = img.mean(axis=2)
    h, w = lum.shape
    print(path)
    print("luminance grid (rows top->bottom):")
    for r in range(rows):
        row = []
        for c in range(cols):
            cell = lum[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols]
            row.append(f"{cell.mean():.3f}")
        print("  " + " ".join(row))
    # high-frequency energy per row band (fog parts = texture)
    print("row-band high-freq energy (texture => fog parts):")
    for r in range(rows):
        band = lum[r * h // rows:(r + 1) * h // rows, :]
        hf = float(np.abs(np.diff(band, axis=1)).mean())
        print(f"  band {r}: {hf:.5f}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analyze(p)
