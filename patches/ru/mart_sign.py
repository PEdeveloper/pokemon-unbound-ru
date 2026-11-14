"""Redraw the Poké Mart sign in Russian.

The building sign spells ``MART`` in two tiles (a 16x8 window) of three
overworld tilesets: 0x7559B8 and 0xB89D5C (tiles 225-226) and 0xCF91A0
(tiles 413-414). The letters are 3x5 with a vertical ink gradient; the
first two tilesets add anti-aliased top corners and a hand-drawn shadow
(index 2) that fills the ground between the strokes, the third draws them
flat on index 2.

Cyrillic М, А and Т look like the Latin letters, so the sign becomes МАРТ by
turning the R into Р: the bowl closes one row higher and the leg goes. Every
pixel of the R is checked before the four changed pixels are written; the
other letters keep their hand-drawn pixels.
"""
from __future__ import annotations

from lib.gba_lz77 import decompress
from lib.pixel_text import Canvas, write_lz_stream

R = ("##+", "#.#", "#.#", "##.", "#.#")
ER = ("##+", "#.#", "##.", "#..", "#..")  # Р; "+" is the top-right corner, unchanged
R_LEFT, TEXT_TOP = 9, 2
GROUND = 0x2  # between the strokes, below the top row, in both styles
WINDOW_WIDTH = 16

SHADED_INK = {2: 0xB, 3: 0xC, 4: 0xD, 5: 0xE, 6: 0xE}
FLAT_INK = {2: 0xE, 3: 0xC, 4: 0xC, 5: 0xC, 6: 0xE}
# (tileset, first tile of the 16x8 window, ink colour per row)
SIGNS = ((0x7559B8, 225, SHADED_INK), (0xB89D5C, 225, SHADED_INK), (0xCF91A0, 413, FLAT_INK))


def redraw(data, first_tile, ink):
    """Return the tileset bytes with the sign reading МАРТ."""
    canvas = Canvas(data, WINDOW_WIDTH, first_tile)
    changes = []
    for gy, (old_row, new_row) in enumerate(zip(R, ER)):
        y = TEXT_TOP + gy
        for gx, (old, new) in enumerate(zip(old_row, new_row)):
            if old == "+" or (old == "." and gy == 0):
                continue
            x = R_LEFT + gx
            expected = ink[y] if old == "#" else GROUND
            if canvas.get(x, y) != expected:
                raise ValueError(f"Mart sign at tile {first_tile}: no R stroke at {x},{y}")
            if new != old:
                changes.append((x, y, ink[y] if new == "#" else GROUND))
    for x, y, colour in changes:
        canvas.set(x, y, colour)
    return canvas.tobytes()


def apply(context):
    rom = context.rom
    reports = []
    for offset, first_tile, ink in SIGNS:
        data, _ = decompress(rom, offset)
        target, size = write_lz_stream(context, offset, redraw(data, first_tile, ink))
        reports.append(f"0x{offset:X}->0x{target:X} ({size} bytes)")
    return {"kind": "russian_mart_sign", "labels": ["МАРТ"], "writes": len(reports), "blocks": reports}
