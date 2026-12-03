r"""Save an amplified difference of two fog captures.

Usage: .\.venv\Scripts\python.exe tools/fog_diff.py a.png b.png out.png [gain]
A screen-fixed artifact (e.g. a quad seam) cancels out in the difference;
a world-anchored fog pattern shows up as moving structure.
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image


def main() -> None:
    a, b, out = sys.argv[1], sys.argv[2], sys.argv[3]
    gain = float(sys.argv[4]) if len(sys.argv) > 4 else 8.0
    ia = np.asarray(Image.open(a).convert("L"), dtype=np.float32) / 255.0
    ib = np.asarray(Image.open(b).convert("L"), dtype=np.float32) / 255.0
    diff = np.clip((ia - ib) * gain + 0.5, 0.0, 1.0)
    Image.fromarray((diff * 255).astype(np.uint8), "L").save(out)
    print(f"saved {out} mean_abs_diff={np.abs(ia - ib).mean():.4f} max={np.abs(ia - ib).max():.4f}")


if __name__ == "__main__":
    main()
