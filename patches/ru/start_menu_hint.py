"""Redraw the start-menu hint ``SELECT Move`` as ``SELECT Сдвиг``.

The hint is not text: tiles 9-14 of the LZ77 tileset at 0xB1BBE0 (bottom bar
of Unbound's start menu, decompressed straight to VRAM through the pointer at
0xA0C210) hold a 48x8 picture. The SELECT button stays; the word to its right
is redrawn in the same style: white strokes (index 14) with a dark shadow
(index 15) one pixel right, down and down-right, over the bar's stripes.
"""
from __future__ import annotations

import hashlib
import struct

from lib.gba_lz77 import compress, decompress

STREAM_OFFSET = 0xB1BBE0
# The bar tilemap stream starts right after this tileset.
STREAM_SLOT = 0xB1BCE8 - STREAM_OFFSET
POINTER_SLOT = 0xA0C210
SOURCE_SHA1 = "6c12dec5f2b4180e041f44a07023295514e44f74"
GBA_ROM = 0x08000000

TILE_BYTES = 32
FIRST_TILE = 9
STRIP_TILES = 6
STRIP_WIDTH = STRIP_TILES * 8
# Columns 0-24 hold the SELECT button and its shadow.
WORD_LEFT = 25
WHITE = 14
SHADOW = 15
# Bar stripe colour of each pixel row (tile 8 of the same set).
STRIPES = (1, 1, 2, 2, 3, 3, 4, 4)
WORD = "Сдвиг"

# Capitals use rows 0-6, lowercase letters rows 2-6, like the source "Move".
GLYPHS = {
    "С": (".###", "#...", "#...", "#...", "#...", "#...", ".###"),
    "д": ("....", "....", ".###", ".#.#", ".#.#", "####", "#..#"),
    "в": ("...", "...", "##.", "#.#", "##.", "#.#", "##."),
    "и": ("....", "....", "#..#", "#..#", "#.##", "##.#", "#..#"),
    "г": ("...", "...", "###", "#..", "#..", "#..", "#.."),
}


def _get(tiles, x, y):
    tile = FIRST_TILE + x // 8
    byte = tiles[tile * TILE_BYTES + y * 4 + (x % 8) // 2]
    return byte >> 4 if x & 1 else byte & 0x0F


def _set(tiles, x, y, value):
    index = (FIRST_TILE + x // 8) * TILE_BYTES + y * 4 + (x % 8) // 2
    if x & 1:
        tiles[index] = (tiles[index] & 0x0F) | (value << 4)
    else:
        tiles[index] = (tiles[index] & 0xF0) | value


def build_hint_tiles(source):
    tiles = bytearray(source)
    for y in range(8):
        for x in range(WORD_LEFT, STRIP_WIDTH):
            if _get(tiles, x, y) not in (STRIPES[y], WHITE, SHADOW):
                raise ValueError(f"start-menu hint has unexpected pixel at {x},{y}")
            _set(tiles, x, y, STRIPES[y])

    white = set()
    x = WORD_LEFT
    for char in WORD:
        glyph = GLYPHS[char]
        for y, line in enumerate(glyph):
            for gx, mark in enumerate(line):
                if mark == "#":
                    white.add((x + gx, y))
        x += len(glyph[0]) + 1
    # ``x - 1`` is the shadow column of the last letter.
    if x > STRIP_WIDTH:
        raise ValueError(f"{WORD!r} is wider than the hint strip")
    shadow = {
        (px + dx, py + dy)
        for px, py in white
        for dx, dy in ((1, 0), (0, 1), (1, 1))
    } - white
    for px, py in white:
        _set(tiles, px, py, WHITE)
    for px, py in shadow:
        if px < STRIP_WIDTH and py < 8:
            _set(tiles, px, py, SHADOW)
    return bytes(tiles)


def apply(context):
    rom = context.rom
    pointer = struct.unpack_from("<I", rom, POINTER_SLOT)[0]
    if pointer != GBA_ROM + STREAM_OFFSET:
        raise ValueError(f"start-menu hint pointer is 0x{pointer:08X}")
    source, _length = decompress(rom, STREAM_OFFSET)
    if hashlib.sha1(source).hexdigest() != SOURCE_SHA1:
        raise ValueError("start-menu hint tiles differ from the supported ROM")

    packed = compress(build_hint_tiles(source))
    if len(packed) <= STREAM_SLOT:
        target = STREAM_OFFSET
    else:
        target = context.allocate_near(len(packed), STREAM_OFFSET, alignment=4,
                                       max_distance=0x2000000)
        if target is None:
            raise ValueError("no free space for the start-menu hint tiles")
    if not context.dry_run:
        context.rom[target:target + len(packed)] = packed
        if target == STREAM_OFFSET:
            context.rom[target + len(packed):target + STREAM_SLOT] = (
                b"\x00" * (STREAM_SLOT - len(packed))
            )
        context.rom[POINTER_SLOT:POINTER_SLOT + 4] = struct.pack("<I", GBA_ROM + target)
    return {
        "kind": "russian_start_menu_hint",
        "word": WORD,
        "writes": 1,
        "offset": f"0x{target:X}",
        "bytes": len(packed),
        "pointer_slot": f"0x{POINTER_SLOT:X}",
    }
