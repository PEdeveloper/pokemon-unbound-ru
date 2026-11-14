# -*- coding: utf-8 -*-
"""Apply the "P.E. presents" startup splash to an already-injected ROM.

    python scripts/apply_ru_splash.py <injected.gba> [out.gba]

The image data is patches/ru/splash/{palette,tiles,map}.bin (made from
splash.png by scripts/build_splash.py). The loader code was assembled once
(armips, see patches/ru/splash/load.asm) and is reused verbatim: every
absolute reference lives in the literal pool at the end, so relocation only
means patching the three pool words that point at the palette/tiles/map
blocks and the reset-vector branch target.

Loader behavior: hook the reset vector, force-blank the screen, DMA the
splash palette/tiles/map into VRAM, show BG0 until A/Start or a short
timeout, then hand over to the game's own entry point.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROM_HDR = 0x08000000
GAME_ENTRY = 0x08000204

SPLASH = Path(__file__).resolve().parent.parent / 'patches' / 'ru' / 'splash'
PALETTE = SPLASH / 'palette.bin'
TILES = SPLASH / 'tiles.bin'
MAP = SPLASH / 'map.bin'

# ARM code from patches/ru/splash/load.asm, captured from a verified build.
CODE = bytes.fromhex(
    '01 03 a0 e3 80 10 a0 e3 b0 10 c0 e1 02 1b a0 e3 b8 10 c0 e1 70 10 9f e5'
    ' d4 10 80 e5 05 14 a0 e3 d8 10 80 e5 64 10 9f e5 dc 10 80 e5 60 10 9f e5'
    ' d4 10 80 e5 06 14 a0 e3 d8 10 80 e5 54 10 9f e5 dc 10 80 e5 50 10 9f e5'
    ' d4 10 80 e5 4c 10 9f e5 d8 10 80 e5 48 10 9f e5 dc 10 80 e5 01 1c a0 e3'
    ' b0 10 c0 e1 3c 50 9f e5 01 66 a0 e3 b0 70 d5 e1 09 70 07 e2 09 00 57 e3'
    ' 01 00 00 1a 01 60 56 e2 f9 ff ff 1a 20 00 9f e5 10 ff 2f e1'
)


def find_free_run(rom, need):
    """Largest 0xFF run of at least ``need`` bytes, 4-aligned start."""
    best = None
    i = 0
    n = len(rom)
    while i < n:
        if rom[i] == 0xFF:
            j = i
            while j < n and rom[j] == 0xFF:
                j += 1
            if j - i >= need and (best is None or j - i > best[1]):
                best = (i, j - i)
            i = j
        else:
            i += 1
    if best is None:
        return None
    return best[0] & ~3


def main(argv):
    if len(argv) < 2:
        print('usage: apply_ru_splash.py <injected.gba> [out.gba]')
        raise SystemExit(2)
    src_path = argv[1]
    dst_path = argv[2] if len(argv) > 2 else src_path

    rom = bytearray(open(src_path, 'rb').read())
    palette = open(PALETTE, 'rb').read()
    tiles = open(TILES, 'rb').read()
    tilemap = open(MAP, 'rb').read()
    assert len(palette) == 32 and len(tiles) == 16384 and len(tilemap) == 2048

    assets = palette + tiles + tilemap
    need = len(assets) + 0x100  # code + pool + slack
    base = find_free_run(rom, need)
    if base is None:
        raise SystemExit('no free FF run big enough for the splash')
    code_off = base + len(assets)

    rom[base:base + len(assets)] = assets
    rom[code_off:code_off + len(CODE)] = CODE

    # Literal pool in the exact order the reference build used. Only the
    # three asset addresses move; the rest are hardware registers and the
    # fixed game entry point.
    fields = [
        ROM_HDR + base,                      # SplashPalette
        0x84000008,                          # DMA: 8 words
        ROM_HDR + base + len(palette),       # SplashTiles
        0x84001000,                          # DMA: 0x1000 words
        ROM_HDR + base + len(palette) + len(tiles),  # SplashMap
        0x06004000,                          # VRAM_MAP destination
        0x84000200,                          # DMA: 0x200 words
        0x04000130,                          # KEYINPUT
        GAME_ENTRY,
    ]
    pool = struct.pack(f'<{len(fields)}I', *fields)
    rom[code_off + len(CODE):code_off + len(CODE) + len(pool)] = pool

    # Reset vector: branch to the hook.
    hook_vaddr = ROM_HDR + code_off
    delta = hook_vaddr - (ROM_HDR + 8)
    branch = 0xEA000000 | ((delta >> 2) & 0x00FFFFFF)
    rom[0:4] = struct.pack('<I', branch)

    open(dst_path, 'wb').write(rom)
    print(f'splash at 0x{base:X} (code 0x{code_off:X}); wrote {dst_path}')


if __name__ == '__main__':
    main(sys.argv)
