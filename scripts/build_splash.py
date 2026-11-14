# -*- coding: utf-8 -*-
"""Convert the startup splash image into the GBA data apply_ru_splash.py uses.

    python scripts/build_splash.py [patches/ru/splash/splash.png]

The image must be 240x160 with at most 16 colours (scripts/
prepare_splash_source.py reduces a larger picture). Writes palette.bin (16
BGR555 colours), tiles.bin (4bpp tiles padded to one 16 KB charblock) and
map.bin (a 32x32 screenblock) next to it. Needs Pillow
(python -m pip install pillow); the build itself only reads the .bin files.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IMAGE = ROOT / "patches" / "ru" / "splash" / "splash.png"
WIDTH, HEIGHT, TILE = 240, 160, 8
MAP_SIZE = 32
CHARBLOCK = 0x4000


def main(argv):
    image_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_IMAGE
    out_dir = image_path.parent
    image = Image.open(image_path).convert("P")
    if image.size != (WIDTH, HEIGHT):
        raise SystemExit(f"{image_path} is {image.size}, expected {(WIDTH, HEIGHT)}")
    palette = image.getpalette()
    used = [index for _count, index in image.getcolors()]
    if len(used) > 16:
        raise SystemExit(f"{image_path} has {len(used)} colours; a 4bpp background allows 16")

    palette_bytes = bytearray(32)
    gba_index = {}
    for slot, index in enumerate(used):
        red, green, blue = palette[index * 3:index * 3 + 3]
        colour = (red >> 3) | ((green >> 3) << 5) | ((blue >> 3) << 10)
        palette_bytes[slot * 2:slot * 2 + 2] = struct.pack("<H", colour)
        gba_index[index] = slot

    tiles = {}
    tile_bytes = bytearray()
    cells = []
    for tile_y in range(HEIGHT // TILE):
        for tile_x in range(WIDTH // TILE):
            pixels = tuple(
                gba_index[image.getpixel((tile_x * TILE + x, tile_y * TILE + y))]
                for y in range(TILE) for x in range(TILE)
            )
            if pixels not in tiles:
                tiles[pixels] = len(tiles)
                for row in range(TILE):
                    for x in range(0, TILE, 2):
                        # 4bpp: the low nibble is the left pixel.
                        tile_bytes.append((pixels[row * TILE + x + 1] << 4) | pixels[row * TILE + x])
            cells.append(tiles[pixels])
    tile_bytes.extend(b"\x00" * (CHARBLOCK - len(tile_bytes)))

    columns = WIDTH // TILE
    screen = bytearray()
    for row in range(MAP_SIZE):
        for column in range(MAP_SIZE):
            inside = row < HEIGHT // TILE and column < columns
            screen += struct.pack("<H", cells[row * columns + column] if inside else 0)

    (out_dir / "palette.bin").write_bytes(bytes(palette_bytes))
    (out_dir / "tiles.bin").write_bytes(bytes(tile_bytes))
    (out_dir / "map.bin").write_bytes(bytes(screen))
    print(f"{len(tiles)} tiles, {len(used)} colours -> {out_dir}")


if __name__ == "__main__":
    main(sys.argv)
