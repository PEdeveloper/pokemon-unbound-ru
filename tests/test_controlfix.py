from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.helpers import load_script_module

controlfix = load_script_module("004_controlfix_translations.py", "controlfix_under_test")


def _args(**overrides):
    values = {
        "no_wrap": False,
        "wrap_width": 12,
        "description_wrap_width": 12,
        "move_description_max_pixels": 122,
        "ability_description_max_pixels": 191,
        "ability_description_max_lines": 1,
        "ability_description_max_chars": 34,
        "pokedex_description_wrap_width": 43,
        "pokedex_description_max_lines": 3,
        "pokedex_description_max_total": 124,
        "mission_objective_wrap_width": 35,
        "mission_objective_max_lines": 2,
        "mission_objective_max_total": 65,
        "mission_description_max_pixels": 172,
        "mission_description_max_lines": 3,
        "item_description_wrap_width": 14,
        "item_description_max_lines": 3,
        "plain_script_max_pixels": 0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_repair_control_sequences_restores_required_prefix_tokens():
    original = "[black]Hello [player]!"
    translated = "Ciao [player]!"

    fixed, changed = controlfix.repair_control_sequences(translated, original)

    assert changed
    assert fixed == "[black]Ciao [player]!"
    assert controlfix.controls_match(fixed, original)


def test_repair_control_sequences_aligns_surplus_and_reordered_tokens():
    source = "[green][buffer1][red]\\nDone."
    translated = "[green][red][buffer1][red] Done."

    fixed, changed = controlfix.repair_control_sequences(translated, source)

    assert changed
    assert fixed == "[green][buffer1][red] Done."
    assert controlfix.controls_match(fixed, source)

    source = "[green]Route 10 [blue]has a cave."
    translated = "На [green]Маршруте 10 [blue]есть пещера."
    fixed, changed = controlfix.repair_control_sequences(translated, source)

    assert not fixed.startswith("[green][green]")
    assert not changed
    assert controlfix.controls_match(fixed, source)


def test_normalize_and_repair_common_control_damage():
    assert controlfix.normalize_braced_controls("{[black]}Ciao {\\btn01}") == "[black]Ciao \\btn01"
    assert controlfix.repair_split_controls("\\nqoCiao\\pqc") == "\\qoCiao\\qc"
    assert controlfix.fix_apostrophes("l'amico d{B4}oro") == "l{B4}amico d{B4}oro"


def test_paragraph_before_indonesian_k_is_not_pokemon_glyph():
    fixed = controlfix.normalize_actual_layout_breaks("Pertama.\n\nkamu lanjut.")

    assert fixed == "Pertama.\\pnkamu lanjut."
    assert controlfix.Charmap(target_lang="id").encode(fixed) == controlfix.Charmap(
        target_lang="id"
    ).encode("Pertama.\n\nkamu lanjut.")


def test_paragraph_before_italian_n_preserves_first_letter():
    fixed = controlfix.normalize_actual_layout_breaks(
        "ottenere il pacco\n\nnecessario per la missione"
    )

    assert fixed == "ottenere il pacco\\pnnecessario per la missione"
    assert controlfix.Charmap(target_lang="it").encode(fixed) == controlfix.Charmap(
        target_lang="it"
    ).encode("ottenere il pacco\n\nnecessario per la missione")


def test_remove_excess_dynamic_name_keeps_possessive_position():
    fixed, changed = controlfix.remove_excess_name_tokens(
        "[player]PC di [player]", "[player]’s PC"
    )
    rival_fixed, rival_changed = controlfix.remove_excess_name_tokens(
        "[rival]Casa di [rival]", "[rival]’s house"
    )

    assert changed and rival_changed
    assert fixed == "PC di [player]"
    assert rival_fixed == "Casa di [rival]"


def test_pokedex_category_keeps_only_category_text():
    assert controlfix.normalize_pokedex_category("Pokémon Ratto") == ("Ratto", True)
    assert controlfix.normalize_pokedex_category("Ratto Pokémon") == ("Ratto", True)
    assert controlfix.normalize_pokedex_category("Ratto") == ("Ratto", False)


def test_short_battle_fragments_preserve_assembly_spaces():
    sharp, sharp_changed = controlfix.restore_short_battle_fragment_spacing(
        "di molto", "sharply ", {"category": "battle_messages"}
    )
    little, little_changed = controlfix.restore_short_battle_fragment_spacing(
        "poco!", " little!", {"category": "battle_messages"}
    )

    assert sharp_changed and little_changed
    assert sharp + "aumenta!" == "di molto aumenta!"
    assert little == " poco!"

    modifier, modifier_changed = controlfix.restore_short_battle_fragment_spacing(
        "di molto ",
        "sharply ",
        {"id": "tbl_battle_messages_00224_3FCB41", "category": "battle_messages"},
    )
    assert modifier_changed
    assert "aumenta" + modifier + "!" == "aumenta di molto!"

    # Russian keeps the English order: adverb, then the verb buffer.
    russian, russian_changed = controlfix.restore_short_battle_fragment_spacing(
        " резко",
        "sharply ",
        {"id": "tbl_battle_messages_00224_3FCB41", "category": "battle_messages"},
        "ru",
    )
    assert russian_changed
    assert russian + "выросла!" == " резко выросла!"


def test_wrap_translation_uses_dialogue_layout_for_scripts():
    wrapped, changed, long_words, skipped = controlfix.wrap_translation(
        "uno due tre quattro cinque sei",
        {"category": "scripts"},
        "Hello",
        _args(wrap_width=12),
        {"scripts"},
    )

    assert changed
    assert not skipped
    assert long_words == 0
    assert wrapped == "uno due tre\nquattro\\lcinque sei"


def test_russian_prologue_layout_keeps_fullscreen_pages_within_row_budget():
    expected_rows = {
        "scr_8CE9CB": 8,
        "scr_1C5A04": 3,
        "scr_8CEA72": 3,
        "scr_1F0F5A6": 8,
        "scr_1F0F64D": 6,
        "scr_1F0F6FA": 7,
        "scr_1F0F79C": 3,
    }

    for entry_id, row_count in expected_rows.items():
        text = controlfix.RUSSIAN_PLAIN_SCRIPT_LAYOUTS[entry_id]
        assert len(text.split("\\n")) == row_count
        assert controlfix.controls_match(text, "But first\\\\.") if entry_id.endswith("79C") or entry_id.endswith("EA72") else True


def test_plain_scripts_can_wrap_by_original_pixel_budget():
    source = "Welcome to Pokémon Unbound!\\n\\nBefore you begin playing, please\\nbe aware that this is a non-profit"
    translated = "Добро пожаловать в Pokémon Unbound! Прежде чем начать играть, пожалуйста, знай, что это некоммерческая фанатская игра."

    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        translated,
        {"category": "plain_scripts"},
        source,
        _args(plain_script_max_pixels=180),
        {"plain_scripts"},
        controlfix.Charmap(target_lang="ru"),
    )

    assert changed
    assert not skipped
    budget = controlfix.original_line_pixel_budget(source, controlfix.Charmap(target_lang="ru"))
    assert max(
        controlfix.text_pixel_width(line, controlfix.Charmap(target_lang="ru"))
        for line in wrapped.splitlines()
    ) <= budget
    assert "Добро пожаловать в Pokémon Unbound!" not in wrapped


