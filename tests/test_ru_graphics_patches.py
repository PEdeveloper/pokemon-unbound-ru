"""Russian graphics runtime patches: title prompt and start-menu hint."""
from __future__ import annotations

import hashlib
import struct

import pytest

from lib.gba_lz77 import decompress
from lib.pcs_text import Charmap
from patches.ru import start_menu_hint, title_press_start
from tests.helpers import REPO_ROOT, load_script_module

injector = load_script_module("005_hybrid_injector.py", "hybrid_injector_ru_graphics")
ROM_PATH = REPO_ROOT / "rom" / "unbound.gba"


def _synthetic_title():
    """A silhouette-black 8bpp BG1 with an old prompt inside its box."""
    pixels = [[title_press_start.SILHOUETTE] * 256 for _ in range(160)]
    x0, y0, x1, y1 = title_press_start.SOURCE_BOX
    for y in range(y0, y1):
        for x in range(x0, x1, 2):
            pixels[y][x] = title_press_start.WHITE if y < y0 + 2 else title_press_start.GREY
    tiles, entries, index = [], [], {}
    for row in range(20):
        for col in range(32):
            block = bytes(
                pixels[row * 8 + y][col * 8 + x] for y in range(8) for x in range(8)
            )
            if block not in index:
                index[block] = len(tiles)
                tiles.append(block)
            entries.append(index[block])
    return b"".join(tiles), struct.pack("<640H", *entries)


def test_title_prompt_draws_russian_text_on_silhouette_rows():
    tiles, tilemap = _synthetic_title()

    new_tiles, new_map, pixels = title_press_start.build_title_graphics(tiles, tilemap)

    placed, width = title_press_start.layout()
    left = title_press_start.TEXT_CENTER_X - width // 2
    top = title_press_start.TEXT_TOP
    assert width == 107
    assert title_press_start._decode(new_tiles, new_map) == pixels
    for offset, glyph in placed:
        for gy, line in enumerate(glyph):
            for gx, mark in enumerate(line):
                value = pixels[top + gy][left + offset + gx]
                if mark == "#":
                    expected = title_press_start.WHITE if gy < 2 else title_press_start.GREY
                    assert value == expected
                else:
                    assert value == title_press_start.SILHOUETTE
    # The old prompt rows above the new text are cleared.
    assert all(pixels[149][x] == title_press_start.SILHOUETTE for x in range(76, 163))
    assert len(new_tiles) // 64 <= title_press_start.MAX_TILES


def test_title_prompt_refuses_unexpected_pixels():
    tiles, tilemap = _synthetic_title()
    broken = bytearray(tiles)
    broken[0] = 7  # tile 0 covers the margin around the new prompt

    with pytest.raises(ValueError):
        title_press_start.build_title_graphics(bytes(broken), tilemap)


def _synthetic_hint_tiles():
    tiles = bytearray(15 * 32)
    for tile in range(8, 15):
        for y in range(8):
            stripe = start_menu_hint.STRIPES[y]
            tiles[tile * 32 + y * 4: tile * 32 + y * 4 + 4] = bytes([stripe | (stripe << 4)]) * 4
    return bytes(tiles)


def test_start_menu_hint_draws_word_with_shadow():
    source = _synthetic_hint_tiles()

    result = start_menu_hint.build_hint_tiles(source)

    def pixel(data, x, y):
        return start_menu_hint._get(data, x, y)

    # Columns left of the word (SELECT button and its shadow) are untouched.
    for y in range(8):
        for x in range(start_menu_hint.WORD_LEFT):
            assert pixel(result, x, y) == pixel(source, x, y)
    # "С" occupies x=25..28; its top row starts one pixel in, with a shadow.
    assert pixel(result, 26, 0) == start_menu_hint.WHITE
    assert pixel(result, 25, 1) == start_menu_hint.WHITE
    assert pixel(result, 26, 1) == start_menu_hint.SHADOW
    # The last glyph's shadow ends inside the six-tile strip.
    assert any(pixel(result, 47, y) == start_menu_hint.SHADOW for y in range(8))
    # Tile 8 (plain bar border) is never modified.
    assert result[8 * 32:9 * 32] == source[8 * 32:9 * 32]


def test_patches_refuse_a_foreign_rom():
    rom = bytearray(0x2000000)
    context = injector.RuntimePatchContext(rom, Charmap(target_lang="ru"), [], 4, True)

    with pytest.raises(ValueError):
        title_press_start.apply(context)
    with pytest.raises(ValueError):
        start_menu_hint.apply(context)


@pytest.mark.skipif(not ROM_PATH.exists(), reason="source ROM is a private local input")
def test_graphics_patches_on_the_source_rom():
    rom = bytearray(ROM_PATH.read_bytes())
    if hashlib.md5(rom).hexdigest() != "9cad8e771940e7f7094d13911552cef0":
        pytest.skip("unexpected source ROM revision")
    blocks = [injector.FreeBlock(0xBF6000, 0xC00000, 0xBF6000)]
    context = injector.RuntimePatchContext(rom, Charmap(target_lang="ru"), blocks, 4, False)

    title_report = title_press_start.apply(context)
    hint_report = start_menu_hint.apply(context)

    tiles_at = int(title_report["tiles_offset"], 16)
    map_at = int(title_report["map_offset"], 16)
    for slot in title_press_start.TILE_POINTER_SLOTS:
        assert struct.unpack_from("<I", rom, slot)[0] == 0x08000000 + tiles_at
    for slot in title_press_start.MAP_POINTER_SLOTS:
        assert struct.unpack_from("<I", rom, slot)[0] == 0x08000000 + map_at
    tiles, _ = decompress(rom, tiles_at)
    tilemap, _ = decompress(rom, map_at)
    assert len(tiles) // 64 == title_report["tiles"] <= title_press_start.MAX_TILES
    assert hint_report["offset"] == "0xB1BBE0"
    hint, _ = decompress(rom, start_menu_hint.STREAM_OFFSET)
    source = bytes(ROM_PATH.read_bytes())
    assert hint == start_menu_hint.build_hint_tiles(decompress(source, start_menu_hint.STREAM_OFFSET)[0])
