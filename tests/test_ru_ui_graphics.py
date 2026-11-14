"""Russian redraws of UI graphics: lettering helpers and the redrawn screens."""
from __future__ import annotations

import hashlib
import struct

import pytest

from lib.cyrillic_font import FONT_OFFSETS, GLYPH_SIZE, decode_glyph
from lib.gba_lz77 import compress, compress_smallest, decompress
from lib.pcs_text import Charmap
from lib.pixel_text import (
    Canvas,
    decode_screen,
    draw_word,
    find_pointer_slots,
    word_pixels,
    word_width,
    write_lz_stream,
)
from patches.ru import (
    bag_sort_hint,
    dexnav_headers,
    hp_labels,
    level_marker,
    mart_sign,
    naming_buttons,
    pc_labels,
    pokedex_category,
    status_badges,
    summary_labels,
    tm_case_badge,
    trainer_card,
    type_icons,
    type_names,
)
from patches.ru._ui_glyphs import LETTERS
from tests.helpers import REPO_ROOT, load_script_module

injector = load_script_module("005_hybrid_injector.py", "hybrid_injector_ru_ui_graphics")
ROM_PATH = REPO_ROOT / "rom" / "unbound.gba"
SOURCE_MD5 = "9cad8e771940e7f7094d13911552cef0"


def _context(rom, blocks=()):
    return injector.RuntimePatchContext(rom, Charmap(target_lang="ru"), list(blocks), 4, False)


def test_canvas_addresses_pixels_tile_by_tile():
    canvas = Canvas(bytes(64), 16)
    canvas.set(9, 2, 0xA)
    canvas.set(8, 2, 0x3)
    # x=9 is the high nibble of the second byte of row 2 in tile 1.
    assert canvas.tobytes()[32 + 2 * 4] == 0xA3
    assert canvas.get(9, 2) == 0xA and canvas.get(8, 2) == 0x3


def test_draw_word_adds_the_drop_shadow_outside_the_ink():
    glyphs = {"I": ("#", "#")}
    canvas = Canvas(bytes(32), 8)

    draw_word(canvas, 1, 1, "II", glyphs, 1, shadow=2)

    assert word_width("II", glyphs) == 3
    assert [canvas.get(x, 1) for x in range(5)] == [0, 1, 2, 1, 2]
    assert [canvas.get(x, 3) for x in range(5)] == [0, 2, 2, 2, 2]


def test_tall_glyphs_rise_above_the_cap_line():
    glyphs = {"Ё": ("#", ".", "#", "#"), "Е": ("#", "#")}

    pixels = word_pixels("ЁЕ", glyphs, height=2)

    assert (0, -2) in pixels and (0, 0) in pixels and (2, 0) in pixels


def test_word_pixels_collects_a_second_mark():
    glyphs = {"А": ("+#+", "#.#")}

    assert word_pixels("А", glyphs) == {(1, 0), (0, 1), (2, 1)}
    assert word_pixels("А", glyphs, mark="+") == {(0, 0), (2, 0)}


def test_smallest_compression_round_trips_and_is_vram_safe():
    data = bytes(range(64)) * 8 + b"\x11" * 300 + bytes(range(7, 200, 3))

    packed = compress_smallest(data)

    assert decompress(packed)[0] == data
    assert len(packed) <= len(compress(data))
    position, size = 4, len(data)
    produced = 0
    while produced < size:
        flags = packed[position]
        position += 1
        for bit in range(7, -1, -1):
            if produced >= size:
                break
            if flags & (1 << bit):
                info = packed[position] << 8 | packed[position + 1]
                assert (info & 0xFFF) + 1 >= 2, "displacement 1 breaks LZ77UnCompVram"
                produced += (info >> 12) + 3
                position += 2
            else:
                produced += 1
                position += 1


def test_lz_stream_stays_in_place_or_moves_with_its_pointer():
    payload = bytes(range(256)) * 2
    rom = bytearray(0x2000)
    stream = compress(payload)
    rom[0x100:0x100 + len(stream)] = stream
    rom[0x40:0x44] = struct.pack("<I", 0x08000100)

    target, _size = write_lz_stream(_context(rom), 0x100, payload)
    assert target == 0x100

    bigger = bytes((n * 37) & 0xFF for n in range(1024))
    blocks = [injector.FreeBlock(0x1000, 0x2000, 0x1000)]
    target, _size = write_lz_stream(_context(rom, blocks), 0x100, bigger)
    assert target == 0x1000
    assert struct.unpack_from("<I", rom, 0x40)[0] == 0x08001000
    assert decompress(rom, 0x1000)[0] == bigger
    assert find_pointer_slots(rom, 0x1000) == [0x40]


