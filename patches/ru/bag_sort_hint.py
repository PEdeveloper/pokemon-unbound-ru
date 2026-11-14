"""Redraw the bag's ``START Sort`` hint in Russian.

The bag background (FireRed's ``gBagBg_Gfx``, LZ77 at 0xEF1B68, 62 tiles,
pointer 0x108294) bakes a hint into its top-left box (tilemap 0xEF1DF0,
cells 0-6 of rows 3-4): the START keycap, then ``Sort`` in the 4x7 UI font
with lowercase letters, ink 3 with a drop shadow a on the box colour 1.

``Sort`` becomes ``Сорт.``: a capital С and lowercase о, р, т in the same
font (five-row x-height two rows under the cap line; р drops one row into
the empty line under the word). The START keycap stays. The redrawn cells
are re-tiled in place of the old word's tiles.
"""
from __future__ import annotations

import struct

from lib.gba_lz77 import decompress
from lib.pixel_text import SHADOW_OFFSETS, decode_screen, retile, word_pixels, write_lz_stream
from patches.ru._ui_glyphs import LETTERS

TILES = 0xEF1B68
TILEMAP = 0xEF1DF0
COLUMNS = 32
INK, SHADOW, BACKGROUND = 0x3, 0xA, 0x1
# The box right of the START keycap's shadow, up to the frame column 51.
WORD_BOX = (27, 27, 50, 36)
WORD = "Сорт."
WORD_LEFT, CAP_TOP = 28, 28

# Lowercase glyphs carry two empty rows so that every glyph hangs from the
# cap line.
GLYPHS = {
    "С": LETTERS["С"],
    "о": ("....", "....", ".##.", "#..#", "#..#", "#..#", ".##."),
    "р": ("....", "....", "###.", "#..#", "#..#", "#..#", "###.", "#..."),
    "т": ("...", "...", "###", ".#.", ".#.", ".#.", ".#."),
    ".": (".", ".", ".", ".", ".", ".", "#"),
}


def redraw(pixels):
    """Return a copy of the decoded bag screen with the Russian hint."""
    after = [row[:] for row in pixels]
    x0, y0, x1, y1 = WORD_BOX
    box = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    colours = {pixels[y][x] for x, y in box}
    if not colours <= {INK, SHADOW, BACKGROUND} or sum(pixels[y][x] == INK for x, y in box) < 20:
        raise ValueError(f"bag hint: unexpected box contents {sorted(colours)}")
    ink = {(WORD_LEFT + x, CAP_TOP + y) for x, y in word_pixels(WORD, GLYPHS)}
    for x, y in ink:
        if not (x0 <= x < x1 and y0 <= y < y1):  # leave room for the shadow
            raise ValueError(f"bag hint {WORD} leaves its box at {x},{y}")
    for x, y in box:
        after[y][x] = BACKGROUND
    for x, y in ink:
        for dx, dy in SHADOW_OFFSETS:
            if (x + dx, y + dy) not in ink:
                after[y + dy][x + dx] = SHADOW
    for x, y in ink:
        after[y][x] = INK
    return after


def build(tiles, entries):
    """(new tiles, new entries) for the decoded tile sheet and tilemap."""
    before = decode_screen(tiles, entries, COLUMNS)
    after = redraw(before)
    new_tiles, new_maps = retile(tiles, {"bag": (entries, before, after)}, COLUMNS)
    return new_tiles, new_maps["bag"]


def apply(context):
    rom = context.rom
    tiles, _ = decompress(rom, TILES)
    raw_map, _ = decompress(rom, TILEMAP)
    entries = list(struct.unpack_from(f"<{len(raw_map) // 2}H", raw_map))
    new_tiles, new_entries = build(tiles, entries)
    reports = []
    target, size = write_lz_stream(context, TILES, new_tiles)
    reports.append(f"0x{TILES:X}->0x{target:X} ({size} bytes)")
    if new_entries != entries:
        payload = struct.pack(f"<{len(new_entries)}H", *new_entries)
        target, size = write_lz_stream(context, TILEMAP, payload)
        reports.append(f"0x{TILEMAP:X}->0x{target:X} ({size} bytes)")
    return {
        "kind": "russian_bag_sort_hint",
        "labels": ["START " + WORD],
        "writes": len(reports),
        "blocks": reports,
    }
