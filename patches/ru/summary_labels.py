"""Redraw the Pokémon summary screen labels in Russian.

The labels of the summary pages are grey pills (index 7) lettered in the 4x7
picture font in light grey (index 1). They live in the summary tileset (LZ77
0xE9A460, 512 tiles, the whole VRAM character block) and are placed by the
page tilemaps (LZ77 0xE9B598 info page, 0xE9B750 skills page, 0xE9BA30 move
details, plus 0xE9B950 and 0xE9BBCC that show none of them). POWER and
ACCURACY are assembled from scattered tiles, so the words are redrawn on the
decoded pages and only the changed cells are re-tiled: each takes a tile with
the same pixels or one that no unchanged cell of any page still uses.

Every word is centred in its pill like the English one, and every ink pixel
must land on the pill body.
"""
from __future__ import annotations

import struct

from lib.gba_lz77 import decompress
from lib.pixel_text import decode_screen, retile, word_pixels, word_width, write_lz_stream
from patches.ru._ui_glyphs import LABEL_GLYPHS

TILES = 0xE9A460
MAPS = (0xE9B598, 0xE9B750, 0xE9B950, 0xE9BA30, 0xE9BBCC)
INK, BODY = 1, 7

# map -> ((pill box x0, y0, x1, y1 inclusive), English, Russian)
LABELS = {
    0xE9B598: (
        ((9, 26, 39, 34), "No", "№"),
        ((9, 38, 39, 46), "NAME", "ИМЯ"),
        ((9, 50, 39, 58), "TYPE", "ТИП"),
        ((9, 62, 39, 70), "OT", "ВЛАД"),
        ((9, 74, 39, 82), "IDNo", "ID№"),
        ((9, 86, 39, 94), "ITEM", "ПРЕДМ"),
    ),
    0xE9B750: (
        ((40, 18, 55, 26), "HP", "ОЗ"),
        ((10, 38, 52, 46), "ATTACK", "АТАКА"),
        ((10, 50, 52, 58), "DEFENSE", "ЗАЩИТА"),
        ((10, 62, 52, 70), "SP.ATK", "СП.АТК"),
        ((10, 74, 52, 82), "SP.DEF", "СП.ЗАЩ"),
        ((10, 86, 52, 94), "SPEED", "СКОР."),
        ((10, 98, 52, 106), "EXP.", "ОПЫТ"),
    ),
    0xE9BA30: (
        ((131, 62, 172, 70), "POWER", "СИЛА"),
        ((131, 74, 172, 82), "ACCURACY", "ТОЧН."),
    ),
}


BODY_ROWS = range(2, 7)  # rows of the pill body inside the 9-row box


def _background(pixels, y, x0, x1):
    values = [pixels[y][x] for x in range(x0, x1 + 1) if pixels[y][x] not in (INK, BODY)]
    if values:
        return max(set(values), key=values.count)
    return pixels[y][x0 - 1]


def relabel(pixels, labels):
    """Erase the English words and draw the Russian ones on a decoded page.

    Letters stand one row above and below the pill body; there the source
    wraps them in a one-pixel outline of the body colour. The old word's
    protrusions go back to the row background, the new word gets its own.
    """
    after = [row[:] for row in pixels]
    for (x0, y0, x1, y1), english, word in labels:
        if sum(pixels[y][x] == INK for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)) < 6:
            raise ValueError(f"summary label {english}: no lettering in its pill")
        for y in range(y0, y1 + 1):
            in_body = (y - y0) in BODY_ROWS
            background = None if in_body else _background(pixels, y, x0, x1)
            for x in range(x0, x1 + 1):
                if pixels[y][x] in (INK, BODY):
                    after[y][x] = BODY if in_body else background
        width = word_width(word, LABEL_GLYPHS)
        left = (x0 + x1 + 1 - width) // 2
        ink = {(left + dx, y0 + 1 + dy) for dx, dy in word_pixels(word, LABEL_GLYPHS)}
        for x, y in ink:
            if (y - y0) in BODY_ROWS and pixels[y][x] not in (INK, BODY):
                raise ValueError(f"summary label {word} leaves its pill at {x},{y}")
        for x, y in ink:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (x + dx, y + dy) not in ink and after[y + dy][x + dx] != BODY:
                        after[y + dy][x + dx] = BODY
        for x, y in ink:
            after[y][x] = INK
    return after


def build(tiles, maps):
    """(new tiles, {map: new entries}) for the decoded tileset and maps."""
    screens = {}
    for offset, entries in maps.items():
        before = decode_screen(tiles, entries)
        after = relabel(before, LABELS.get(offset, ()))
        screens[offset] = (entries, before, after)
    return retile(tiles, screens)


def apply(context):
    rom = context.rom
    tiles, _ = decompress(rom, TILES)
    maps = {}
    for offset in MAPS:
        data, _ = decompress(rom, offset)
        maps[offset] = list(struct.unpack_from(f"<{len(data) // 2}H", data))
    new_tiles, new_maps = build(tiles, maps)
    reports = []
    target, size = write_lz_stream(context, TILES, new_tiles)
    reports.append(f"0x{TILES:X}->0x{target:X} ({size} bytes)")
    for offset in MAPS:
        if new_maps[offset] == maps[offset]:
            continue
        payload = struct.pack(f"<{len(new_maps[offset])}H", *new_maps[offset])
        target, size = write_lz_stream(context, offset, payload)
        reports.append(f"0x{offset:X}->0x{target:X} ({size} bytes)")
    return {
        "kind": "russian_summary_labels",
        "labels": [word for labels in LABELS.values() for _box, _english, word in labels],
        "writes": len(reports),
        "blocks": reports,
    }
