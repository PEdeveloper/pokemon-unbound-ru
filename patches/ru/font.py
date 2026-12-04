"""Inject Cyrillic glyphs and advances into the Unbound Latin fonts.

Most Russian UI text uses one of the four full-width fonts. FONT_SMALL prints
the battle move names (64-pixel windows), prices, the naming-screen control
hint and some whispered dialogue. Both families use the same packed 2bpp
half-row format; the small family is an 8x16 cell with a 13-pixel visible
height, and the normal family is a 16x16 cell.

The small Cyrillic letters are drawn for the small grid
(patches/ru/_small_glyphs.py) with FireRed's small-Latin advances of four to
six pixels. Copies of the normal glyphs needed seven, so only nine letters fit
a move-name window and 607 move names were cut off.
"""

from __future__ import annotations

from lib.cyrillic_font import (
    FONT_OFFSETS,
    GLYPH_SIZE,
    WIDTH_TABLE_SIZE,
    _encode_byte,
    encode_glyph,
)
from lib.gen3_font import NORMAL_GLYPH_WIDTHS, NORMAL_GLYPH_WIDTHS_RU
from lib.pcs_text import RU_CHAR_TO_BYTE, RU_LOWER, RU_UPPER
from lib.ru_glyphs import RU_GLYPHS, RU_WIDTHS
from patches.ru import _small_glyphs as small_art
from patches.ru.translation_credit import CLOSE_BRACKET_GLYPH, LATIN_GLYPHS, OPEN_BRACKET_GLYPH

# The Latin small atlas is followed by the Japanese small atlas before the
# shared Latin width table. 0x1EDF00 is the Japanese atlas, not the Latin one;
# writing Cyrillic glyphs there leaves FONT_SMALL unchanged and produces the
# pixel noise seen in the naming-screen control hint.
SMALL_GLYPH_BASE = 0x1EAF00
SMALL_GLYPH_SIZE = 0x20
SMALL_WIDTH_BASE = 0x1EEF00
SMALL_WIDTH_TABLE_SIZE = 256

# The credits name printer uses the normal face. Its unused extended slots
# can hold the original Latin letters alongside the regular Cyrillic glyphs.
CREDITS_FONT = FONT_OFFSETS[1]
CREDITS_BRACKET_ADVANCE = 7
CREDITS_BRACKET = (
    "######",
    "#....#",
    "#.####",
    "#.#...",
    "#.#...",
    "#.#...",
    "###...",
)

# sFontSmallLatinGlyphWidths from the clean Unbound ROM. It is kept as a
# tuple (rather than read from the input ROM) so applying the patch validates
# the expected source revision before writing anything.
SMALL_LATIN_WIDTHS = (
    5, 5, 5, 5, 5, 5, 5, 5, 5, 4, 5, 4, 4, 5, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 4, 5,
    4, 4, 5, 5, 5, 6, 5, 5, 5, 5, 5, 5, 8, 7, 8, 5,
    5, 5, 5, 5, 8, 8, 7, 5, 5, 5, 5, 5, 5, 5, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5,
    5, 5, 5, 8, 8, 8, 8, 8, 8, 8, 4, 7, 5, 5, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 4,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 8, 8, 8, 8, 5, 5, 5,
    5, 5, 5, 5, 5, 7, 7, 5, 5, 5, 5, 5, 5, 5, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5,
    8, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 4, 5, 5, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 8, 5, 8, 5, 5, 5, 5, 5, 5,
    5, 5, 5, 4, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 4, 5,
    5, 5, 5, 4, 5, 5, 5, 5, 5, 5, 5, 5, 5, 4, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 8,
    7, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5,
)
assert len(SMALL_LATIN_WIDTHS) == SMALL_WIDTH_TABLE_SIZE


def _expected_width_table() -> bytes:
    return bytes(NORMAL_GLYPH_WIDTHS)


def _encode_small_glyph(cell: list[list[int]]) -> bytes:
    """Pack a 16x8 FONT_SMALL cell: per row the right half, then the left."""
    encoded = bytearray()
    for row in cell:
        encoded.append(_encode_byte(row[4:8]))
        encoded.append(_encode_byte(row[0:4]))
    return bytes(encoded)


def _small_letters() -> dict[int, str]:
    """Russian letter byte -> letter, for every slot the normal fonts redraw."""
    letters = {RU_CHAR_TO_BYTE[char]: char for char in RU_UPPER + RU_LOWER}
    assert set(letters) == set(RU_GLYPHS)
    return letters


def _small_glyphs() -> dict[int, bytes]:
    return {
        byte: _encode_small_glyph(small_art.pixels(char))
        for byte, char in _small_letters().items()
    }


def _small_width_table() -> bytes:
    widths = list(SMALL_LATIN_WIDTHS)
    for byte, char in _small_letters().items():
        widths[byte] = small_art.advance(char)
    return bytes(widths)