def test_wrap_translation_uses_plain_line_breaks_for_plain_scripts_and_descriptions():
    plain_wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        "uno due tre quattro cinque sei sette",
        {"category": "plain_scripts"},
        "Line one\nLine two",
        _args(wrap_width=12),
        {"plain_scripts"},
    )

    assert changed
    assert not skipped
    assert "\\l" not in plain_wrapped
    assert plain_wrapped.splitlines() == ["uno due tre", "quattro", "", "cinque sei", "sette"]

    item_wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        "cura ogni problema di stato del pokemon",
        {"category": "item_descriptions"},
        "Item description",
        _args(item_description_wrap_width=14, item_description_max_lines=0),
        {"item_descriptions"},
    )

    assert changed
    assert not skipped
    assert "\\l" not in item_wrapped
    assert item_wrapped == "cura ogni\nproblema di\nstato del\npokemon"


def test_move_descriptions_use_french_observed_pixel_width():
    narrow_text = "iiii iiiii iiiii iiiii iiiii"
    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        narrow_text,
        {"category": "move_descriptions"},
        "Move description",
        _args(move_description_max_pixels=122),
        {"move_descriptions"},
    )

    assert not changed
    assert not skipped
    assert wrapped == narrow_text
    assert controlfix.visible_width(wrapped) > 24

    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        "MMMMM MMMMM MMMMM MMMMM",
        {"category": "move_descriptions"},
        "Move description",
        _args(move_description_max_pixels=60),
        {"move_descriptions"},
    )
    assert changed
    assert not skipped
    assert max(map(controlfix.text_pixel_width, wrapped.splitlines())) <= 60


