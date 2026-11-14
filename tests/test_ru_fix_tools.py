"""Layout tools behind scripts/ru_edit.py: sentence-aware pagination."""
from __future__ import annotations

import argparse
import sys

import pytest

from lib.pcs_text import Charmap
from tests.helpers import REPO_ROOT, load_script_module

sys.path.insert(0, str(REPO_ROOT / "scripts"))
ru_fix_tools = load_script_module("scripts/ru_fix_tools.py", "ru_fix_tools_under_test")


@pytest.fixture(scope="module")
def fixer():
    """A RuFixer with the layout machinery but no translation JSON."""
    tool = ru_fix_tools.RuFixer.__new__(ru_fix_tools.RuFixer)
    tool.controlfix = load_script_module("004_controlfix_translations.py", "ru_fix_controlfix_under_test")
    tool.repage = load_script_module("scripts/repage_ru_dialogue.py", "ru_fix_repage_under_test")
    tool.cmap = Charmap("ru")
    tool.originals = {}
    tool.wrap_args = argparse.Namespace(
        **ru_fix_tools.WRAP_ARGS,
        wrap_categories=tool.controlfix.DEFAULT_WRAP_CATEGORIES,
        source_pixel_budgets={},
        category_max_lines={},
    )
    return tool


def entry(original):
    return {"id": "scr_TEST", "category": "scripts", "original": original}


@pytest.mark.parametrize(
    ("word", "cost"),
    [
        ("легко!", 0.0),
        ("мелодия![pause]", 0.0),
        ("[buffer1].", 0.0),
        ("\\qo[buffer1].\\qc", 0.0),
        ("окном\\.", ru_fix_tools.PAUSE_COST),
        ("свои\\.\\CC0818", ru_fix_tools.PAUSE_COST),
        ("Проф.", None),
        ("и", None),
        ("[player]", None),
    ],
)
def test_sentence_end(word, cost):
    assert ru_fix_tools.sentence_end(word) == cost


def test_mid_sentence_page_break_is_detected():
    assert ru_fix_tools.is_mid_sentence_page_break("Привет! Обожаю шорты! Удобные, и\n\nносить легко!")
    assert not ru_fix_tools.is_mid_sentence_page_break("Привет! Обожаю шорты!\n\nУдобные, и носить легко!")
    # A full two-row page may run on; only a lone row that stops mid-sentence counts.
    assert not ru_fix_tools.is_mid_sentence_page_break("Здесь можно делать многое:\nобмениваться\n\nприветствиями.")


def test_two_row_reply_is_cut_where_the_english_turned_the_page(fixer):
    original = '"Hi!\nI like shorts!\n\nThey’re delightfully comfy and\neasy to wear!"'
    laid = fixer.paginate(entry(original), "Привет! Обожаю шорты! Удобные, и носить легко!")
    assert laid == "Привет! Обожаю шорты!\n\nУдобные, и носить легко!"


def test_sign_keeps_the_place_name_on_its_own_page(fixer):
    original = '"Tehl Town\n\nA town where it’s always Autumn."'
    laid = fixer.paginate(entry(original), "Город Тел. Здесь круглый год осень.")
    assert laid == "Город Тел.\n\nЗдесь круглый год осень."


def test_single_sentence_reply_merges_into_one_page(fixer):
    original = '"[player] played with the Wii.\n\nOkay!\nIt’s time to go!"'
    laid = fixer.paginate(entry(original), "Поиграв вдоволь в Вии, [player] решает: ладно, пора идти!")
    assert "\n\n" not in laid
    assert laid.count("\n") == 1


def test_long_sentence_is_split_without_losing_words(fixer):
    text = (
        "Это очень длинное предложение без единой точки которое никак не помещается "
        "ни в две ни в три строки окна и потому обязано переноситься на следующую "
        "страницу целиком сохраняя все свои слова до самого конца"
    )
    laid = fixer.paginate(entry('"One.\n\nTwo."'), text)
    assert fixer.repage.flatten(laid) == text
    for page in laid.split("\n\n"):
        assert len(ru_fix_tools.ROW_SPLIT_RE.split(page)) <= 3
