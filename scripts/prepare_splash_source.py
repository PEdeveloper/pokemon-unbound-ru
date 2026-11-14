# -*- coding: utf-8 -*-
"""Reduce a large picture to a 240x160, 16-colour splash image.

    python scripts/prepare_splash_source.py <source.png> [patches/ru/splash/splash.png]

Downscales with Lanczos and quantizes to 16 colours with Floyd-Steinberg
dithering; then run scripts/build_splash.py. Needs Pillow.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "patches" / "ru" / "splash" / "splash.png"


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    output = Path(argv[2]) if len(argv) > 2 else DEFAULT_OUTPUT
    image = Image.open(argv[1]).convert("RGB").resize((240, 160), Image.LANCZOS)
    reduced = image.quantize(colors=16, method=Image.Quantize.MAXCOVERAGE, dither=Image.Dither.FLOYDSTEINBERG)
    reduced.save(output)
    print(f"saved {output}, {len(reduced.getcolors() or [])} colours")


if __name__ == "__main__":
    main(sys.argv)
