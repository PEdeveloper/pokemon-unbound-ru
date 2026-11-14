"""Pixel metrics for the FireRed normal Latin font."""

from __future__ import annotations

from lib.pcs_text import Charmap, fc_arg_count

# sFontNormalLatinGlyphWidths from pret/pokefirered src/text.c. Values are
# glyph advances, including inter-glyph spacing, indexed by encoded byte.
NORMAL_GLYPH_WIDTHS = (
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    8, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 6, 6, 8, 6, 6, 6, 6, 6, 6, 9, 8, 8, 6,
    6, 6, 6, 6, 10, 8, 5, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 8, 8, 8, 8, 8, 8, 4, 6, 8, 5, 5, 6, 6,
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 6, 6, 6, 6, 6, 6, 12, 12, 12, 12, 6, 6, 6,
    6, 6, 6, 6, 8, 8, 8, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    8, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 5, 6, 5,
    6, 6, 6, 3, 3, 6, 6, 8, 5, 9, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 5, 6, 6, 4, 6, 5,
    5, 6, 5, 6, 6, 6, 5, 5, 5, 6, 6, 6, 6, 6, 6, 8,
    5, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6,
)

RUNTIME_BUFFER_WIDTH = 54


def _russian_width_table() -> tuple[int, ...]:
    """NORMAL_GLYPH_WIDTHS with the Russian letter advances overridden."""
    from lib.ru_glyphs import RU_WIDTHS

    table = list(NORMAL_GLYPH_WIDTHS)
    for byte, width in RU_WIDTHS.items():
        table[byte] = width
    return tuple(table)


NORMAL_GLYPH_WIDTHS_RU = _russian_width_table()


def _width_table(cmap: Charmap) -> tuple[int, ...]:
    return NORMAL_GLYPH_WIDTHS_RU if cmap.target_lang == "ru" else NORMAL_GLYPH_WIDTHS


def text_pixel_width(text: str, cmap: Charmap | None = None) -> int:
    """Return the rendered width of one line, ignoring layout/control bytes."""
    cmap = cmap or Charmap("it")
    widths = _width_table(cmap)
    encoded = cmap.encode(text)
    width = 0
    index = 0
    while index < len(encoded):
        byte = encoded[index]
        index += 1
        if byte == 0xFF:
            break
        if byte == 0xFC:
            if index >= len(encoded):
                break
            command = encoded[index]
            index += 1 + fc_arg_count(command)
            continue
        if byte == 0xFD:
            width += RUNTIME_BUFFER_WIDTH
            index += 1
            continue
        if byte in {0xFA, 0xFB, 0xFE}:
            continue
        width += widths[byte]
    return width
