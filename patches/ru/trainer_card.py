"""Redraw the trainer card titles in Russian.

Both card sides are LZ77 backgrounds whose title is baked into the art
between two Poké Ball icons (palette 0x1FDAA2C):

* front (tiles 0x1FDA2BC, map 0x1FDA820): ``TRAINER CARD`` in a bold
  ten-row font, white ink 9 with a shadow 6 one pixel down-right, light
  corners 1 (on the purple only) and darker corners a. The word crosses
  the edges of the big grey Poké Ball shapes, so the background under the
  old letters is rebuilt from the nearest visible background pixel;
* back (tiles 0x1FDAA4C, map 0x1FDB2AC): ``LEAGUE BADGES`` in a bold nine-row
  font with one-pixel bars, flat white on purple.

They become КАРТА ТРЕНЕРА and ЗНАЧКИ ЛИГИ, centred where the English words
were; the icons stay. Changed cells are re-tiled within each side's sheet.
The front sheet has no spare tile, and the English title reused two tiles
that the Russian one cannot, so two background cells on the edge of a grey
circle take the tile they differ from by one pixel.
"""
from __future__ import annotations

import struct
from collections import deque

from lib.gba_lz77 import decompress
from lib.pixel_text import decode_screen, retile, word_pixels, word_width, write_lz_stream

INK, SHADOW, LIGHT_CORNER, DARK_CORNER = 0x9, 0x6, 0x1, 0xA
PURPLE, GREY = 0x4, 0x8

# Front: "o" light corner (drawn on purple only), "+" dark corner; both of
# the corner kinds and the ink cast the shadow down-right.
FRONT_GLYPHS = {
    "К": ("##..##", "##..##", "##.##.", "##.##.", "####..", "####..", "##.##.", "##.##.", "##..##", "##..##"),
    "А": (".o##o.", "o####+", "##..##", "##..##", "##..##", "######", "######", "##..##", "##..##", "##..##"),
    "Р": ("####o.", "#####+", "##..##", "##..##", "##..##", "#####.", "#####+", "##....", "##....", "##...."),
    "Т": ("######", "######") + ("..##..",) * 8,
    "Е": ("######", "######", "##....", "##....", "######", "######", "##....", "##....", "######", "######"),
    "Н": ("##..##",) * 4 + ("######",) * 2 + ("##..##",) * 4,
    " ": ("...",) * 10,
}
BACK_GLYPHS = {
    "З": (".####.", "##..##", "....##", "....##", "..###.", "....##", "....##", "##..##", ".####."),
    "Н": ("##..##",) * 4 + ("######",) + ("##..##",) * 4,
    "А": (".####.", "##..##", "##..##", "##..##", "######", "##..##", "##..##", "##..##", "##..##"),
    "Ч": ("##..##",) * 4 + (".#####",) + ("....##",) * 4,
    "К": ("##..##", "##..##", "##.##.", "####..", "###...", "####..", "##.##.", "##..##", "##..##"),
    "И": ("##..##", "##..##", "##..##", "##.###", "######", "###.##", "##..##", "##..##", "##..##"),
    "Л": ("..#####",) + (".##..##",) * 7 + ("##...##",),
    "Г": ("#####",) + ("##...",) * 8,
    " ": (".",) * 9,
}

# name -> tiles, map, (x0, y0, x1, y1) box holding the English word and its
# shadow, (first, last) columns the English letters spanned, top row, word
SIDES = {
    "front": (0x1FDA2BC, 0x1FDA820, (20, 7, 110, 19), (22, 108), 8, "КАРТА ТРЕНЕРА"),
    "back": (0x1FDAA4C, 0x1FDB2AC, (21, 7, 100, 15), (21, 100), 7, "ЗНАЧКИ ЛИГИ"),
}
LETTERING = {INK, SHADOW, LIGHT_CORNER, DARK_CORNER}
# side -> (cell x, cell y, tile it shows, near-identical tile it takes)
TILE_MERGES = {"front": ((0, 16, 124, 9), (9, 16, 130, 50))}


def _rebuild_background(pixels, box):
    """Give every lettering pixel in ``box`` its nearest visible background."""
    x0, y0, x1, y1 = box
    inside = {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)}
    queue = deque(point for point in inside if pixels[point[1]][point[0]] not in LETTERING)
    hidden = {point for point in inside if pixels[point[1]][point[0]] in LETTERING}
    while queue and hidden:
        x, y = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            point = (x + dx, y + dy)
            if point in hidden:
                hidden.discard(point)
                pixels[point[1]][point[0]] = pixels[y][x]
                queue.append(point)
    if hidden:
        raise ValueError("trainer card: lettering with no background around it")


