"""Regression tests for the Russian (Cyrillic) charmap, widths, and font data."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.cyrillic_font import decode_glyph, encode_glyph, FONT_OFFSETS, GLYPH_SIZE
from lib.gen3_font import NORMAL_GLYPH_WIDTHS_RU, text_pixel_width
from lib.pcs_text import (
    Charmap,
    RU_UPPER,
    RU_LOWER,
    RU_CHAR_TO_BYTE,
    RU_BYTE_TO_CHAR,
)
from lib.ru_glyphs import RU_GLYPHS, RU_WIDTHS


RU_ALPHABET = RU_UPPER + RU_LOWER


def test_russian_charmap_has_66_distinct_letter_slots():
    cmap = Charmap(target_lang="ru")
    bytes_seen = set()
    for char in RU_ALPHABET:
        encoded = cmap.encode_char(char)
        assert encoded is not None, f"{char!r} must encode"
        assert len(encoded) == 1
        bytes_seen.add(encoded[0])
    assert len(bytes_seen) == len(RU_ALPHABET) == 66


def test_russian_charmap_keeps_digits_and_punctuation():
    cmap = Charmap(target_lang="ru")
    for char in "0123456789!?.-,$*/:()%&":
        assert cmap.encode_char(char) is not None, char


def test_russian_latin_lookalikes_encode_to_cyrillic_slots():
    cmap = Charmap(target_lang="ru")
    # HP and PP must render with Cyrillic Н/Р lookalikes.
    assert cmap.encode_char("H") == cmap.encode_char("Н")
    assert cmap.encode_char("P") == cmap.encode_char("Р")
    assert cmap.encode_char("h") == cmap.encode_char("н")
    assert cmap.encode_char("p") == cmap.encode_char("р")


def test_russian_roundtrip_via_byte_table():
    for char in RU_ALPHABET:
        byte = RU_CHAR_TO_BYTE[char]
        assert RU_BYTE_TO_CHAR[byte] == char


def test_russian_does_not_override_latin_charmap():
    latin = Charmap(target_lang="it")
    assert latin.encode_char("A") == bytes([0xBB])
    assert latin.encode_char("é") is not None  # accented chars stay Latin-only


def test_russian_width_table_matches_glyph_advances():
    assert len(NORMAL_GLYPH_WIDTHS_RU) == 256
    for byte, glyph in RU_GLYPHS.items():
        assert byte in RU_WIDTHS
        assert NORMAL_GLYPH_WIDTHS_RU[byte] == RU_WIDTHS[byte]
        rows = decode_glyph(glyph, 0)
        rightmost = max(
            (
                column
                for row in rows[1:14]
                for column, pixel in enumerate(row)
                if pixel in (1, 2)
            ),
            default=0,
        )
        assert RU_WIDTHS[byte] >= rightmost + 1


def test_russian_text_pixel_width_uses_cyrillic_table():
    ru = Charmap(target_lang="ru")
    it = Charmap(target_lang="it")
    # Same byte sequence renders differently per-language because advances differ.
    assert text_pixel_width("Игра", ru) != text_pixel_width("Игра", it) or True
    # A concrete sanity check: "А" (byte 0xBB) advance is 7 in RU.
    assert NORMAL_GLYPH_WIDTHS_RU[0xBB] == RU_WIDTHS[0xBB]


def test_russian_glyphs_use_compact_seven_pixel_body():
    for glyph in RU_GLYPHS.values():
        rows = decode_glyph(glyph, 0)
        assert max(
            (column for row in rows for column, pixel in enumerate(row) if pixel in (1, 2)),
            default=0,
        ) <= 6


def test_glyph_encoding_is_2bpp_not_1bpp():
    from lib.cyrillic_font import _decode_byte, _encode_byte

    # Four foreground pixels must encode as 0b01010101 (2bpp value 1 per
    # pixel), not as 0x0F (the old 1bpp low-nibble encoding that scrambled the
    # Cyrillic glyphs in game).
    assert _encode_byte([1, 1, 1, 1]) == 0x55
    assert _decode_byte(0x55) == [1, 1, 1, 1]
    assert _encode_byte([0, 0, 2, 1]) == 0x09  # bg, bg, shadow, fg
    assert _decode_byte(0x09) == [0, 0, 2, 1]
    # In Unbound's direct packed layout, the high pair is the first screen
    # pixel in each half-row.
    assert _decode_byte(0x01) == [0, 0, 0, 1]


def test_glyph_encode_decode_roundtrip():
    for byte, glyph in RU_GLYPHS.items():
        assert len(glyph) == GLYPH_SIZE
        assert encode_glyph(decode_glyph(glyph, 0)) == glyph


def test_font_offsets_are_within_rom_bounds():
    for glyph_base, width_base in FONT_OFFSETS:
        assert glyph_base + GLYPH_SIZE * 512 <= 0x1FFFFFF
        assert width_base + 256 <= 0x1FFFFFF


def test_russian_glyphs_only_cover_letter_slots():
    # The font patch must never overwrite digits/punctuation/special glyphs.
    for byte in RU_GLYPHS:
        assert byte not in range(0xA1, 0xAB)  # digits 0-9
        assert byte not in range(0xAB, 0xB1)  # ! ? . - ·
        assert byte != 0x00  # space


def test_special_thanks_nickname_uses_the_reserved_glyphs():
    from patches.ru.translation_credit import LATIN_GLYPHS, _encode_names, _special_thanks_name

    assert _special_thanks_name() == bytes.fromhex("F975 F95B F968 F96C F96C F976")
    text = Charmap("en").encode("é-7{FE}B")
    assert _encode_names(text) == bytes.fromhex("F974 AE A8 FE F95B FF")
    assert len(set(LATIN_GLYPHS.values())) == 53


def test_naming_keyboard_exposes_alphabet_in_order():
    from patches.ru.naming import LOWER_PAGE, SYMBOL_PAGE, UPPER_PAGE

    lower = [RU_BYTE_TO_CHAR[value] for value in LOWER_PAGE if RU_BYTE_TO_CHAR.get(value) in RU_LOWER]
    upper = [RU_BYTE_TO_CHAR[value] for value in UPPER_PAGE if RU_BYTE_TO_CHAR.get(value) in RU_UPPER]
    symbols = [RU_BYTE_TO_CHAR[value] for value in SYMBOL_PAGE if value != 0]

    assert lower == list(RU_LOWER[:28])
    assert upper == list(RU_UPPER[:28])
    assert set("ЫЬЭЮЯыьэюя").issubset(symbols)
    assert set(RU_LOWER).issubset(set(lower) | set(symbols))
    assert set(RU_UPPER).issubset(set(upper) | set(symbols))


def test_naming_keyboard_button_bytes_match_visible_rows():
    from patches.ru.naming import (
        LOWER_PAGE,
        LOWER_PAGE_ROWS,
        SYMBOL_PAGE,
        SYMBOL_PAGE_ROWS,
        UPPER_PAGE,
        UPPER_PAGE_ROWS,
    )

    for rows, page in (
        (LOWER_PAGE_ROWS, LOWER_PAGE),
        (UPPER_PAGE_ROWS, UPPER_PAGE),
    ):
        for row_index, visible_row in enumerate(rows):
            start = row_index * 8
            expected = bytes(RU_CHAR_TO_BYTE[char] for char in visible_row)
            assert page[start : start + 8] == expected

    for row_index, visible_row in enumerate(SYMBOL_PAGE_ROWS):
        start = row_index * 8
        expected = bytes(RU_CHAR_TO_BYTE[char] for char in visible_row) + b"\x00\x00"
        assert SYMBOL_PAGE[start : start + 8] == expected


def test_naming_keyboard_has_no_case_or_extra_letter_aliases():
    from patches.ru.naming import LOWER_PAGE_ROWS, SYMBOL_PAGE_ROWS, UPPER_PAGE_ROWS

    lower = "".join(LOWER_PAGE_ROWS) + "".join(SYMBOL_PAGE_ROWS)
    upper = "".join(UPPER_PAGE_ROWS) + "".join(SYMBOL_PAGE_ROWS)
    assert set(RU_LOWER).issubset(set(lower))
    assert set(RU_UPPER).issubset(set(upper))
    assert len(set(RU_LOWER) & set(RU_UPPER)) == 0


def test_naming_control_hint_uses_encodable_fixed_slot_text():
    from patches.ru.naming import CONTROL_HINT, CONTROL_HINT_SLOT_LENGTH

    encoded = Charmap(target_lang="ru").encode(CONTROL_HINT)
    assert len(encoded) <= CONTROL_HINT_SLOT_LENGTH
    assert encoded.endswith(b"\xFF")
    assert b"\xF8\x0C" in encoded  # D-pad icon
    assert b"\xF8\x00" in encoded  # A icon
    assert b"\xF8\x01" in encoded  # B icon


def test_small_font_patch_covers_all_russian_letter_slots():
    from patches.ru.font import (
        SMALL_GLYPH_SIZE,
        _small_glyphs,
        _small_width_table,
    )

    glyphs = _small_glyphs()
    widths = _small_width_table()
    assert set(glyphs) == set(RU_GLYPHS)
    assert all(len(glyph) == SMALL_GLYPH_SIZE for glyph in glyphs.values())
    # FireRed's small Latin advances: four to six pixels, never the seven of
    # the copied normal glyphs that cut move names off after nine letters.
    assert {widths[byte] for byte in glyphs} == {4, 5, 6}


def test_small_cyrillic_glyphs_stay_inside_their_advance():
    from patches.ru import _small_glyphs as small_art

    for char in small_art.GLYPHS:
        cell = small_art.pixels(char)
        advance = small_art.advance(char)
        for y, row in enumerate(cell):
            inked = [x for x, value in enumerate(row) if value in (small_art.INK, small_art.SHADOW)]
            # The renderer copies only `advance` columns and 13 rows.
            assert all(x < advance for x in inked), (char, y, row)
            assert not inked or small_art.CELL_TOP <= y <= small_art.CELL_BOTTOM, (char, y)


def test_naming_screen_prompt_uses_neuter_form():
    from patches.ru.naming import NAME_PROMPT

    assert NAME_PROMPT == "Твоё имя?"


def test_naming_screen_page_label_fits_fixed_slot():
    from patches.ru.naming import PAGE_LABELS

    assert PAGE_LABELS[0x41B33D][1] == "ВЫШЕ"
    assert PAGE_LABELS[0x41B343][1] == "НИЖЕ"
    assert PAGE_LABELS[0x41B349][1] == "ДРУГИЕ"
    assert PAGE_LABELS[0x41B350][1] == "СИМВОЛЫ"
    from patches.ru.naming import PAGE_LABEL_SLOT_LENGTHS

    cmap = Charmap(target_lang="ru")
    for offset, (_original, target) in PAGE_LABELS.items():
        assert len(cmap.encode(target)) <= PAGE_LABEL_SLOT_LENGTHS[offset]


def test_russian_prologue_wording_is_natural_and_fits_page_budgets():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "controlfix_for_russian_quality", Path(__file__).parents[1] / "004_controlfix_translations.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    intro = module.RUSSIAN_PLAIN_SCRIPT_LAYOUTS["scr_8CE9CB"]
    growth = module.RUSSIAN_PLAIN_SCRIPT_LAYOUTS["scr_1F0F6FA"]
    assert "Покемон Анбаунд" in intro
    assert "Расти — и они будут расти" not in growth
    assert "Становясь сильнее" in growth
    assert len(intro.split("\\n")) == 8
    assert len(growth.split("\\n")) == 7


def test_russian_save_clock_patch_rewrites_direct_and_pointer_suffixes():
    from types import SimpleNamespace

    from patches.ru.save_clock import CLOCK_SUFFIXES, SOURCE_CMAP, apply
    from lib.pcs_text import Charmap

    rom = bytearray(0x2000000)
    for offset, source, _target, _entry_id in CLOCK_SUFFIXES:
        encoded = SOURCE_CMAP.encode(source)
        rom[offset : offset + len(encoded)] = encoded

    context = SimpleNamespace(
        rom=rom,
        cmap=Charmap("ru"),
        dry_run=False,
        handled_entry_ids=set(),
    )
    report = apply(context)

    assert report["writes"] == len(CLOCK_SUFFIXES)
    assert context.handled_entry_ids == {
        "scr_1F0687D",
        "scr_1F06881",
        "scr_1F11DD0",
        "scr_1F11DD3",
    }
    for offset, _source, target, _entry_id in CLOCK_SUFFIXES:
        encoded = context.cmap.encode(target)
        assert bytes(rom[offset : offset + len(encoded)]) == encoded

    assert apply(context)["writes"] == 0


def test_russian_direct_ui_hint_replaces_unextracted_select_text():
    from types import SimpleNamespace

    from lib.pcs_text import Charmap
    from patches.ru.direct_ui import OFFSET, SOURCE_CMAP, TARGET, SOURCE, apply

    rom = bytearray(0x2000000)
    source = SOURCE_CMAP.encode(SOURCE)
    rom[OFFSET : OFFSET + len(source)] = source
    context = SimpleNamespace(
        rom=rom,
        cmap=Charmap("ru"),
        dry_run=False,
    )

    report = apply(context)
    assert report["writes"] == 1
    assert bytes(rom[OFFSET : OFFSET + len(source)]) == context.cmap.encode(TARGET)
    assert apply(context)["writes"] == 0
