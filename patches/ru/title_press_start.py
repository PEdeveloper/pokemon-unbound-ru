"""Redraw the title-screen prompt as «НАЖМИТЕ START».

Unbound bakes ``PRESS START`` into the 8bpp BG1 picture that its title task
loads once the logo animation ends (LZ77 tiles at 0x1FD4854, LZ77 tilemap at
0x1FD6514; both title routines keep the two pointers in their literal pools).
The prompt is drawn with a 5-row pixel font: two white rows (palette index
163) over three grey rows (164), on the silhouette black (31).

The longer Russian prompt does not fit between the silhouette edges on the
original rows 149-153, so it is drawn three rows lower, where the silhouette
is wider. Only the cells around the prompt are re-tiled; BG1 owns VRAM char
blocks 1-2, so the tile count must stay below BG3's char block.
"""
from __future__ import annotations

import hashlib
import struct

from lib.gba_lz77 import compress, decompress

TILES_OFFSET = 0x1FD4854
TILES_CLEN = 7360
MAP_OFFSET = 0x1FD6514
MAP_CLEN = 1160
TILE_POINTER_SLOTS = (0x1ED7C7C, 0x1ED7EC0)
MAP_POINTER_SLOTS = (0x1ED7C84, 0x1ED7EC8)
SOURCE_TILES_SHA1 = "0bd3f27da2ebad438a0629cf5c7d5a5fcd4efce2"
SOURCE_MAP_SHA1 = "1a248fc21d1c0e5fe5c769cfb4c03692685dc6b0"
GBA_ROM = 0x08000000

MAP_COLUMNS = 32
MAP_ROWS = 20
TILE_BYTES = 64
# BG1 tiles start at 0x06004000; BG3's tiles start at char block 3.
MAX_TILES = (0xC000 - 0x4000) // TILE_BYTES

SILHOUETTE = 31
WHITE = 163
GREY = 164
WHITE_ROWS = 2

# Bounding box (x0, y0, x1, y1; exclusive ends) of the original prompt.
SOURCE_BOX = (76, 149, 163, 154)
TEXT = "НАЖМИТЕ START"
TEXT_TOP = 152
TEXT_CENTER_X = 119
WORD_GAP = 8

# Glyph masks of the original prompt font, plus Cyrillic letters drawn in
# the same 2-pixel-stem style.
GLYPHS = {
    "S": ("#######", "##.....", "#######", ".....##", "#######"),
    "T": ("########", "...##...", "...##...", "...##...", "...##..."),
    "A": ("...##...", "..####..", ".##..##.", "##....##", "#####..#"),
    "R": ("######.", "##...##", "##...##", "##.###.", "##..###"),
    "Н": ("##...##", "##...##", "#######", "##...##", "##...##"),
    "Ж": ("##..#..##", ".##.#.##.", "..#####..", ".##.#.##.", "##..#..##"),
    "М": ("##....##", "###..###", "##.##.##", "##....##", "##....##"),
    "И": ("##...##", "##..###", "##.#.##", "###..##", "##...##"),
    "Е": ("#######", "##.....", "######.", "##.....", "#######"),
}
GLYPHS["А"] = GLYPHS["A"]
GLYPHS["Т"] = GLYPHS["T"]
# The source kerns T-A and A-R without a gap; keep that look for START.
TIGHT_PAIRS = {("T", "A"), ("A", "R")}


def layout(text=TEXT):
    """Return [(x_offset, glyph)] and the total width of ``text``."""
    placed = []
    x = 0
    previous = None
    for char in text:
        if char == " ":
            x += WORD_GAP - 1
            previous = None
            continue
        glyph = GLYPHS[char]
        if previous is not None and (previous, char) not in TIGHT_PAIRS:
            x += 1
        placed.append((x, glyph))
        x += len(glyph[0])
        previous = char
    return placed, x


def _decode(tiles, tilemap):
    pixels = [[0] * (MAP_COLUMNS * 8) for _ in range(MAP_ROWS * 8)]
    for cell in range(MAP_COLUMNS * MAP_ROWS):
        entry = struct.unpack_from("<H", tilemap, cell * 2)[0]
        tile = tiles[(entry & 0x3FF) * TILE_BYTES:((entry & 0x3FF) + 1) * TILE_BYTES]
        hflip = entry & 0x400
        vflip = entry & 0x800
        col, row = cell % MAP_COLUMNS, cell // MAP_COLUMNS
        for y in range(8):
            for x in range(8):
                src_x = 7 - x if hflip else x
                src_y = 7 - y if vflip else y
                pixels[row * 8 + y][col * 8 + x] = tile[src_y * 8 + src_x]
    return pixels


def _cell_bytes(pixels, col, row):
    return bytes(pixels[row * 8 + y][col * 8 + x] for y in range(8) for x in range(8))


