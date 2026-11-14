"""Redraw the Pokémon Storage System labels in Russian.

The PC buttons share one LZ77 sheet (0xE9C438, 144 tiles, loaded at VRAM
tile 256) and are placed by FireRed's own tilemaps, which Unbound kept:

* ``PkMn DATA`` header (raw 8x4 at 0x3CE6F8, normal and highlighted, and the
  left panel LZ77 map 0x3CE5FC): bold 2-pixel stems filled with a vertical
  gradient (rows 1-3 light e, 4-5 a, 6 dark 5) inside a one-pixel outline 3;
* ``CLOSE BOX`` (raw 9x4 at 0x3CE778): selected, light ink e with a drop
  shadow 9 on 8; unselected, dark ink 9 on 8;
* ``CANCEL`` and the ``PARTY POKéMON`` tab (party menu LZ77 map 0xE9CAEC):
  ink 8 with a drop shadow 7, on 6 and on e.

Words are redrawn on the decoded maps, centred on the English lettering,
and the changed cells are re-tiled across every PC map of the sheet.
"""
from __future__ import annotations

import struct

from lib.gba_lz77 import decompress
from lib.pixel_text import decode_screen, retile, word_pixels, word_width, write_lz_stream
from patches.ru._ui_glyphs import ICON_GLYPHS

SHEET = 0xE9C438
TILE_BASE = 256
# name -> (offset, compressed, columns, rows of a raw map)
MAPS = {
    "left_panel": (0x3CE5FC, True, 32, None),
    "pkmn_data": (0x3CE6F8, False, 8, 4),
    "close_box": (0x3CE778, False, 9, 4),
    "party_menu": (0xE9CAEC, True, 12, None),
    "slot_filled": (0x3CE7C0, False, 3, 4),
    "slot_empty": (0x3CE7D8, False, 3, 4),
}

# Bold header font: 2-pixel stems, six rows.
BOLD = {
    "Д": (".####.", ".##.##", ".##.##", ".##.##", "######", "##..##"),
    "А": ("..#..", ".###.", "##.##", "#####", "##.##", "##.##"),
    "Н": ("##.##", "##.##", "#####", "##.##", "##.##", "##.##"),
    "Ы": ("##....##", "##....##", "####..##", "##.##.##", "##.##.##", "####..##"),
    "Е": ("#####", "##...", "####.", "##...", "##...", "#####"),
}
GRADIENT = (0xE, 0xE, 0xE, 0xA, 0xA, 0x5)
HEADER_WORD = "ДАННЫЕ"
HEADER_TOP = 6
HEADER_OUTLINE, HEADER_BACKGROUND = 3, 2

# (map, (x0, y0, x1, y1) inclusive box, ink, shadow, background, Russian)
THIN_LABELS = (
    ("close_box", (5, 5, 66, 12), 0xE, 0x9, 0x8, "ЗАКРЫТЬ"),
    ("close_box", (5, 21, 66, 27), 0x9, None, 0x8, "ЗАКРЫТЬ"),
    ("party_menu", (57, 140, 87, 147), 0x8, 0x7, 0x6, "ОТМЕНА"),
    ("party_menu", (5, 163, 66, 172), 0x8, 0x7, 0xE, "КОМАНДА"),
)
# map -> boxes of the bold header (x0, y0, x1, y1 inclusive)
HEADERS = {"pkmn_data": ((6, 4, 58, 13), (6, 20, 58, 29)), "left_panel": ((14, 4, 66, 13),)}


def _thin(pixels, box, ink, shadow, background, word):
    x0, y0, x1, y1 = box
    marks = {ink} if shadow is None else {ink, shadow}
    lettering = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if pixels[y][x] in marks]
    if len(lettering) < 10:
        raise ValueError(f"PC label {word}: no English lettering found")
    left_ink = min(x for x, y in lettering if pixels[y][x] == ink)
    right_ink = max(x for x, y in lettering if pixels[y][x] == ink)
    top_ink = min(y for x, y in lettering if pixels[y][x] == ink)
    for x, y in lettering:
        pixels[y][x] = background
    width = word_width(word, ICON_GLYPHS)
    left = (left_ink + right_ink + 1 - width) // 2
    ink_pixels = {(left + x, top_ink + y) for x, y in word_pixels(word, ICON_GLYPHS)}
    for x, y in ink_pixels:
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            raise ValueError(f"PC label {word} leaves its button at {x},{y}")
    if shadow is not None:
        for x, y in ink_pixels:
            for dx, dy in ((1, 0), (0, 1), (1, 1)):
                if (x + dx, y + dy) not in ink_pixels:
                    pixels[y + dy][x + dx] = shadow
    for x, y in ink_pixels:
        pixels[y][x] = ink


def _header(pixels, box):
    x0, y0, x1, y1 = box
    old = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if pixels[y][x] != HEADER_BACKGROUND]
    if len(old) < 50:
        raise ValueError("PC header: no English lettering found")
    for x, y in old:
        pixels[y][x] = HEADER_BACKGROUND
    width = word_width(HEADER_WORD, BOLD)
    left = (x0 + x1 + 1 - width) // 2
    ink = {(left + x, HEADER_TOP + (y0 - 4) + y): y for x, y in word_pixels(HEADER_WORD, BOLD)}
    for (x, y) in ink:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (x + dx, y + dy) not in ink:
                    pixels[y + dy][x + dx] = HEADER_OUTLINE
    for (x, y), row in ink.items():
        pixels[y][x] = GRADIENT[row]


def build(sheet, maps):
    """(new sheet, {name: new entries}) for the decoded sheet and maps."""
    screens = {}
    for name, entries in maps.items():
        columns = MAPS[name][2]
        before = decode_screen(sheet, entries, columns, TILE_BASE)
        after = [row[:] for row in before]
        for box in HEADERS.get(name, ()):
            _header(after, box)
        for label_map, box, ink, shadow, background, word in THIN_LABELS:
            if label_map == name:
                _thin(after, box, ink, shadow, background, word)
        screens[name] = (entries, before, after, columns)
    return retile(sheet, screens, tile_base=TILE_BASE)


def _read_map(rom, name):
    offset, compressed, columns, rows = MAPS[name]
    data = decompress(rom, offset)[0] if compressed else bytes(rom[offset:offset + columns * rows * 2])
    return list(struct.unpack_from(f"<{len(data) // 2}H", data))


def apply(context):
    rom = context.rom
    sheet, _ = decompress(rom, SHEET)
    maps = {name: _read_map(rom, name) for name in MAPS}
    new_sheet, new_maps = build(sheet, maps)
    reports = []
    target, size = write_lz_stream(context, SHEET, new_sheet)
    reports.append(f"0x{SHEET:X}->0x{target:X} ({size} bytes)")
    for name, (offset, compressed, _columns, _rows) in MAPS.items():
        if new_maps[name] == maps[name]:
            continue
        payload = struct.pack(f"<{len(new_maps[name])}H", *new_maps[name])
        if compressed:
            target, size = write_lz_stream(context, offset, payload)
            reports.append(f"0x{offset:X}->0x{target:X} ({size} bytes)")
        else:
            if not context.dry_run:
                rom[offset:offset + len(payload)] = payload
            reports.append(f"0x{offset:X}")
    return {
        "kind": "russian_pc_labels",
        "labels": [HEADER_WORD] + [label[-1] for label in THIN_LABELS],
        "writes": len(reports),
        "blocks": reports,
    }
