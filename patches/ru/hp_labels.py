"""Redraw the ``HP`` labels as «ОЗ» (очки здоровья, as the Russian text says).

Every copy uses a 4-row pixel font with 2-pixel stems, so «ОЗ» is drawn in
the same 5x4 cells the English letters used:

* battle healthboxes, four LZ77 sheets (0xD1F604, 0xEEF0AC, 0xEEF380,
  0xEEF688): white ink 1 on the dark label 7, two tiles from the label tile;
* the raw healthbox elements at 0xD11BC4 (H on frame 3, H on frame 7, then the
  P tile): ink 1 on the top two rows and 8 on the bottom two;
* the summary HP bar (LZ77 0xE9B4B8): ink 4 with a one-pixel outline f;
* the party menu slot (LZ77 0x8001D0): ink f with a one-pixel outline e on 6.

The З keeps a stepped middle so it still reads as a letter at four rows;
this shape also keeps the 0xD1F604 sheet, which nothing points at, inside
its original 424 bytes.
"""
from __future__ import annotations

from lib.gba_lz77 import decompress
from lib.pixel_text import Canvas, write_lz_stream

O = ("#####", "##.##", "##.##", "#####")
Z = ("####.", "..##.", "...##", "####.")

# Battle healthbox sheets: (offset, label tile). The letters sit in the
# label tile and the next one; the canvas starts one tile earlier.
BATTLE_SHEETS = ((0xD1F604, 19), (0xEEF0AC, 20), (0xEEF380, 19), (0xEEF688, 19))
BATTLE_INK, BATTLE_BACKGROUND = 1, 7
BATTLE_CELLS = ((10, O), (16, Z))
LETTER_TOP = 3

# Raw elements: (offset of the tile, x of the letter, glyph, background).
ELEMENT_TILES = ((0xD11BC4, 2, O, 3), (0xD11BE4, 2, O, 7), (0xD11C04, 0, Z, 7))
ELEMENT_INKS = (1, 1, 8, 8)

SUMMARY_BAR = 0xE9B4B8
SUMMARY_CELLS = ((74, O), (80, Z))
SUMMARY_TOP, SUMMARY_INK, SUMMARY_OUTLINE = 1, 4, 15
SUMMARY_BOX = (73, 0, 87, 6)

PARTY_SHEET = 0x8001D0
PARTY_CELLS = ((26, O), (32, Z))
PARTY_TOP, PARTY_INK, PARTY_OUTLINE, PARTY_BACKGROUND = 54, 15, 14, 6
PARTY_BOX = (25, 53, 38, 59)


def _cells(canvas, cells, top, allowed):
    for left, _glyph in cells:
        for y in range(top, top + 4):
            for x in range(left, left + 5):
                if canvas.get(x, y) not in allowed:
                    raise ValueError(f"HP label: unexpected index {canvas.get(x, y)} at {x},{y}")


def _draw(canvas, cells, top, inks):
    for left, glyph in cells:
        for gy, row in enumerate(glyph):
            for gx, mark in enumerate(row):
                if mark == "#":
                    canvas.set(left + gx, top + gy, inks[gy])


def battle_label(data, label_tile):
    canvas = Canvas(data, 32, label_tile - 1)
    _cells(canvas, BATTLE_CELLS, LETTER_TOP, (BATTLE_INK, BATTLE_BACKGROUND))
    for left, _glyph in BATTLE_CELLS:
        for y in range(LETTER_TOP, LETTER_TOP + 4):
            for x in range(left, left + 5):
                canvas.set(x, y, BATTLE_BACKGROUND)
    _draw(canvas, BATTLE_CELLS, LETTER_TOP, (BATTLE_INK,) * 4)
    return canvas.tobytes()


def element_tile(data, left, glyph, background):
    canvas = Canvas(data, 8)
    for y in range(LETTER_TOP, LETTER_TOP + 4):
        for x in range(left, left + 5):
            if canvas.get(x, y) not in (background, ELEMENT_INKS[y - LETTER_TOP]):
                raise ValueError(f"HP element: unexpected index at {x},{y}")
            canvas.set(x, y, background)
    _draw(canvas, ((left, glyph),), LETTER_TOP, ELEMENT_INKS)
    return canvas.tobytes()


def outlined_label(data, width, box, cells, top, ink, outline, background):
    """Labels whose letters carry a one-pixel outline (no diagonal corners)."""
    canvas = Canvas(data, width)
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        for x in range(x0, x1):
            if canvas.get(x, y) not in (ink, outline, background):
                raise ValueError(f"HP label: unexpected index {canvas.get(x, y)} at {x},{y}")
            canvas.set(x, y, background)
    ink_pixels = {
        (left + gx, top + gy)
        for left, glyph in cells
        for gy, row in enumerate(glyph)
        for gx, mark in enumerate(row)
        if mark == "#"
    }
    for x, y in ink_pixels:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (x + dx, y + dy) not in ink_pixels:
                canvas.set(x + dx, y + dy, outline)
    for x, y in ink_pixels:
        canvas.set(x, y, ink)
    return canvas.tobytes()


def apply(context):
    rom = context.rom
    reports = []
    for offset, label_tile in BATTLE_SHEETS:
        data, _length = decompress(rom, offset)
        target, packed = write_lz_stream(context, offset, battle_label(data, label_tile))
        reports.append(f"0x{offset:X}->0x{target:X} ({packed} bytes)")
    for offset, left, glyph, background in ELEMENT_TILES:
        tile = element_tile(bytes(rom[offset:offset + 32]), left, glyph, background)
        if not context.dry_run:
            rom[offset:offset + 32] = tile
        reports.append(f"0x{offset:X}")
    data, _length = decompress(rom, SUMMARY_BAR)
    new = outlined_label(data, 96, SUMMARY_BOX, SUMMARY_CELLS, SUMMARY_TOP, SUMMARY_INK, SUMMARY_OUTLINE, 0)
    target, packed = write_lz_stream(context, SUMMARY_BAR, new)
    reports.append(f"0x{SUMMARY_BAR:X}->0x{target:X} ({packed} bytes)")
    data, _length = decompress(rom, PARTY_SHEET)
    new = outlined_label(data, 64, PARTY_BOX, PARTY_CELLS, PARTY_TOP, PARTY_INK, PARTY_OUTLINE, PARTY_BACKGROUND)
    target, packed = write_lz_stream(context, PARTY_SHEET, new)
    reports.append(f"0x{PARTY_SHEET:X}->0x{target:X} ({packed} bytes)")
    return {"kind": "russian_hp_labels", "label": "ОЗ", "writes": len(reports), "blocks": reports}