def build_title_graphics(tiles, tilemap):
    """Return (new_tiles, new_map, pixels) with the Russian prompt drawn."""
    pixels = _decode(tiles, tilemap)
    before = [row[:] for row in pixels]

    x0, y0, x1, y1 = SOURCE_BOX
    for y in range(y0, y1):
        for x in range(x0, x1):
            value = pixels[y][x]
            if value not in (SILHOUETTE, WHITE, GREY):
                raise ValueError(f"title prompt box has unexpected index {value} at {x},{y}")
            pixels[y][x] = SILHOUETTE

    placed, width = layout()
    left = TEXT_CENTER_X - width // 2
    height = len(GLYPHS["S"])
    # Keep at least one silhouette pixel around the prompt.
    for y in range(TEXT_TOP - 1, TEXT_TOP + height + 1):
        for x in range(left - 1, left + width + 1):
            if pixels[y][x] != SILHOUETTE:
                raise ValueError(f"title prompt does not fit the silhouette at {x},{y}")
    for offset, glyph in placed:
        for gy, line in enumerate(glyph):
            for gx, mark in enumerate(line):
                if mark == "#":
                    pixels[TEXT_TOP + gy][left + offset + gx] = WHITE if gy < WHITE_ROWS else GREY

    tile_list = [tiles[i:i + TILE_BYTES] for i in range(0, len(tiles), TILE_BYTES)]
    entries = list(struct.unpack_from(f"<{MAP_COLUMNS * MAP_ROWS}H", tilemap))
    changed = [
        cell for cell in range(len(entries))
        if _cell_bytes(pixels, cell % MAP_COLUMNS, cell // MAP_COLUMNS)
        != _cell_bytes(before, cell % MAP_COLUMNS, cell // MAP_COLUMNS)
    ]
    still_used = {entries[cell] & 0x3FF for cell in range(len(entries)) if cell not in changed}
    free_slots = sorted({entries[cell] & 0x3FF for cell in changed} - still_used)
    by_content = {}
    for index, tile in enumerate(tile_list):
        if index not in free_slots:
            by_content.setdefault(tile, index)
    for cell in changed:
        content = _cell_bytes(pixels, cell % MAP_COLUMNS, cell // MAP_COLUMNS)
        index = by_content.get(content)
        if index is None:
            if free_slots:
                index = free_slots.pop(0)
                tile_list[index] = content
            else:
                index = len(tile_list)
                tile_list.append(content)
            by_content[content] = index
        entries[cell] = (entries[cell] & 0xF000) | index
    if len(tile_list) > MAX_TILES:
        raise ValueError(f"title BG1 needs {len(tile_list)} tiles; VRAM allows {MAX_TILES}")
    return b"".join(tile_list), struct.pack(f"<{len(entries)}H", *entries), pixels


def _pointer(rom, slot):
    return struct.unpack_from("<I", rom, slot)[0]


def _place(context, blob, offset, slot_length, slots):
    """Write ``blob`` in its source slot when it fits, else relocate it."""
    if len(blob) <= slot_length:
        target = offset
    else:
        target = context.allocate_near(len(blob), offset, alignment=4, max_distance=0x2000000)
        if target is None:
            raise ValueError("no free space for the Russian title graphics")
    if not context.dry_run:
        context.rom[target:target + len(blob)] = blob
        if target == offset:
            pad = slot_length - len(blob)
            context.rom[target + len(blob):target + slot_length] = b"\x00" * pad
        for slot in slots:
            context.rom[slot:slot + 4] = struct.pack("<I", GBA_ROM + target)
    return target


def apply(context):
    rom = context.rom
    tile_pointers = {_pointer(rom, slot) for slot in TILE_POINTER_SLOTS}
    map_pointers = {_pointer(rom, slot) for slot in MAP_POINTER_SLOTS}
    if tile_pointers != {GBA_ROM + TILES_OFFSET} or map_pointers != {GBA_ROM + MAP_OFFSET}:
        raise ValueError("Russian title patch: unexpected BG1 pointers in the title routines")
    tiles, tiles_clen = decompress(rom, TILES_OFFSET)
    tilemap, map_clen = decompress(rom, MAP_OFFSET)
    if (
        hashlib.sha1(tiles).hexdigest() != SOURCE_TILES_SHA1
        or hashlib.sha1(tilemap).hexdigest() != SOURCE_MAP_SHA1
        or (tiles_clen, map_clen) != (TILES_CLEN, MAP_CLEN)
    ):
        raise ValueError("Russian title patch: BG1 graphics differ from the supported ROM")

    new_tiles, new_map, _pixels = build_title_graphics(tiles, tilemap)
    packed_tiles = compress(new_tiles)
    packed_map = compress(new_map)
    tiles_at = _place(context, packed_tiles, TILES_OFFSET, TILES_CLEN, TILE_POINTER_SLOTS)
    map_at = _place(context, packed_map, MAP_OFFSET, MAP_CLEN, MAP_POINTER_SLOTS)
    return {
        "kind": "russian_title_prompt",
        "text": TEXT,
        "writes": 2,
        "tiles": len(new_tiles) // TILE_BYTES,
        "tiles_offset": f"0x{tiles_at:X}",
        "tiles_bytes": len(packed_tiles),
        "map_offset": f"0x{map_at:X}",
        "map_bytes": len(packed_map),
        "pointer_slots": [f"0x{slot:X}" for slot in TILE_POINTER_SLOTS + MAP_POINTER_SLOTS],
    }