def test_ability_descriptions_use_original_rom_one_line_pixel_budget():
    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        "Potenzia le mosse Folletto.",
        {"category": "ability_descriptions"},
        "Ability description",
        _args(),
        {"ability_descriptions"},
    )

    assert not changed
    assert not skipped
    assert len(wrapped.splitlines()) == 1
    assert max(map(controlfix.text_pixel_width, wrapped.splitlines())) <= 191

    with pytest.raises(ValueError, match="needs 2 rows"):
        controlfix.wrap_translation(
            "Le mosse Normali diventano di tipo Ghiaccio.",
            {"id": "ability-test", "category": "ability_descriptions"},
            "Ability description",
            _args(),
            {"ability_descriptions"},
        )

    full, changed, _long_words, skipped = controlfix.wrap_translation(
        "Le mosse Normali diventano di tipo Ghiaccio.",
        {
            "id": "ability-test",
            "category": "ability_descriptions",
            "translated_fixed": "Mosse Normali diventano Ghiaccio.",
        },
        "Ability description",
        _args(),
        {"ability_descriptions"},
    )
    assert not changed
    assert not skipped
    assert full == "Le mosse Normali diventano di tipo Ghiaccio."


def test_pokedex_description_uses_french_observed_three_line_budget():
    text = (
        "La composizione delle sue cellule è simile a quella delle molecole "
        "d{B4}acqua. Di conseguenza, quando si scioglie nell{B4}acqua, non può essere visto."
    )
    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        text,
        {"category": "pokedex_descriptions", "table_index": 133},
        "Source description",
        _args(),
        {"pokedex_descriptions"},
    )

    lines = wrapped.splitlines()
    assert changed
    assert not skipped
    assert len(lines) <= 3
    assert max(map(controlfix.visible_width, lines)) <= 43
    assert controlfix.visible_width(wrapped.replace("\n", " ")) <= 124
    # The layout fitter may remove a middle phrase when the fixed window is
    # genuinely too small, but it must never display an invented omission
    # marker as if the translation itself were missing.
    assert "..." not in wrapped


def test_mission_objective_uses_french_observed_shared_budget():
    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        "Guardati intorno nel Magazzino Vivill e trova un modo per entrare nel Centro di Comando!",
        {"category": "mission_objectives", "table_index": 37},
        "Look around Vivill Warehouse and find a way into the Command Centre!",
        _args(),
        {"mission_objectives"},
    )

    lines = wrapped.splitlines()
    assert changed
    assert not skipped
    assert len(lines) <= 2
    assert max(map(controlfix.visible_width, lines)) <= 35
    assert controlfix.visible_width(" ".join(lines)) <= 65


def test_mission_log_description_uses_up_to_three_pixel_bounded_lines():
    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        "Scopri i segreti dietro le misteriose tavolette di pietra!",
        {"category": "mission_descriptions", "table_index": 1},
        "Uncover the secrets behind the mysterious stone tablets!",
        _args(),
        {"mission_descriptions"},
    )

    lines = wrapped.splitlines()
    assert changed
    assert not skipped
    assert len(lines) <= 3
    assert max(map(controlfix.text_pixel_width, lines)) <= 172
    assert "..." not in wrapped


def test_mission_log_description_never_emits_scroll_or_page_controls():
    wrapped, _changed, _long_words, skipped = controlfix.wrap_translation(
        "Aiuta uno scienziato a conoscere i Pokémon che vivono nella Palude Cootes! Usa il DexNav per aiutarlo a catturarli tutti.",
        {"category": "mission_descriptions", "table_index": 4},
        "Help a scientist learn about the Pokémon living in Cootes Bog!",
        _args(),
        {"mission_descriptions"},
    )

    assert not skipped
    assert len(wrapped.splitlines()) <= 3
    assert "\\l" not in wrapped
    assert "\\p" not in wrapped
    assert max(map(controlfix.text_pixel_width, wrapped.splitlines())) <= 172


def test_menu_and_battle_layout_repairs():
    menu_text, menu_changed = controlfix.restore_compact_menu_line_breaks(
        "Sì No",
        "Yes\nNo",
        {"category": "menu_common"},
    )
    assert menu_changed
    assert menu_text == "Sì\nNo"

    battle_text, battle_changed = controlfix.restore_battle_prompt_layout(
        "Cosa farà \\\\12?",
        "What will \\\\12 do?",
        {"id": "tbl_battle_messages_00412_3FE6D5"},
    )
    assert battle_changed
    assert battle_text == "Cosa farà\n\\\\12?"

    repaired, changed = controlfix.restore_battle_prompt_layout(
        "Cosa deve fare\\n\n\\\\12?",
        "What will\n\\\\12 do?",
        {"id": "tbl_battle_messages_00412_3FE6D5"},
    )
    assert changed
    assert repaired == "Cosa deve fare\n\\\\12?"


