import importlib.util
import json
from pathlib import Path

import pytest

from lib.translation_glossary import (
    GlossaryError,
    GlossaryLimit,
    GlossaryTerm,
    TranslationGlossary,
    load_glossary,
    restore_glossary_placeholders,
)


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "llm_translate",
    ROOT / "003_llm_translate.py",
)
LLM_TRANSLATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LLM_TRANSLATE)


def test_russian_glossary_is_valid_and_has_unique_sources():
    glossary = load_glossary(ROOT / "glossaries" / "ru.json", expected_language="ru")
    sources = [term.source for term in glossary.terms]
    targets = {term.source: term.target for term in glossary.terms}

    assert len(sources) >= 700
    assert len(sources) == len(set(sources))
    assert targets["Borrius"] == "Борриус"
    assert targets["The Shadows"] == "Тени"
    assert targets["Insane"] == "Безумная"


def test_longest_glossary_match_wins_and_each_occurrence_is_protected():
    glossary = TranslationGlossary(
        "it",
        [
            GlossaryTerm("Borrius", "Borrius", "region"),
            GlossaryTerm("Tomb of Borrius", "Tomba di Borrius", "place"),
        ],
    )

    protected, replacements = glossary.protect(
        "Return to the Tomb of Borrius in Borrius."
    )

    assert protected == "Return to the ⟦glossary-1⟧ in ⟦glossary-2⟧."
    assert [row["target"] for row in replacements] == ["Tomba di Borrius", "Borrius"]
    assert restore_glossary_placeholders(protected, replacements) == (
        "Return to the Tomba di Borrius in Borrius."
    )


def test_glossary_placeholder_loss_is_rejected():
    replacements = [
        {
            "placeholder": "⟦glossary-1⟧",
            "source": "Jax",
            "target": "Jax",
            "kind": "character",
        }
    ]

    with pytest.raises(GlossaryError, match="expected 1, got 0"):
        restore_glossary_placeholders("Giacomo", replacements)


def test_controlfixed_apostrophe_bytes_satisfy_glossary_target():
    glossary = TranslationGlossary(
        "it",
        [GlossaryTerm("A Hero's Journey", "Il viaggio di un'eroina", "mission")],
    )

    assert glossary.missing_targets(
        "A Hero's Journey", "Il viaggio di un{B4}eroina"
    ) == []


def test_missing_targets_ignores_adjacent_rom_control_tokens(tmp_path):
    path = tmp_path / "it.json"
    path.write_text(
        json.dumps(
            {
                "language": "it",
                "terms": [
                    {"source": "Aklove", "target": "Aklove", "kind": "character"}
                ],
            }
        ),
        encoding="utf-8",
    )
    glossary = load_glossary(path, expected_language="it")

    assert glossary.missing_targets("Aklove", r"\qoAklove\qc") == []


def test_missing_targets_ignores_controlfixed_line_wrapping(tmp_path):
    path = tmp_path / "it.json"
    path.write_text(
        json.dumps(
            {
                "language": "it",
                "terms": [
                    {
                        "source": "Fall Badge",
                        "target": "Medaglia Autunno",
                        "kind": "feature",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    glossary = load_glossary(path, expected_language="it")

    assert glossary.missing_targets(
        "Fall Badge", "Medaglia\nAutunno"
    ) == []


def test_category_scoped_term_does_not_replace_same_named_ability():
    glossary = TranslationGlossary(
        "it",
        [
            GlossaryTerm(
                "Honey Gather",
                "Raccolta di miele",
                "mission",
                categories=("mission_names",),
            )
        ],
    )

    assert glossary.matches("Honey Gather", "ability_names") == []
    assert glossary.protect("Honey Gather", "mission_names")[0] == "⟦glossary-1⟧"


def test_limited_term_uses_compact_target_only_in_limited_category():
    term = GlossaryTerm(
        "Mission Log",
        "Missioni",
        "feature",
        full_target="Registro Missioni",
        limits=(
            GlossaryLimit(
                ("start_menu_labels",), 13, "visible_characters", True
            ),
        ),
    )
    glossary = TranslationGlossary("it", [term])

    _protected, menu_replacements = glossary.protect(
        "Mission Log", "start_menu_labels"
    )
    _protected, script_replacements = glossary.protect("Open Mission Log", "scripts")

    assert menu_replacements[0]["target"] == "Missioni"
    assert menu_replacements[0]["full_target"] == "Registro Missioni"
    assert script_replacements[0]["target"] == "Registro Missioni"


def test_llm_work_item_uses_glossary_and_restores_approved_italian():
    glossary = TranslationGlossary(
        "it",
        [GlossaryTerm("Frozen Heights", "Alture Ghiacciate", "place")],
    )
    data = {
        "entries": [
            {
                "id": "scr_test",
                "category": "scripts",
                "translation_source": "Welcome to Frozen Heights, [player-name-1]!",
                "semantic_token_placeholders": [
                    {"placeholder": "[player-name-1]", "token": "[player]"}
                ],
            }
        ]
    }

    work, already_translated, skipped_empty = LLM_TRANSLATE.build_work_items(data, glossary)
    item = work[0]

    assert already_translated == 0
    assert skipped_empty == 0
    assert item["text"] == "Welcome to ⟦glossary-1⟧, [player-name-1]!"
    assert LLM_TRANSLATE.validate_and_restore_semantic_tokens(
        work,
        ["Benvenuto ad ⟦glossary-1⟧, [player-name-1]!"],
    ) == ["Benvenuto ad Alture Ghiacciate, [player]!"]


def test_existing_translation_without_required_target_is_queued_for_refresh():
    glossary = TranslationGlossary(
        "it",
        [GlossaryTerm("Frozen Heights", "Alture Ghiacciate", "place")],
    )
    data = {
        "entries": [
            {
                "translation_source": "Welcome to Frozen Heights!",
                "translated": "Benvenuto a Frozen Heights!",
            },
            {
                "translation_source": "Return to Frozen Heights!",
                "translated": "Torna alle Alture Ghiacciate!",
            },
        ]
    }

    invalidated = LLM_TRANSLATE.invalidate_nonconforming_glossary_translations(
        data, glossary
    )

    assert invalidated == 1
    assert "translated" not in data["entries"][0]
    assert data["entries"][1]["translated"] == "Torna alle Alture Ghiacciate!"


def test_glossary_language_must_match_target(tmp_path):
    path = tmp_path / "fr.json"
    path.write_text(json.dumps({"language": "fr", "terms": []}), encoding="utf-8")

    with pytest.raises(GlossaryError, match="does not match target"):
        load_glossary(path, expected_language="it")