def test_lz_stream_without_pointer_must_fit():
    payload = bytes(64)
    rom = bytearray(0x400)
    stream = compress(payload)
    rom[0x100:0x100 + len(stream)] = stream

    with pytest.raises(ValueError):
        write_lz_stream(_context(rom), 0x100, bytes((n * 91) & 0xFF for n in range(512)))


def _badge_sheet(width, frame_x, ink, badges, background):
    canvas = Canvas(bytes(width * badges * 8 // 2), width)
    for badge in range(badges):
        top = badge * 8
        for x in range(frame_x, frame_x + 18):
            canvas.set(x, top, 7)
            canvas.set(x, top + 7, 7)
        for y in range(top, top + 8):
            canvas.set(frame_x, y, 7)
            canvas.set(frame_x + 17, y, 7)
        for y in range(top + 1, top + 7):
            for x in range(frame_x + 1, frame_x + 17):
                canvas.set(x, y, background)
        canvas.set(frame_x + 3, top + 2, ink)  # a stray English pixel
    return canvas.tobytes()


def test_status_badges_draw_russian_words_inside_the_frames():
    source = _badge_sheet(24, 0, 1, 5, 12)

    result = Canvas(status_badges.redraw_badges(source, 24, 0, 1, 5), 24)

    for badge, word in enumerate(status_badges.WORDS[:5]):
        top = badge * 8
        ink = {(2 + x, top + 1 + y) for x, y in word_pixels(word, status_badges.GLYPHS)}
        for y in range(top + 1, top + 7):
            for x in range(1, 17):
                assert result.get(x, y) == (1 if (x, y) in ink else 12), (word, x, y)
        assert all(result.get(x, top + 7) == 7 for x in range(18))


def test_status_badges_refuse_a_mixed_background():
    source = bytearray(_badge_sheet(24, 0, 1, 5, 12))
    canvas = Canvas(source, 24)
    canvas.set(5, 4, 9)

    with pytest.raises(ValueError):
        status_badges.redraw_badges(canvas.tobytes(), 24, 0, 1, 5)


def test_level_marker_keeps_the_glyph_format():
    marker = level_marker.build_marker(level_marker.SOURCE)
    rows = level_marker.decode(marker)

    assert level_marker.encode(level_marker.decode(level_marker.SOURCE)) == level_marker.SOURCE
    for y, line in enumerate(level_marker.GLYPH):
        for x, mark in enumerate(line):
            if mark == "#":
                assert rows[level_marker.TOP + y][x] == level_marker.INK
    # Rows outside the glyph box keep their "outside" value.
    assert rows[0] == level_marker.decode(level_marker.SOURCE)[0]
    assert rows[15] == level_marker.decode(level_marker.SOURCE)[15]


@pytest.fixture(scope="module")
def source_rom():
    if not ROM_PATH.exists():
        pytest.skip("source ROM is a private local input")
    rom = ROM_PATH.read_bytes()
    if hashlib.md5(rom).hexdigest() != SOURCE_MD5:
        pytest.skip("unexpected source ROM revision")
    return rom


def _applied(source_rom, patch):
    rom = bytearray(source_rom)
    blocks = [injector.FreeBlock(0xBF6000, 0xC00000, 0xBF6000)]
    report = patch.apply(_context(rom, blocks))
    return rom, report


def _sheet(rom, source_rom, offset):
    slots = find_pointer_slots(source_rom, offset)
    if slots:
        offset = struct.unpack_from("<I", rom, slots[0])[0] - 0x08000000
    return decompress(rom, offset)[0]


def test_type_icons_on_the_source_rom(source_rom):
    rom, report = _applied(source_rom, type_icons)

    assert report["writes"] == 2
    for offset, icons in type_icons.ICONS.items():
        height = type_icons.SOURCE_SHA1[offset][1]
        canvas = Canvas(bytes(rom[offset:offset + 128 * height // 2]), 128)
        for name, (left, top) in icons.items():
            if name not in type_icons.RUSSIAN:
                continue
            word = type_icons.RUSSIAN[name]
            x0 = left + (32 - word_width(word, type_icons.GLYPHS)) // 2
            ink = {(x0 + x, top + 2 + y) for x, y in word_pixels(word, type_icons.GLYPHS, height=7)}
            drawn = {
                (x, y) for x in range(left, left + 32) for y in range(top, top + 12)
                if canvas.get(x, y) == type_icons.INK
            }
            assert drawn == ink, (hex(offset), name)


def test_status_badges_and_hp_labels_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, status_badges)
    for offset, width, frame_x, ink, badges in status_badges.LZ_SHEETS:
        sheet = Canvas(_sheet(rom, source_rom, offset), width)
        for badge, word in enumerate(status_badges.WORDS[:badges]):
            left, top = frame_x + 2, badge * 8 + 1
            expected = {(left + x, top + y) for x, y in word_pixels(word, status_badges.GLYPHS)}
            drawn = {
                (x, y) for x in range(frame_x + 1, frame_x + 17) for y in range(top, top + 6)
                if sheet.get(x, y) == ink
            }
            assert drawn == expected, (hex(offset), word)

    rom, report = _applied(source_rom, hp_labels)
    assert report["writes"] == 9
    for offset, label_tile in hp_labels.BATTLE_SHEETS:
        canvas = Canvas(_sheet(rom, source_rom, offset), 32, label_tile - 1)
        for left, glyph in hp_labels.BATTLE_CELLS:
            for gy, line in enumerate(glyph):
                for gx, mark in enumerate(line):
                    value = canvas.get(left + gx, hp_labels.LETTER_TOP + gy)
                    assert value == (hp_labels.BATTLE_INK if mark == "#" else hp_labels.BATTLE_BACKGROUND)


def test_level_marker_on_the_source_rom(source_rom):
    rom, report = _applied(source_rom, level_marker)

    assert report["offset"] == "0x1ECFA0"
    assert report["writes"] == 10
    marker = level_marker.build_marker(level_marker.SOURCE)
    for offset in (0x1ECFA0, 0x1EB580):  # FONT_SMALL glyphs 0x105 and 0x34
        assert bytes(rom[offset:offset + 32]) == marker
    normal = level_marker.build_normal_glyph()
    for glyph_base, width_base in FONT_OFFSETS:
        for glyph in (0x34, 0x105):
            start = glyph_base + glyph * GLYPH_SIZE
            assert bytes(rom[start:start + GLYPH_SIZE]) == normal
            assert rom[width_base + glyph] == level_marker.NORMAL_WIDTH


def test_normal_level_glyph_matches_the_fonts_own_letters(source_rom):
    """«Ур» in the 16x16 fonts is the Cyrillic font's own У and р side by side."""
    from patches.ru import font

    rom, _report = _applied(source_rom, font)
    glyph_base, width_base = FONT_OFFSETS[1]
    blob = bytes(rom[glyph_base:glyph_base + 512 * GLYPH_SIZE])
    cmap = Charmap("ru")
    letters = []
    for char in "Ур":
        code = cmap.encode(char)[0]
        letters.append((decode_glyph(blob, code), rom[width_base + code]))
    expected = [
        rows_u[:width_u] + rows_r[:width_r] + [0] * (16 - width_u - width_r)
        for (rows_u, rows_r), (width_u, width_r) in (
            ((u, r), (letters[0][1], letters[1][1])) for u, r in zip(letters[0][0], letters[1][0])
        )
    ]
    assert decode_glyph(level_marker.build_normal_glyph(), 0) == expected


def _entries(data):
    return list(struct.unpack_from(f"<{len(data) // 2}H", data))


def _shape(pixels):
    """``pixels`` moved so that their bounding box starts at (0, 0)."""
    left = min(x for x, _y in pixels)
    top = min(y for _x, y in pixels)
    return {(x - left, y - top) for x, y in pixels}


def _box(x0, y0, x1, y1):
    return {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)}


def test_summary_labels_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, summary_labels)

    old_tiles = decompress(source_rom, summary_labels.TILES)[0]
    tiles = _sheet(rom, source_rom, summary_labels.TILES)
    assert len(tiles) == len(old_tiles)
    for offset in summary_labels.MAPS:
        before = decode_screen(old_tiles, _entries(decompress(source_rom, offset)[0]))
        after = decode_screen(tiles, _entries(_sheet(rom, source_rom, offset)))
        labelled = set()
        for (x0, y0, x1, y1), _english, word in summary_labels.LABELS.get(offset, ()):
            box = _box(x0, y0, x1, y1)
            labelled |= box
            left = (x0 + x1 + 1 - word_width(word, summary_labels.LABEL_GLYPHS)) // 2
            expected = {(left + x, y0 + 1 + y) for x, y in word_pixels(word, summary_labels.LABEL_GLYPHS)}
            assert {(x, y) for x, y in box if after[y][x] == summary_labels.INK} == expected, word
        for y, row in enumerate(after):
            for x, value in enumerate(row):
                if (x, y) not in labelled:
                    assert value == before[y][x], (hex(offset), x, y)


def test_pc_labels_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, pc_labels)

    sheet = _sheet(rom, source_rom, pc_labels.SHEET)
    assert len(sheet) == len(decompress(source_rom, pc_labels.SHEET)[0])
    for name, (offset, compressed, columns, rows) in pc_labels.MAPS.items():
        data = _sheet(rom, source_rom, offset) if compressed else bytes(rom[offset:offset + columns * rows * 2])
        pixels = decode_screen(sheet, _entries(data), columns, pc_labels.TILE_BASE)
        for box in pc_labels.HEADERS.get(name, ()):
            drawn = {(x, y) for x, y in _box(*box) if pixels[y][x] in pc_labels.GRADIENT}
            assert _shape(drawn) == _shape(word_pixels(pc_labels.HEADER_WORD, pc_labels.BOLD)), name
        for label_map, box, ink, _shadow, _background, word in pc_labels.THIN_LABELS:
            if label_map == name:
                drawn = {(x, y) for x, y in _box(*box) if pixels[y][x] == ink}
                assert _shape(drawn) == _shape(word_pixels(word, pc_labels.ICON_GLYPHS)), word


def test_naming_buttons_on_the_source_rom(source_rom):
    rom, report = _applied(source_rom, naming_buttons)
    nb = naming_buttons
    before = Canvas(source_rom[nb.SHEET:nb.SHEET + nb.SHEET_SIZE], nb.SHEET_WIDTH)
    after = Canvas(bytes(rom[nb.SHEET:nb.SHEET + nb.SHEET_SIZE]), nb.SHEET_WIDTH)

    def ink(x0, y0, x1, y1):
        return {(x, y) for x, y in _box(x0, y0, x1, y1) if after.get(x, y) == nb.INK}

    assert report["labels"] == ["НАЗАД", "КНОПКА B", "ЗАГЛ", "строч", "прочее"]
    changed = {
        (x, y) for y in range(nb.SHEET_HEIGHT) for x in range(nb.SHEET_WIDTH) if before.get(x, y) != after.get(x, y)
    }
    # The SELECT frame, the OK button and the START hint keep every pixel.
    assert changed and all(32 <= y < 55 or y >= 80 for _x, y in changed)
    assert _shape(ink(*nb.BACK_AREA)) == _shape(word_pixels(nb.BACK_WORD, LETTERS))
    assert _shape(ink(3, 48, nb.KEY_TARGET - 1, 54)) == _shape(word_pixels(nb.HINT_WORD, nb.HINT_GLYPHS))
    for dx in range(nb.KEY_WIDTH):
        for y in range(48, 55):
            assert after.get(nb.KEY_TARGET + dx, y) == before.get(nb.KEY_SOURCE + dx, y)
    for top, _background, _shadow, _english, word, glyphs, _row in nb.PAGES:
        assert _shape(ink(0, top, nb.PAGE_WIDTH - 1, top + 7)) == _shape(word_pixels(word, glyphs)), word


def test_bag_sort_hint_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, bag_sort_hint)
    hint = bag_sort_hint

    old_tiles = decompress(source_rom, hint.TILES)[0]
    tiles = _sheet(rom, source_rom, hint.TILES)
    assert len(tiles) == len(old_tiles)
    before = decode_screen(old_tiles, _entries(decompress(source_rom, hint.TILEMAP)[0]))
    after = decode_screen(tiles, _entries(_sheet(rom, source_rom, hint.TILEMAP)))
    box = _box(*hint.WORD_BOX)
    expected = {(hint.WORD_LEFT + x, hint.CAP_TOP + y) for x, y in word_pixels(hint.WORD, hint.GLYPHS)}
    assert {(x, y) for x, y in box if after[y][x] == hint.INK} == expected
    for y, row in enumerate(after):
        for x, value in enumerate(row):
            if (x, y) not in box:
                assert value == before[y][x], (x, y)


