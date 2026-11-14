"""Generate a fallback lib/ru_glyphs.py from a GNU Unifont .hex file.

Usage:
    python scripts/build_cyrillic_font.py --unifont .cache/font/unifont.hex \
        --output lib/ru_glyphs.py

The generated module embeds the 66 Cyrillic glyphs (64 bytes each) and their
advance widths, ready for the Russian font runtime patch. Release builds use
the compact atlas in lib/ru_reference_font.py instead; this script remains an
offline Unifont fallback. The .hex input is a development-only asset.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.cyrillic_font import build_russian_glyphs, parse_unifont_hex  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--unifont", default=".cache/font/unifont.hex")
    parser.add_argument("--output", default="lib/ru_glyphs.py")
    args = parser.parse_args()

    unifont = parse_unifont_hex(args.unifont)
    glyphs, widths = build_russian_glyphs(unifont)

    lines = [
        '"""Generated Cyrillic glyph data for the Russian font patch.',
        "",
        "Do not edit by hand. Regenerate with scripts/build_cyrillic_font.py.",
        'Glyphs are GNU Unifont-derived (OFL/GPL with font exception).',
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "# byte -> 64-byte packed-2bpp glyph (four 8x8 tiles, 16x16 cell, 14 rows used)",
        "RU_GLYPHS = {",
    ]
    for byte in sorted(glyphs):
        lines.append(f"    {byte:#04x}: {glyphs[byte]!r},")
    lines.append("}")
    lines.append("")
    lines.append("# byte -> advance width in pixels")
    lines.append("RU_WIDTHS = {")
    for byte in sorted(widths):
        lines.append(f"    {byte:#04x}: {widths[byte]},")
    lines.append("}")
    lines.append("")

    output = Path(args.output)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(glyphs)} glyphs and {len(widths)} widths to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