def test_russian_pokemon_menu_replaces_latin_special_glyph_with_word():
    entry = {"id": "tbl_menu_pokemon_00021_417242", "category": "menu_pokemon"}
    text, changed = controlfix.replace_russian_literal_special_words(
        r"Что сделать с этим \\pk\\mn?", entry, "ru"
    )

    assert changed
    assert text == "Что сделать с этим покемоном?"
    assert controlfix.controls_match(text, r"Do what with this \\pk\\mn?")


def test_russian_special_glyph_pairs_are_replaced_in_player_facing_menus():
    cases = {
        "tbl_menu_pokemon_00018_417337": ("\\\\pk\\\\mn не должны совпадать.", "Покемоны не должны совпадать."),
        "tbl_menu_pokemon_00021_417242": ("Что сделать с этим \\\\pk\\\\mn?", "Что сделать с этим покемоном?"),
        "tbl_trainer_classes_00001_23E565": ("\\\\pk\\\\mn Тренер", "Тренер"),
        "tbl_trainer_classes_00097_23EA45": ("\\\\pk\\\\mn ПРОФ.", "ПРОФ."),
    }

    for entry_id, (value, expected) in cases.items():
        fixed, changed = controlfix.replace_russian_literal_special_words(
            value, {"id": entry_id}, "ru"
        )
        assert changed
        assert fixed == expected
        assert "\\\\pk" not in fixed


def test_mission_and_start_menu_labels_are_trimmed_to_width():
    mission_text, mission_changed = controlfix.trim_mission_name("Missione lunghissima", 8)
    start_text, start_changed = controlfix.compact_start_menu_label(
        "Impostazioni lunghissime",
        {"category": "start_menu_labels"},
        "Settings",
        13,
    )

    assert mission_changed
    assert mission_text == "Missione"
    assert start_changed
    assert start_text == "Impostazioni"


def test_setting_names_use_screen_pixel_width_not_character_count():
    text, changed = controlfix.trim_to_pixel_width("Opzioni generali", 93)
    assert not changed
    assert text == "Opzioni generali"

    text, changed = controlfix.trim_to_pixel_width("Opzioni generali estese", 93)
    assert changed
    assert text == "Opzioni generali"


def _pixel_args(budgets, rows=None, **overrides):
    """Argument namespace for the pixel-measured Russian layout mode."""
    values = {
        "layout_mode": "pixels",
        "target_lang": "ru",
        "source_pixel_budgets": budgets,
        "category_max_lines": rows or {},
    }
    values.update(overrides)
    return _args(**values)


def test_russian_game_settings_descriptions_use_two_pixel_rows():
    from lib.pcs_text import Charmap

    cmap = Charmap("ru")
    entry = {
        "id": "tbl_menu_game_settings_00018_1F4DE12",
        "category": "menu_game_settings",
        "table_index": 18,
    }
    args = _pixel_args({"menu_game_settings": 176})
    text = "Сложность головоломок в открытом мире."

    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        text,
        entry,
        "The difficulty of overworld puzzles.",
        args,
        {"menu_game_settings"},
        cmap,
    )

    assert changed and not skipped
    assert len(wrapped.splitlines()) == 2
    assert max(
        controlfix.text_pixel_width(line, cmap) for line in wrapped.splitlines()
    ) <= controlfix.MENU_SETTINGS_DESCRIPTION_MAX_PIXELS
    assert controlfix.entry_max_lines(entry, entry["id"], args) == 2

    # Short descriptions use the same dedicated two-row window; do not leave
    # them on one row merely because the sentence happens to fit.
    short_entry = {
        "id": "tbl_menu_game_settings_00013_1F4DD6D",
        "category": "menu_game_settings",
        "table_index": 13,
    }
    short, short_changed, _long_words, short_skipped = controlfix.wrap_translation(
        "Пропуск сюжетных сцен.",
        short_entry,
        "Skip certain story cutscenes.",
        args,
        {"menu_game_settings"},
        cmap,
    )
    assert short_changed and not short_skipped
    assert len(short.splitlines()) == 2
    assert " ".join(short.splitlines()) == "Пропуск сюжетных сцен."
    assert controlfix.is_menu_settings_description(short_entry)

    final_help_entry = {
        "id": "tbl_menu_game_settings_00048_1F4E214",
        "category": "menu_game_settings",
        "table_index": 48,
    }
    final_help, final_changed, _long_words, final_skipped = controlfix.wrap_translation(
        "Сохранить выбранное.",
        final_help_entry,
        "Save the selected settings.",
        args,
        {"menu_game_settings"},
        cmap,
    )
    assert final_changed and not final_skipped
    assert len(final_help.splitlines()) == 2
    assert controlfix.is_menu_settings_description(final_help_entry)

    assert not controlfix.is_menu_settings_description(
        {"id": "tbl_menu_game_settings_00013_1F4DCB2", "category": "menu_game_settings", "table_index": 13}
    )


