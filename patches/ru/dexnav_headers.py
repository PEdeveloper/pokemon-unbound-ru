"""Redraw the DexNav panel headers in Russian.

The DexNav screen (LZ77 tiles 0xB14FA0, pointer 0x9D6B08; tilemap 0xB15438,
pointer 0x9D6B10) has four flat header bars on its right-hand panel:
``SEARCH LEVEL``, ``METHOD``, ``HIDDEN ABILITY`` and ``HELD ITEMS``, in the
4x7 UI capitals (with a five-column M and T), ink 9 on the bar colour 7,
left-aligned one pixel inside the bar.

They become УР. ПОИСКА, МЕТОД, СКР. СПОСОБН. and ПРЕДМЕТЫ. The words are
redrawn on the decoded screen and the changed cells re-tiled; the tile count
stays 134.
"""
from __future__ import annotations

import struct

from lib.gba_lz77 import decompress
from lib.pixel_text import decode_screen, retile, word_pixels, write_lz_stream
from patches.ru._ui_glyphs import LABEL_GLYPHS

TILES = 0xB14FA0
TILEMAP = 0xB15438
COLUMNS = 32
INK, BAR = 0x9, 0x7
BAR_LEFT, BAR_RIGHT = 161, 236
TEXT_LEFT = 162
# (top row of the bar, English, Russian); letters sit on rows top+1..top+7
HEADERS = (
    (50, "SEARCH LEVEL", "УР. ПОИСКА"),
    (74, "METHOD", "МЕТОД"),
    (98, "HIDDEN ABILITY", "СКР. СПОСОБН."),
    (122, "HELD ITEMS", "ПРЕДМЕТЫ"),
)
GLYPHS = {
    **LABEL_GLYPHS,
    "М": ("#...#", "#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#"),
    " ": ("..",) * 7,  # a four-pixel gap, which reads better after a full stop
}


def redraw(pixels):
    """Return a copy of the decoded DexNav screen with the Russian headers."""
    after = [row[:] for row in pixels]
    for top, english, word in HEADERS:
        box = [(x, y) for y in range(top, top + 9) for x in range(BAR_LEFT, BAR_RIGHT + 1)]
        colours = {pixels[y][x] for x, y in box}
        if colours != {INK, BAR}:
            raise ValueError(f"DexNav header {english}: unexpected bar colours {sorted(colours)}")
        ink = {(TEXT_LEFT + x, top + 1 + y) for x, y in word_pixels(word, GLYPHS)}
        if max(x for x, _y in ink) >= BAR_RIGHT or max(y for _x, y in ink) > top + 7:
            raise ValueError(f"DexNav header {word} does not fit its bar")
        for x, y in box:
            after[y][x] = INK if (x, y) in ink else BAR
    return after


def build(tiles, entries):
    """(new tiles, new entries) for the decoded tile sheet and tilemap."""
    before = decode_screen(tiles, entries, COLUMNS)
    after = redraw(before)
    new_tiles, new_maps = retile(tiles, {"dexnav": (entries, before, after)}, COLUMNS)
    return new_tiles, new_maps["dexnav"]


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
        "kind": "russian_dexnav_headers",
        "labels": [word for _top, _english, word in HEADERS],
        "writes": len(reports),
        "blocks": reports,
    }
