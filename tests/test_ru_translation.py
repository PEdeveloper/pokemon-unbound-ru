"""The Russian translation in translation/ru/: structure, checks, windows."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from lib.gen3_font import text_pixel_width
from lib.pcs_text import Charmap
from lib.translation_tokens import semantic_token_counts
from tests.helpers import REPO_ROOT, load_script_module

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import ru_check  # noqa: E402
import ru_texts  # noqa: E402

INJECTOR = load_script_module("005_hybrid_injector.py", "ru_translation_injector")
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fixed_translation_overrides.json"
CMAP = Charmap("ru")
# Regions that start with movement/script data glued to the dialogue after it:
# entry -> (dialogue entry, operand). Injected as text they would corrupt NPC
# movement, so they keep the English bytes.
GLUED_SCRIPT_DATA = {
    "scr_750C28": ("scr_750C37", "0x76D1A7"),
    "scr_75C807": ("scr_75C811", "0x75BF56"),
    "scr_75C973": ("scr_75C975", "0x7502E3"),
    "scr_78A269": ("scr_78A26B", "0x78A233"),
    "scr_7FA4C6": ("scr_7FA4C8", "0x7FA274"),
    "scr_762F78": ("scr_762F7C", "0x762F6B"),
    "scr_778EAF": ("scr_778EB1", "0x76386A"),
    "scr_7A95BA": ("scr_7A95BC", "0x74B0A0"),
    "scr_7C86C5": ("scr_7C86C8", "0x741854"),
    "scr_7AADBE": ("scr_7AADC3", "0x7653D3"),
    "scr_7548F8": ("scr_754900", "0x750FDF"),
}
# Binary data the extractor decodes as text (graphics, tables, Thumb code):
# written as "text" it breaks the game.
NOT_TEXT = tuple("""
scr_1112B81 scr_1EB0AE5 scr_608F01 scr_6B858D scr_888046 scr_B1E44C scr_C90B2F scr_F4E2D8 scr_F4F305 scr_F77F08 scr_F78708 scr_F78908 scr_F79508
scr_F79708 scr_F79B08 scr_F7A728 scr_F7B328 scr_F7B528 scr_F7CB28 scr_F7CD28 scr_F7EB28
scr_F8F50E scr_10442EE scr_1078007 scr_1090905 scr_10990F5 scr_10BF4FC scr_10C06FF
scr_1112111 scr_113140C scr_113171B scr_113419A scr_1140000 scr_1172220 scr_11A2019
scr_11A8380 scr_11B1E12 scr_11C0683 scr_1202E39 scr_1250E38 scr_1251FF1 scr_14537E6
scr_14588F2 scr_147755E scr_1522DEA scr_190F55C scr_198B874
""".split())
# False pointers into the middle of another string or into data: their writes
# landed on bytes that are not this text (scr_3DA673 clobbered an item
# description), so they keep the English bytes.
FALSE_POINTER_TAILS = tuple("""
scr_1A2328 scr_3DA673 scr_3DD124 scr_3DDC77 scr_3FC6AA scr_454226 scr_4557BB scr_7F517F
scr_1EFCFBE scr_1F02331 scr_1F2D4BF tbl_menu_game_settings_00000_1F4E274 scr_4556F8 scr_1A2D43
scr_75C342
""".split())
# Words the aligned-pointer scan took for extra sources of real dialogue: graphics,
# the bytes of two setflag commands, call/goto operands. Relocating the dialogue
# rewrote them (scr_1F62908 broke two scripts), so they are not sources.
NOT_SOURCES = {
    "scr_1F62908": ("0x1E5DB34", "0x1E7A6F4"),
    "scr_1F5DFC7": ("0x10D733C", "0x14B7E6C"),
    "scr_1F4E913": ("0x1376884",),
    "scr_1F4D5E8": ("0x11383A0",),
    "scr_7CE4E9": ("0x726C54", "0x72BBFC", "0x72BC7C", "0x731AC0"),
    "scr_7B6C81": ("0x7B94A8",),
    "scr_1EED2CE": ("0x10F1D54", "0x13BD364"),
}
# Dialogue reachable from map scripts that 001 does not extract: id -> operands.
ADDED_DIALOGUE = {
    "scr_7710F1": ["0x7617B7"],
    "scr_1EEAEE2": ["0x1E57397", "0x1E573BF", "0x1E5740D"],
    "scr_1EEAF0D": ["0x1E5747E", "0x1E5749E", "0x1E57501"],
    "scr_1F18318": ["0x1E7344B"],
}


@pytest.fixture(scope="module")
def translation():
    return ru_texts.Translation()


@pytest.fixture(scope="module")
def shown(translation):
    """What the game shows for every entry: ru_fixed, else ru, else English."""
    values = {}
    for record in translation.entries:
        entry = translation.entry(record["id"])
        fixed = entry.get("translated_fixed")
        values[record["id"]] = (entry, fixed if isinstance(fixed, str) and fixed else entry["translated"])
    return values


def rows(text):
    return text.replace("\\l", "\n").replace("\\p", "\n").split("\n")


def test_dexnav_variable_messages_are_translated(shown):
    expected_sources = {
        "scr_A43C0B": "0x9D594C",
        "scr_A43C18": "0x9D5958",
        "scr_A43CAC": "0x9D58E8",
        "scr_A43CEB": "0x9D5944",
    }
    for entry_id, source in expected_sources.items():
        entry, russian = shown[entry_id]
        assert entry["pointer_sources"] == [source]
        assert re.search(r"[А-Яа-яЁё]", russian)
        assert semantic_token_counts(russian) == {"[buffer1]": 1}
    assert shown["scr_A43CAC"][1] == "Здесь [buffer1] не водится."
    _, required_item = shown["scr_A43AE4"]
    assert required_item.index("[buffer1]") < required_item.index("[buffer2]")


def test_texts_agree_with_entries(translation):
    assert translation.problems() == []


def test_translation_passes_the_build_check(translation):
    errors, _warnings = ru_check.check(translation, CMAP)
    assert errors == []


def test_check_catches_letters_the_font_cannot_draw_or_draws_differently():
    assert ru_check.unencodable("Dragon «Х»", CMAP) == ["D", "g", "n", "r", "«", "»"]
    # Accented Latin sits on Щ..я slots: é would show as «ы».
    assert ru_check.misdrawn("Покéмон", "Pokemon", CMAP) == {"é": "ы"}
    # Bytes kept from the English source and Latin look-alikes are fine.
    assert ru_check.misdrawn("âÁОткрыть дверь?", "âÁWould you like to open the door?", CMAP) == {}
    assert ru_check.misdrawn("PC и HP", "PC", CMAP) == {}


def test_texts_records_are_canonical(translation):
    # What scripts/ru_edit.py writes back for an untouched entry is what is there.
    for record in translation.entries:
        assert ru_texts.text_record(translation.entry(record["id"])) == translation.texts[record["id"]]


def test_assembled_document_keeps_injection_order(translation):
    document = translation.document()
    assert [entry["id"] for entry in document["entries"]] == [record["id"] for record in translation.entries]
    assert len({entry["id"] for entry in document["entries"]}) == len(document["entries"])


def test_move_names_fit_the_battle_move_window(shown):
    from patches.ru.font import _small_width_table

    widths = _small_width_table()
    for entry, value in shown.values():
        if entry["category"] == "move_names":
            encoded = CMAP.encode(value).removesuffix(b"\xff")
            # B_WIN_MOVE_NAME_* print FONT_SMALL into 8-tile (64-pixel) windows.
            assert sum(widths[byte] for byte in encoded) <= 64, (entry["id"], value)


@pytest.mark.parametrize(
    ("category", "max_pixels", "max_rows"),
    [
        ("ability_descriptions", 191, 1),
        ("move_descriptions", 122, 6),
        ("mission_descriptions", 172, 3),
        ("pokedex_descriptions", 231, 3),
        ("mission_objectives", 202, 2),
    ],
)
def test_descriptions_fit_their_windows(shown, category, max_pixels, max_rows):
    checked = 0
    for entry, value in shown.values():
        if entry["category"] != category:
            continue
        checked += 1
        lines = [line for line in rows(value) if line]
        assert len(lines) <= max_rows, (entry["id"], value)
        assert max((text_pixel_width(line, CMAP) for line in lines), default=0) <= max_pixels, (entry["id"], value)
        if category == "ability_descriptions":
            assert len(INJECTOR.encode_text(CMAP, value)) <= INJECTOR.ABILITY_DESCRIPTION_MAX_BYTES, entry["id"]
    assert checked


def test_glued_script_data_keeps_its_bytes_and_dialogue_is_its_own_entry(translation):
    for glued_id, (dialogue_id, operand) in GLUED_SCRIPT_DATA.items():
        glued = translation.records[glued_id]
        assert "ru" not in translation.texts[glued_id], glued_id
        assert "ru_fixed" not in translation.texts[glued_id], glued_id
        dialogue = translation.records[dialogue_id]
        offset = int(dialogue["address"], 16) - int(glued["address"], 16)
        assert 0 < offset <= 16, dialogue_id
        assert dialogue["category"] == "scripts"
        assert dialogue["pointer_sources"] == [operand]
        assert dialogue["byte_length"] == glued["byte_length"] - offset
        assert "ru" in translation.texts[dialogue_id], dialogue_id


def test_data_decoded_as_text_stays_original(translation):
    for entry_id in NOT_TEXT + FALSE_POINTER_TAILS:
        assert "ru" not in translation.texts[entry_id], entry_id
        assert "ru_fixed" not in translation.texts[entry_id], entry_id
        assert translation.texts[entry_id].get("note"), entry_id


def test_words_in_data_and_code_are_not_pointer_sources(translation):
    for entry_id, sources in NOT_SOURCES.items():
        record = translation.records[entry_id]
        assert record["pointer_sources"], entry_id
        assert not set(sources) & set(record["pointer_sources"]), entry_id


def test_message_box_pages_hold_at_most_two_plain_rows(translation):
    # The text printer does not scroll on a newline: a third row on a page is
    # drawn below the two-row box and never seen. \l scrolls, a blank row pages.
    for record in translation.entries:
        if record["category"] not in ("scripts", "pointer_texts", "battle_messages"):
            continue
        text = translation.texts[record["id"]]
        shown = text.get("ru_fixed") or text.get("ru")
        if not shown or "{FE}" in shown:  # {FE}{FE} blank rows: letters and credits windows
            continue
        english_rows = max(len(page.split("\n")) for page in re.split(r"\n\n|\\p", text["en"]))
        rows = max(len(page.split("\n")) for page in re.split(r"\n\n|\\p", shown))
        assert rows <= max(2, english_rows), (record["id"], shown)


def test_dialogue_missed_by_extraction_is_translated(translation):
    for entry_id, operands in ADDED_DIALOGUE.items():
        record = translation.records[entry_id]
        assert record["category"] == "scripts"
        assert record["pointer_sources"] == operands
        assert "ru" in translation.texts[entry_id], entry_id


def test_pokedex_unknown_fallback_stays_in_place_and_fits(shown):
    entry, value = shown["scr_1A357CC"]
    assert entry["no_relocation"] is True
    assert len(CMAP.encode(value)) <= entry["byte_length"]


def test_natures_keep_both_summary_pointer_tables(translation):
    natures = [record for record in translation.entries if record["category"] == "nature_names"]
    assert len(natures) == 25
    for index, record in enumerate(natures):
        assert record["pointer_sources"] == [f"0x{0x463E60 + 4 * index:X}", f"0x{0x1FE65F4 + 4 * index:X}"]


def test_battle_buffer_words_read_as_russian(translation):
    # \\35..\\38 print one of four words before «покемонов»/«покемоны».
    team = {
        "tbl_battle_messages_00004_A4C666": "твоих",
        "tbl_battle_messages_00003_A4C659": "вражеских",
        "tbl_battle_messages_00005_A4C66B": "Твои",
        "tbl_battle_messages_00002_A4C64C": "Вражеские",
    }
    for entry_id, word in team.items():
        assert translation.texts[entry_id]["ru"] == word
    # The stat-change buffer is adverb + verb: «резко » + «выросла!».
    assert translation.texts["tbl_battle_messages_00224_3FCB41"]["ru"] == "резко "
    assert translation.texts["tbl_battle_messages_00226_3FCB50"]["ru"] == "сильно "


def test_build_readback_flags_a_translation_overwritten_by_another_write():
    import build_ru

    def text(value):
        return CMAP.encode(value)

    rom = bytearray(b"\xff" * 0x100)
    rom[0x10:0x10 + len(text("Да"))] = text("Да")
    rom[0x40:0x40 + len(text("Нет"))] = text("Нет")
    rom[0x80:0x84] = (0x08000040).to_bytes(4, "little")
    document = {"entries": [
        {"id": "in_place", "category": "scripts", "address": "0x10", "pointer_sources": [],
         "original": '"Yes"', "translated": "Да"},
        {"id": "moved", "category": "scripts", "address": "0x20", "pointer_sources": ["0x80"],
         "original": '"No"', "translated": "Нет"},
        {"id": "patched", "category": "scripts", "address": "0x30", "pointer_sources": [],
         "original": '"Ok"', "translated": "Ладно"},
    ]}
    report = {"relocations": [{"id": "moved"}], "runtime_patch_entry_ids": ["patched"]}
    assert build_ru.readback_problems(document, bytes(rom), report) == []

    rom[0x11:0x13] = text("ой")[:2]
    problems = build_ru.readback_problems(document, bytes(rom), report)
    assert len(problems) == 1 and problems[0].startswith("in_place:")


def test_compact_translation_fixture_prefers_display_text_and_preserves_tokens():
    entries = json.loads(FIXTURE.read_text(encoding="utf-8"))["entries"]
    for entry in entries:
        assert INJECTOR.translation_for_injection(entry) == entry["translated_fixed"]
        assert semantic_token_counts(entry["translated_fixed"]) == semantic_token_counts(entry["translated"])
    broken = dict(entries[0], translated_fixed="Attacca!")
    with pytest.raises(ValueError, match="changes protected tokens"):
        INJECTOR.translation_for_injection(broken)


def test_store_roundtrip_writes_only_changed_files(tmp_path, translation):
    copy = tmp_path / "ru"
    (copy / ru_texts.TEXTS_NAME).mkdir(parents=True)
    (copy / ru_texts.ENTRIES_NAME).write_text(translation.entries_path.read_text(encoding="utf-8"), encoding="utf-8")
    for path in translation.texts_dir.glob("*.json"):
        (copy / ru_texts.TEXTS_NAME / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    store = ru_texts.Translation(copy)
    entry = store.entry("scr_1A7137")
    entry["translated"] = "Мне больше нечего сказать!\nТы теперь ПРОФЕССОР!"
    store.update(entry)
    written = store.save()
    assert [path.name for path in written] == ["pointer_texts.json"]
    assert ru_texts.Translation(copy).texts["scr_1A7137"]["ru"] == entry["translated"]