def _credits_bracket(rows: tuple[str, ...]) -> bytes:
    cell = [[0] * 16 for _ in range(16)]
    ink = [(x, y) for y, row in enumerate(rows, start=3) for x, pixel in enumerate(row) if pixel == "#"]
    for x, y in ink:
        cell[y + 1][x + 1] = 2
    for x, y in ink:
        cell[y][x] = 1
    return encode_glyph(cell)


def _credits_glyphs(rom: bytearray) -> dict[int, tuple[bytes, int]]:
    glyph_base, width_base = CREDITS_FONT
    glyphs = {
        OPEN_BRACKET_GLYPH: (_credits_bracket(CREDITS_BRACKET), CREDITS_BRACKET_ADVANCE),
        CLOSE_BRACKET_GLYPH: (
            _credits_bracket(tuple(row[::-1] for row in reversed(CREDITS_BRACKET))),
            CREDITS_BRACKET_ADVANCE,
        ),
    }
    for byte, glyph in LATIN_GLYPHS.items():
        start = glyph_base + byte * GLYPH_SIZE
        glyphs[glyph] = (bytes(rom[start : start + GLYPH_SIZE]), rom[width_base + byte])
    return glyphs


def apply(context):
    """Write Cyrillic glyphs and widths to every relevant font family."""
    expected_widths = _expected_width_table()
    width_blob = bytes(NORMAL_GLYPH_WIDTHS_RU)
    small_expected_widths = bytes(SMALL_LATIN_WIDTHS)
    small_width_blob = _small_width_table()
    small_glyphs = _small_glyphs()
    credits_glyphs = _credits_glyphs(context.rom)
    for glyph in credits_glyphs:
        glyph_base, width_base = CREDITS_FONT
        start = glyph_base + glyph * GLYPH_SIZE
        if any(context.rom[start : start + GLYPH_SIZE]) or context.rom[width_base + glyph] != 6:
            raise ValueError(f"Russian font patch: credits glyph slot 0x{glyph:X} is occupied")

    writes = 0
    offsets = []
    for glyph_base, width_base in FONT_OFFSETS:
        current_widths = bytes(context.rom[width_base : width_base + WIDTH_TABLE_SIZE])
        if current_widths != expected_widths:
            raise ValueError(
                f"Russian font patch: unexpected width table at 0x{width_base:X} "
                f"(got {current_widths[:16].hex(' ')}, expected "
                f"{expected_widths[:16].hex(' ')})"
            )
        if not context.dry_run:
            for byte, glyph in RU_GLYPHS.items():
                start = glyph_base + byte * GLYPH_SIZE
                context.rom[start : start + GLYPH_SIZE] = glyph
            context.rom[width_base : width_base + WIDTH_TABLE_SIZE] = width_blob
            if (glyph_base, width_base) == CREDITS_FONT:
                for byte, (glyph, advance) in credits_glyphs.items():
                    start = glyph_base + byte * GLYPH_SIZE
                    context.rom[start : start + GLYPH_SIZE] = glyph
                    context.rom[width_base + byte] = advance
        writes += len(RU_GLYPHS) + 1
        offsets.append(f"0x{glyph_base:X}+0x{width_base:X}")

    current_small_widths = bytes(
        context.rom[SMALL_WIDTH_BASE : SMALL_WIDTH_BASE + SMALL_WIDTH_TABLE_SIZE]
    )
    if current_small_widths != small_expected_widths:
        raise ValueError(
            f"Russian small-font patch: unexpected width table at "
            f"0x{SMALL_WIDTH_BASE:X} (got {current_small_widths[:16].hex(' ')}, "
            f"expected {small_expected_widths[:16].hex(' ')})"
        )

    if not context.dry_run:
        for byte, glyph in small_glyphs.items():
            start = SMALL_GLYPH_BASE + byte * SMALL_GLYPH_SIZE
            context.rom[start : start + SMALL_GLYPH_SIZE] = glyph
        context.rom[SMALL_WIDTH_BASE : SMALL_WIDTH_BASE + SMALL_WIDTH_TABLE_SIZE] = small_width_blob

    return {
        "kind": "cyrillic_font",
        "writes": writes + len(small_glyphs) + 1 + 2 * len(credits_glyphs),
        "glyphs": len(RU_GLYPHS),
        "credits_glyphs": len(credits_glyphs),
        "small_glyphs": len(small_glyphs),
        "advances": len(RU_WIDTHS),
        "small_advances": len(small_glyphs),
        "fonts": [f"0x{glyph_base:X}/0x{width_base:X}" for glyph_base, width_base in FONT_OFFSETS],
        "offsets": offsets + [f"0x{SMALL_GLYPH_BASE:X}+0x{SMALL_WIDTH_BASE:X}"],
    }