def test_russian_dialogue_wraps_on_pixels_not_characters():
    """A 35-character Russian line is 210px wide and is clipped on screen."""
    from lib.pcs_text import Charmap

    cmap = Charmap("ru")
    text = "Тебе нужно найти вход в пещеру под водопадом на восточном берегу"

    wrapped, changed, _long_words, skipped = controlfix.wrap_translation(
        text,
        {"category": "scripts"},
        "You have to find the cave entrance",
        _pixel_args({"scripts": 204}),
        {"scripts"},
        cmap,
    )

    assert changed and not skipped
    rows = [row for row in controlfix.measurable_lines(wrapped) if row]
    assert rows, "the entry produced no rendered rows"
    assert max(controlfix.text_pixel_width(row, cmap) for row in rows) <= 204


def test_pointer_texts_keep_the_row_count_of_their_own_source_window():
    """Heuristic pointer text is drawn by windows of differing sizes."""
    from lib.pcs_text import Charmap

    cmap = Charmap("ru")
    original = '"A trick mat that\njumps when it is\nstepped on."'
    entry = {"category": "pointer_texts", "id": "scr_454A3C"}
    args = _pixel_args({"pointer_texts": 207})

    assert controlfix.entry_pixel_budget(entry, original, args) < 120
    assert controlfix.entry_max_lines(entry, original, args) == 3

    wrapped, changed, _long_words, _skipped = controlfix.wrap_translation(
        "Коврик-обманка: подпрыгивает, когда на него наступают.",
        entry,
        original,
        args,
        {"pointer_texts"},
        cmap,
    )
    assert changed
    assert controlfix.source_page_rows(wrapped) <= 3


def test_rows_carrying_a_runtime_buffer_are_not_measured():
    """A buffer expands in-game, so its row proves nothing about the window."""
    assert controlfix.measurable_lines("[buffer1] упал!\nОн ранен!") == ["Он ранен!"]
    assert controlfix.measurable_lines("\\\\13 упал!\nОн ранен!") == ["Он ранен!"]
    assert controlfix.measurable_lines("Бой\\CC1338Сумка") == []


def test_fixed_slot_values_are_laid_out_without_growing_the_slot():
    """translated_fixed replaces translated on screen and needs layout too."""
    from lib.pcs_text import Charmap

    cmap = Charmap("ru")
    entry = {
        "category": "item_descriptions",
        "id": "tbl_item_descriptions_00080_3DA007",
        "translated": "Вызывает песчаную бурю.",
        "translated_fixed": (
            "Пять ходов бушует песчаная буря. Вредит всем типам, кроме камня."
        ),
    }
    original = '"Summons a sandstorm that lasts for\nfive turns. It damages all\ntypes."'
    args = _pixel_args({"item_descriptions": 200})

    fixed = controlfix.repair_fixed_translation(
        entry, original, args, {"item_descriptions"}, cmap
    )

    assert fixed is not None
    assert cmap.byte_length(fixed) <= cmap.byte_length(entry["translated_fixed"])
    assert max(
        controlfix.text_pixel_width(row, cmap)
        for row in controlfix.measurable_lines(fixed)
    ) <= 200


def test_latin_languages_keep_the_character_budget():
    """Latin-script targets keep the character-count wrap; pixel mode is for Russian."""
    wrapped, changed, _long_words, _skipped = controlfix.wrap_translation(
        "uno due tre quattro cinque sei",
        {"category": "scripts"},
        "Hello",
        _args(wrap_width=12),
        {"scripts"},
    )
    assert changed
    assert wrapped == "uno due tre\nquattro\\lcinque sei"