def _screen(rom, source_rom, tiles_at, map_at):
    return decode_screen(_sheet(rom, source_rom, tiles_at), _entries(_sheet(rom, source_rom, map_at)))


def test_dexnav_headers_on_the_source_rom(source_rom):
    rom, report = _applied(source_rom, dexnav_headers)
    nav = dexnav_headers

    before = _screen(source_rom, source_rom, nav.TILES, nav.TILEMAP)
    after = _screen(rom, source_rom, nav.TILES, nav.TILEMAP)
    assert len(_sheet(rom, source_rom, nav.TILES)) == len(decompress(source_rom, nav.TILES)[0])
    bars = set()
    for top, _english, word in nav.HEADERS:
        bar = _box(nav.BAR_LEFT, top, nav.BAR_RIGHT, top + 8)
        bars |= bar
        expected = {(nav.TEXT_LEFT + x, top + 1 + y) for x, y in word_pixels(word, nav.GLYPHS)}
        assert {(x, y) for x, y in bar if after[y][x] == nav.INK} == expected, word
    assert all(after[y][x] == before[y][x] for y in range(160) for x in range(256) if (x, y) not in bars)
    assert report["labels"] == ["УР. ПОИСКА", "МЕТОД", "СКР. СПОСОБН.", "ПРЕДМЕТЫ"]


