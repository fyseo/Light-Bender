#!/usr/bin/env python3
r"""Write the procedural app icon out as PNGs and a multi-size Windows `.ico`.

The game never reads these files: `lightbender.engine.icon` draws the same mark
at runtime for the window icon. This tool exists so the exe, a store capsule or
a favicon can be produced from the exact same geometry.

Run:  $env:PYTHONPATH="src"; .\.venv\Scripts\python.exe tools/make_icon.py
      ... --out captures/icon --sizes 256 512 --no-ico
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lightbender.engine.icon import ICO_SIZES, render_icon, write_ico, write_png

DEFAULT_SIZES = (16, 24, 32, 48, 64, 128, 256, 512, 1024)
DEFAULT_OUT = ROOT / "build" / "icon"


def _label(path: Path) -> str:
    """Show paths relative to the repo when possible."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render the Light-Bender icon to PNGs and an .ico",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"output directory (default: {_label(DEFAULT_OUT)})",
    )
    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=list(DEFAULT_SIZES),
        metavar="PX",
        help="square PNG sizes to write (default: %(default)s)",
    )
    parser.add_argument(
        "--no-ico",
        action="store_true",
        help="skip the multi-size .ico",
    )
    args = parser.parse_args(argv)

    out: Path = args.out
    if any(size <= 0 for size in args.sizes):
        parser.error("every --sizes value must be positive")

    for size in sorted(set(args.sizes)):
        path = write_png(out / f"lightbender-{size:04d}.png", render_icon(size))
        print(f"[icon] {_label(path)} {size}x{size} {path.stat().st_size} B")

    if not args.no_ico:
        path = write_ico(out / "lightbender.ico")
        entries = ", ".join(str(size) for size in ICO_SIZES)
        print(f"[icon] {_label(path)} sizes={entries} {path.stat().st_size} B")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
