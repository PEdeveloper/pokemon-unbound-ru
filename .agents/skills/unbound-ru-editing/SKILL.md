---
name: unbound-ru-editing
description: Find, rewrite, lay out, check, or neutralize Russian strings of the Pokémon Unbound translation in translation/ru/. Use for wording fixes, typos, terminology, overflowing or badly paged text, token/buffer grammar, ru_fixed values, untranslated lines, or data entries that must stay untranslated; use unbound-injection-qa for build/map problems and unbound-runtime-patch for graphics or code.
---

# Unbound Russian Editing

The wording lives in `translation/ru/texts/*.json` (`{id: {"en", "ru"?, "ru_fixed"?, "note"?}}`); the technical
records in `translation/ru/entries.json` are not edited. Format: `translation/ru/README.md`.

## Workflow

1. Find the entry: `python scripts/ru_find.py "text"` (`--en`, `--ru`, `--regex`, `--category`, `--untranslated`).
   For an in-game screen, search a distinctive English or Russian word; the ID is `scr_<address>` or
   `tbl_<table>_<n>_<address>`.
2. Show it: `python scripts/ru_edit.py ID` prints the English and Russian rows with pixel widths and the window limit.
3. Rewrite: `python scripts/ru_edit.py ID "текст"`. It lays the text out for the entry's window, repaginates
   dialogue, and refuses lost words, changed tokens, unencodable characters and slot overflow. Use `--layout` to
   keep your own breaks, `--full` for `ru` of an entry that also has `ru_fixed`, `--file F` for text with
   backslashes, `--dry-run` to preview, `--remove` to restore English, `--note` to explain.
4. For many entries, write a script on `scripts/ru_fix_tools.py` (`RuFixer`: `rewrite`, `substitute`, `layout`,
   `save`; `ValueEditor.set_exact` for exact values) instead of hand-editing dozens of records.
5. Check: `python scripts/ru_check.py --warnings`, `python -m pytest tests/test_ru_translation.py`, and with the ROM
   `python scripts/build_ru.py`.

## Text Rules

- In JSON a backslash is doubled: `\\l` (scroll), `\\qo`/`\\qc` (quotes), `\\\\13` (battle buffer); `\n` is a row
  break and `\n\n` a new page. `ru_edit.py` and `ru_find.py` use the single form (`\l`, `\qo`, `\\13`).
- Message and battle boxes have two rows and do not scroll on a newline: a third `\n` row on a page is drawn below
  the box and never seen. Continue with `\l` or a new page (`ru_edit.py` without `--layout` does it; `RuFixer.rewrite`
  too, `RuFixer.layout` keeps text verbatim). Letters, the intro and credits use bigger windows and `{FE}` rows.
- Some categories are not wrapped by the layout engine (`move_learning`, `mission_log`): lay them out by hand with
  `--layout` and the window `ru_edit.py ID` prints.
- Keep every token of `en`. Buffers are filled with fixed word forms (`[buffer1]` = «его»/«её», an item name...):
  rephrase around them ("Получено: [buffer1]!"), never inflect them. Trace which script fills a buffer before
  rewriting a line that uses it.
- Font: Cyrillic plus look-alike Latin (A B C E H K M O P T X Y Z and lowercase pairs); other Latin is dropped,
  accented Latin draws as Щ-я, «» do not exist (use `\qo`/`\qc`), `—` and `ё` exist.
- Terms: official names (`resources/ru_terms.json`, `resources/ru_pokemon_names.json`), Unbound names from
  `glossaries/ru.json`; ОЗ, ПМ (HM), ТМ, Ящик, Кошель монет, Гардероб, АДМ, Зет-сила, Ур.
- Address the player with «ты» in system text and avoid gendered forms aimed at the player. Battle lines: owner
  first with a colon («Лукарио: Атака / резко выросла!»), one battler name per row.
- Fixed slots (move, item, ability names, classes): `ru` holds the full name, `ru_fixed` the form that fits; both
  must be natural. `ru_check.py` reports a value longer than its slot.

## Data That Is Not Text

If the English is nonsense (random letters, runs of spaces, accented junk) or starts in the middle of a word, the
entry is binary data or a false pointer. Do not translate it: remove `ru`/`ru_fixed`, add a `note`, add the id to
`NOT_TEXT` or `FALSE_POINTER_TAILS` in `tests/test_ru_translation.py`. Writing it would rewrite graphics, tables or
code; `build_ru.py` catches clobbered strings but not corrupted data.

## Stop Conditions

Stop and report instead of forcing a fit when meaning cannot fit the slot, a token would have to change, or the
problem is a missing extraction, a pointer, or a graphic (route to the matching skill).