def test_mart_sign_turns_r_into_er_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, mart_sign)

    for offset, first_tile, ink in mart_sign.SIGNS:
        old = Canvas(decompress(source_rom, offset)[0], 16, first_tile)
        new = Canvas(_sheet(rom, source_rom, offset), 16, first_tile)
        changed = {(x, y) for y in range(8) for x in range(16) if old.get(x, y) != new.get(x, y)}
        assert changed == {(10, 4), (11, 4), (10, 5), (11, 6)}, hex(offset)
        er = {(x, y) for y in range(2, 7) for x in range(9, 12) if new.get(x, y) == ink[y]}
        assert er == {(9 + x, 2 + y) for x, y in word_pixels("Р", {"Р": mart_sign.ER})}, hex(offset)


def test_trainer_card_titles_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, trainer_card)

    for name, (tiles_at, map_at, box, (first, last), top, word) in trainer_card.SIDES.items():
        glyphs = trainer_card.FRONT_GLYPHS if name == "front" else trainer_card.BACK_GLYPHS
        before = _screen(source_rom, source_rom, tiles_at, map_at)
        after = _screen(rom, source_rom, tiles_at, map_at)
        inside = _box(*box)
        left = first + (last - first + 1 - word_width(word, glyphs)) // 2
        expected = {(left + x, top + y) for x, y in word_pixels(word, glyphs)}
        assert {(x, y) for x, y in inside if after[y][x] == trainer_card.INK} == expected, name
        if name == "front":
            marks = expected | {(left + x, top + y) for mark in "o+" for x, y in word_pixels(word, glyphs, mark=mark)}
            shadows = {(x + 1, y + 1) for x, y in marks} - marks
            assert all(after[y][x] == trainer_card.SHADOW for x, y in shadows)
        outside = {(x, y) for y in range(160) for x in range(256) if (x, y) not in inside and after[y][x] != before[y][x]}
        merged = {(cx, cy) for cx, cy, _shown, _taken in trainer_card.TILE_MERGES.get(name, ())}
        assert {(x // 8, y // 8) for x, y in outside} == merged and len(outside) == len(merged), name


def test_tm_case_badge_reads_pe_em_on_the_source_rom(source_rom):
    rom, report = _applied(source_rom, tm_case_badge)
    badge = tm_case_badge

    old = Canvas(source_rom[badge.BADGE:badge.BADGE + badge.BADGE_SIZE], 16)
    new = Canvas(bytes(rom[badge.BADGE:badge.BADGE + badge.BADGE_SIZE]), 16)
    changed = {(x, y) for y in range(16) for x in range(16) if old.get(x, y) != new.get(x, y)}
    assert changed == {(4, 3), (5, 3), (4, 5), (5, 5)}
    assert report["labels"] == ["ПМ"]


def test_pokedex_category_suffix_is_empty_on_the_source_rom(source_rom):
    rom = bytearray(source_rom)
    context = _context(rom)
    report = pokedex_category.apply(context)

    assert rom[pokedex_category.SUFFIX_OFFSET] == 0xFF
    assert pokedex_category.SUFFIX_ENTRY_ID in context.handled_entry_ids
    assert report["writes"] == 1


def test_type_names_use_the_icon_nouns_on_the_source_rom(source_rom):
    rom, _report = _applied(source_rom, type_names)
    cmap = Charmap(target_lang="ru")

    def read(offset):
        end = rom.index(0xFF, offset)
        return bytes(rom[offset:end])

    fire = type_names.STRIDE_TABLE_OFFSET + 10 * type_names.STRIDE
    assert read(fire) == cmap.encode("Огонь")[:-1]
    for offset, slots in type_names.RELOCATED_POINTERS.items():
        russian = next(ru for at, _en, ru in type_names.PACKED_TABLE if at == offset)
        targets = {struct.unpack_from("<I", rom, slot)[0] - 0x08000000 for slot in slots}
        assert len(targets) == 1
        assert read(targets.pop()) == cmap.encode(russian)[:-1]