def _draw_front(pixels, left, top, word):
    ink = {(left + x, top + y) for x, y in word_pixels(word, FRONT_GLYPHS)}
    light = {(left + x, top + y) for x, y in word_pixels(word, FRONT_GLYPHS, mark="o")}
    dark = {(left + x, top + y) for x, y in word_pixels(word, FRONT_GLYPHS, mark="+")}
    for x, y in ink | light | dark:
        if (x + 1, y + 1) not in ink | light | dark:
            pixels[y + 1][x + 1] = SHADOW
    for x, y in light:
        if pixels[y][x] == PURPLE:
            pixels[y][x] = LIGHT_CORNER
    for x, y in dark:
        pixels[y][x] = DARK_CORNER
    for x, y in ink:
        pixels[y][x] = INK


def _draw_back(pixels, left, top, word):
    for x, y in word_pixels(word, BACK_GLYPHS):
        pixels[top + y][left + x] = INK


def redraw(name, pixels):
    """Return a copy of a decoded card side with its Russian title."""
    _tiles, _map, box, (first, last), top, word = SIDES[name]
    glyphs = FRONT_GLYPHS if name == "front" else BACK_GLYPHS
    x0, y0, x1, y1 = box
    colours = {pixels[y][x] for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)}
    allowed = LETTERING | {PURPLE, GREY} if name == "front" else {INK, PURPLE}
    if not colours <= allowed or INK not in colours:
        raise ValueError(f"trainer card {name}: unexpected title colours {sorted(colours)}")
    width = word_width(word, glyphs)
    left = first + (last - first + 1 - width) // 2
    shadow = 1 if name == "front" else 0
    if left < first or left + width + shadow > x1 + 1 or top + len(glyphs[word[0]]) + shadow > y1 + 1:
        raise ValueError(f"trainer card {name}: {word} does not fit")
    after = [row[:] for row in pixels]
    if name == "front":
        _rebuild_background(after, box)
        _draw_front(after, left, top, word)
    else:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                after[y][x] = PURPLE
        _draw_back(after, left, top, word)
    return after


def _merge_tile(pixels, tiles, entries, merge):
    """Paint the near-identical tile into a background cell (one pixel changes)."""
    cx, cy, shown, taken = merge
    if entries[cy * 32 + cx] != shown:  # plain entry: no flip, palette 0
        raise ValueError(f"trainer card: cell {cx},{cy} does not show tile {shown}")
    changed = 0
    for y in range(8):
        for x in range(8):
            byte = tiles[taken * 32 + y * 4 + x // 2]
            value = byte >> 4 if x & 1 else byte & 0x0F
            changed += pixels[cy * 8 + y][cx * 8 + x] != value
            pixels[cy * 8 + y][cx * 8 + x] = value
    if changed != 1:
        raise ValueError(f"trainer card: tile {taken} differs from cell {cx},{cy} by {changed} pixels")


def build(name, tiles, entries):
    """(new tiles, new entries) of one card side."""
    before = decode_screen(tiles, entries)
    after = redraw(name, before)
    for merge in TILE_MERGES.get(name, ()):
        _merge_tile(after, tiles, entries, merge)
    new_tiles, new_maps = retile(tiles, {name: (entries, before, after)})
    return new_tiles, new_maps[name]


def apply(context):
    rom = context.rom
    reports = []
    for name, (tiles_at, map_at, *_rest) in SIDES.items():
        tiles, _ = decompress(rom, tiles_at)
        raw_map, _ = decompress(rom, map_at)
        entries = list(struct.unpack_from(f"<{len(raw_map) // 2}H", raw_map))
        new_tiles, new_entries = build(name, tiles, entries)
        target, size = write_lz_stream(context, tiles_at, new_tiles)
        reports.append(f"0x{tiles_at:X}->0x{target:X} ({size} bytes)")
        if new_entries != entries:
            payload = struct.pack(f"<{len(entries)}H", *new_entries)
            target, size = write_lz_stream(context, map_at, payload)
            reports.append(f"0x{map_at:X}->0x{target:X} ({size} bytes)")
    return {
        "kind": "russian_trainer_card",
        "labels": [side[-1] for side in SIDES.values()],
        "writes": len(reports),
        "blocks": reports,
    }
