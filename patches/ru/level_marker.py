"""Redraw the level marker ``Lv`` as «Ур» in every font.

``[LV]`` (F9 05) prints glyph 0x105 and ``\\Lv`` (byte 0x34) glyph 0x34 of
the current font, and both hold ``Lv``:

* FONT_SMALL (8x16 cells from 0x1EAF00): glyph 0x105 at 0x1ECFA0 is the
  marker in front of a Pokémon's level on the healthboxes and the party menu,
  glyph 0x34 at 0x1EB580 the one in the summary header. A cell is two stacked
  2bpp tiles; each row is two bytes, the low byte holding the right four
  pixels and the high byte the left four, the high pair of a byte leftmost
  (the layout lib.cyrillic_font documents for the big fonts). Pairs are 01
  ink, 10 shadow, 11 background, 00 outside the box. «Ур» is drawn in the
  cell rows ``Lv`` used (4-10): a seven-row У and an x-height р like the
  source v, with the font's shadow to the right, below and diagonally.
* The four 16x16 fonts (lib.cyrillic_font.FONT_OFFSETS) print the summary
  memo («Встреча: …, Lv 90») and dialogue such as «до Lv 32». There «Ур» has
  the shape and the shadow of those fonts' own У and р, side by side.
"""
from __future__ import annotations

from lib.cyrillic_font import FONT_OFFSETS, GLYPH_SIZE, decode_glyph, encode_glyph

OFFSET = 0x1ECFA0
SMALL_OFFSETS = (OFFSET, 0x1EB580)  # FONT_SMALL glyphs 0x105 and 0x34
SOURCE = bytes.fromhex("0000ffffffffffffff6fff6fff6f666f666f666f9a56ebaaffff000000000000")
INK, SHADOW, BACKGROUND = 1, 2, 3
TOP = 4
GLYPH = (
    "#.#....",
    "#.#....",
    "#.#....",
    ".##.###",
    "..#.#.#",
    "..#.###",
    "##..#..",
)

LEVEL_GLYPHS = (0x34, 0x105)
NORMAL_SOURCE = bytes.fromhex(
    "ffffffffffffffffff6fff6f6f6f6f6f00f000f000f000f000f000f000600060"
    "996fd96fe656faaaffffffff0000000000a000b000b000f000f000f000000000"
)
NORMAL_SOURCE_WIDTH = 10
NORMAL_TOP = 3
NORMAL_GLYPH = (
    "#...#.......",
    "#...#.......",
    "#...#.......",
    "#...#.####..",
    ".####.#...#.",
    "....#.#...#.",
    "#...#.#...#.",
    ".###..####..",
    "......#.....",
    "......#.....",
)
NORMAL_WIDTH = len(NORMAL_GLYPH[0])


def decode(data):
    rows = []
    for row in range(16):
        tile, line = divmod(row, 8)
        right = data[tile * 16 + line * 2]
        left = data[tile * 16 + line * 2 + 1]
        rows.append([(byte >> (6 - 2 * n)) & 3 for byte in (left, right) for n in range(4)])
    return rows


def encode(rows):
    out = bytearray()
    for row in rows:
        left = sum(pixel << (6 - 2 * n) for n, pixel in enumerate(row[:4]))
        right = sum(pixel << (6 - 2 * n) for n, pixel in enumerate(row[4:]))
        out += bytes((right, left))
    return bytes(out)


def shadowed(ink, width):
    """Pixels of ``ink`` with the shadow to the right, below and diagonally."""
    pixels = {}
    for x, y in ink:
        for dx, dy in ((1, 0), (0, 1), (1, 1)):
            if (x + dx, y + dy) not in ink and x + dx < width:
                pixels[x + dx, y + dy] = SHADOW
    for point in ink:
        pixels[point] = INK
    return pixels


def build_marker(source):
    rows = decode(source)
    for row in rows:
        for x, pixel in enumerate(row):
            if pixel in (INK, SHADOW):
                row[x] = BACKGROUND
    ink = {(x, TOP + y) for y, line in enumerate(GLYPH) for x, mark in enumerate(line) if mark == "#"}
    for (x, y), value in shadowed(ink, 8).items():
        rows[y][x] = value
    return encode(rows)


def build_normal_glyph():
    """The 16x16-font «Ур» cell (lib.cyrillic_font pixel values).

    Like the fonts' own glyphs: background in rows 0-13 within the advance,
    nothing outside it.
    """
    rows = [[BACKGROUND if x < NORMAL_WIDTH and y < 14 else 0 for x in range(16)] for y in range(16)]
    ink = {
        (x, NORMAL_TOP + y)
        for y, line in enumerate(NORMAL_GLYPH)
        for x, mark in enumerate(line)
        if mark == "#"
    }
    for (x, y), value in shadowed(ink, NORMAL_WIDTH).items():
        rows[y][x] = value
    return encode_glyph(rows)


def apply(context):
    rom = context.rom
    for offset in SMALL_OFFSETS:
        if bytes(rom[offset:offset + 32]) != SOURCE:
            raise ValueError(f"level marker glyph at 0x{offset:X} differs from the supported ROM")
    normal_slots = []
    for glyph_base, width_base in FONT_OFFSETS:
        for glyph in LEVEL_GLYPHS:
            start = glyph_base + glyph * GLYPH_SIZE
            if bytes(rom[start:start + GLYPH_SIZE]) != NORMAL_SOURCE or rom[width_base + glyph] != NORMAL_SOURCE_WIDTH:
                raise ValueError(f"level glyph 0x{glyph:X} of the font at 0x{glyph_base:X} differs")
            normal_slots.append((start, width_base + glyph))
    if not context.dry_run:
        marker = build_marker(SOURCE)
        for offset in SMALL_OFFSETS:
            rom[offset:offset + 32] = marker
        normal = build_normal_glyph()
        for start, width in normal_slots:
            rom[start:start + GLYPH_SIZE] = normal
            rom[width] = NORMAL_WIDTH
    return {
        "kind": "russian_level_marker",
        "text": "Ур",
        "writes": len(SMALL_OFFSETS) + len(normal_slots),
        "offset": f"0x{OFFSET:X}",
    }
