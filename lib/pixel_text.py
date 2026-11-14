"""Pixel-font lettering for 4bpp GBA tile graphics.

The Russian build redraws English words that Unbound bakes into its UI
graphics (status badges, type icons, labels). A :class:`Canvas` exposes the
pixels of a linear 4bpp tile window; a word is drawn from a hand-made glyph
table in the style of the source font, optionally with that font's drop
shadow. Glyphs are tuples of equal-length rows, ``#`` marking ink.
"""
from __future__ import annotations

import struct

from lib.gba_lz77 import compress, compress_smallest, decompress

TILE_BYTES = 32
GBA_ROM = 0x08000000
SHADOW_OFFSETS = ((1, 0), (0, 1), (1, 1))


class Canvas:
    """Pixels of a 4bpp tile sheet ``width`` pixels wide, stored tile by tile."""

    def __init__(self, data, width, start_tile=0):
        if width % 8:
            raise ValueError("a tile sheet is a whole number of tiles wide")
        self.data = bytearray(data)
        self.width = width
        self.columns = width // 8
        self.start_tile = start_tile

    def _index(self, x, y):
        tile = self.start_tile + (y // 8) * self.columns + x // 8
        return tile * TILE_BYTES + (y % 8) * 4 + (x % 8) // 2

    def get(self, x, y):
        byte = self.data[self._index(x, y)]
        return byte >> 4 if x & 1 else byte & 0x0F

    def set(self, x, y, value):
        index = self._index(x, y)
        if x & 1:
            self.data[index] = (self.data[index] & 0x0F) | (value << 4)
        else:
            self.data[index] = (self.data[index] & 0xF0) | value

    def tobytes(self):
        return bytes(self.data)


def word_width(word, glyphs, spacing=1):
    """Width in pixels of ``word`` without its shadow."""
    widths = [len(glyphs[char][0]) for char in word]
    return sum(widths) + spacing * (len(widths) - 1)


def word_pixels(word, glyphs, spacing=1, height=None, mark="#"):
    """Ink pixels of ``word`` relative to its top-left corner.

    Glyphs share a bottom line: with ``height`` (the cap height of the font),
    a taller glyph such as ``Ё`` or ``Й`` reaches above the top row. ``mark``
    picks the glyph character to collect, for fonts with a second colour.
    """
    pixels = set()
    x = 0
    for char in word:
        glyph = glyphs[char]
        rise = len(glyph) - height if height is not None else 0
        for gy, row in enumerate(glyph):
            for gx, cell in enumerate(row):
                if cell == mark:
                    pixels.add((x + gx, gy - rise))
        x += len(glyph[0]) + spacing
    return pixels


def draw_word(canvas, left, top, word, glyphs, ink, *, spacing=1, shadow=None, height=None):
    """Draw ``word`` with its top-left corner at (left, top).

    With ``shadow``, every pixel right of, below or diagonally below-right
    of the ink that is not ink itself takes the shadow index, as in the
    source fonts. Returns the set of pixels written.
    """
    pixels = {(left + x, top + y) for x, y in word_pixels(word, glyphs, spacing, height)}
    written = set(pixels)
    if shadow is not None:
        for x, y in pixels:
            for dx, dy in SHADOW_OFFSETS:
                if (x + dx, y + dy) not in pixels:
                    canvas.set(x + dx, y + dy, shadow)
                    written.add((x + dx, y + dy))
    for x, y in pixels:
        canvas.set(x, y, ink)
    return written


def decode_screen(tiles, entries, columns=32, tile_base=0):
    """Pixel indices of a 4bpp text background drawn from ``entries``.

    ``tile_base`` is the tile number at which the sheet is loaded in VRAM.
    """
    rows = len(entries) // columns
    pixels = [[0] * (columns * 8) for _ in range(rows * 8)]
    for cell, entry in enumerate(entries):
        tile, hflip, vflip = (entry & 0x3FF) - tile_base, entry & 0x400, entry & 0x800
        cx, cy = cell % columns, cell // columns
        base = tile * TILE_BYTES
        for y in range(8):
            source_y = 7 - y if vflip else y
            for x in range(8):
                source_x = 7 - x if hflip else x
                byte = tiles[base + source_y * 4 + source_x // 2]
                pixels[cy * 8 + y][cx * 8 + x] = byte >> 4 if source_x & 1 else byte & 0x0F
    return pixels


def _cell_tile(pixels, cx, cy):
    out = bytearray(TILE_BYTES)
    for y in range(8):
        row = pixels[cy * 8 + y]
        for x in range(0, 8, 2):
            out[y * 4 + x // 2] = row[cx * 8 + x] | (row[cx * 8 + x + 1] << 4)
    return bytes(out)


def retile(tiles, screens, columns=32, tile_base=0):
    """Re-tile the cells whose pixels changed, across every map of one tileset.

    ``screens`` maps a name to ``(entries, pixels_before, pixels_after)`` or
    ``(entries, pixels_before, pixels_after, columns)``. A
    changed cell reuses a tile with identical content or takes over a tile that
    no unchanged cell of any map still shows. The tile count never grows,
    because Unbound's UI tilesets fill their VRAM character block. Returns
    the new tile bytes and ``{name: new entries}``.
    """
    tile_list = [bytes(tiles[i:i + TILE_BYTES]) for i in range(0, len(tiles), TILE_BYTES)]
    changed = {}
    still_used = set()
    for name, (entries, before, after, *width) in screens.items():
        cols = width[0] if width else columns
        for cell, entry in enumerate(entries):
            cx, cy = cell % cols, cell // cols
            if _cell_tile(before, cx, cy) != _cell_tile(after, cx, cy):
                changed[name, cell] = _cell_tile(after, cx, cy)
            else:
                still_used.add((entry & 0x3FF) - tile_base)
    freed = sorted(
        {(screens[name][0][cell] & 0x3FF) - tile_base for name, cell in changed} - still_used
    )
    free_set = set(freed)
    by_content = {}
    for index, tile in enumerate(tile_list):
        if index not in free_set:
            by_content.setdefault(tile, index)
    new_entries = {name: list(spec[0]) for name, spec in screens.items()}
    for (name, cell), content in sorted(changed.items()):
        index = by_content.get(content)
        if index is None:
            if not freed:
                raise ValueError("no tile left for the redrawn cells; the tileset is full")
            index = freed.pop(0)
            tile_list[index] = content
            by_content[content] = index
        new_entries[name][cell] = (new_entries[name][cell] & 0xF000) | (index + tile_base)
    return b"".join(tile_list), new_entries


def find_pointer_slots(rom, offset):
    """Aligned ROM words holding a pointer to ``offset``."""
    needle = struct.pack("<I", GBA_ROM + offset)
    slots = []
    at = rom.find(needle)
    while at != -1:
        if at % 4 == 0:
            slots.append(at)
        at = rom.find(needle, at + 1)
    return slots


def write_lz_stream(context, offset, payload, *, pointer_slots=None):
    """Replace the LZ77 stream at ``offset`` with ``payload``.

    The stream stays in place when the recompressed data fits the bytes the
    old stream used; otherwise it moves to free space and every pointer slot
    (given, or found as aligned pointers) is updated. A stream that does not
    fit and has no pointer is an error, not a silent overflow.
    """
    rom = context.rom
    _old, old_length = decompress(rom, offset)
    packed = compress(payload)
    if len(packed) > old_length:
        packed = min(packed, compress_smallest(payload), key=len)
        # In place, the zero padding to a word boundary is not needed: the
        # BIOS stops after the declared size, before the padding.
        _payload, used = decompress(packed)
        if used <= old_length:
            packed = packed[:used]
    if len(packed) <= old_length:
        if not context.dry_run:
            rom[offset:offset + len(packed)] = packed
            rom[offset + len(packed):offset + old_length] = b"\x00" * (old_length - len(packed))
        return offset, len(packed)
    slots = list(pointer_slots) if pointer_slots is not None else find_pointer_slots(rom, offset)
    if not slots:
        raise ValueError(f"LZ77 stream at 0x{offset:X} grew to {len(packed)} bytes and has no known pointer")
    target = context.allocate_near(len(packed), offset, alignment=4, max_distance=0x2000000)
    if target is None:
        raise ValueError(f"no free space for the LZ77 stream from 0x{offset:X}")
    if not context.dry_run:
        rom[target:target + len(packed)] = packed
        for slot in slots:
            rom[slot:slot + 4] = struct.pack("<I", GBA_ROM + target)
    return target, len(packed)
