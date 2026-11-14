---
name: unbound-layout-controlfix
description: Repair Pokemon Unbound translated controls and screen layout, or change the controlfix layout engine. Use for broken placeholders/tokens, quote bytes, wrapping, description limits, menu overflow, plain-script controls, battle grammar, or renderer budgets; do not use for extraction coverage, runtime ROM behavior, or relocation-capacity curation.
---

# Unbound Layout Controlfix

`004_controlfix_translations.py` owns token repair and renderer-specific layout. For Russian it lays text out by
pixel width (`PIXEL_LAYOUT_LANGS = {"ru"}`); Latin targets keep character-count wrapping.

## Russian Text

The Russian translation is already controlfixed and hand-tuned. Do not run 004 over the whole store: it would
rewrite manual layout. Single entries go through `scripts/ru_edit.py` / `RuFixer.layout`, which call 004's pixel
layout and `scripts/repage_ru_dialogue.py`, and refuse lost words or changed tokens. Change the engine itself only
with a focused fixture and test, then confirm with `ru_edit.py ID --dry-run` on affected entries that existing text
would not change unexpectedly.

For a new pipeline run (another language or a fresh LLM pass):

```bash
python 004_controlfix_translations.py out/unbound-texts-ru.json -o out/unbound-texts-ru-controlfix.json --source out/unbound-texts-prepared.json --target-lang ru --report out/controlfix-report.json
```

Use `006_decontrolfix_translations.py` before manually editing a controlfixed pipeline file, then rerun controlfix.

## Rules

- Preserve semantic/control tokens exactly: player/buffer placeholders, colors, `\CC*`, `\btn*`, `\pk`, `\mn`,
  `\qo`, `\qc`, raw `{B4}` bytes, and category-specific controls. Reordering is allowed only where token counts stay
  equal; deliberate deltas need a `note`.
- Normal `scripts` use dialogue `\n`, `\l`, and page controls. `plain_scripts` use plain line breaks; blank lines must
  not become dialogue prompt/scroll controls. In Russian text a real blank line is `{FE}{FE}`: two newline
  characters encode as a page prompt.
- Keep compact multi-row choices on separate rows. Do not flatten selectable labels.
- Measure with font metrics (`lib/gen3_font.py`, the Cyrillic advances in `patches/ru/font.py`), not character
  counts.
- Language-specific wording stays in the translation; runtime behavior goes to `patches/<language>/`.
- Compare mismatch ID sets before and after changes, not counts.
- Distinguish literal layout tokens from JSON newlines.

## Russian Budgets

Checked by `tests/test_ru_translation.py`:

- Dialogue box: 2 rows, about 203 px per row (`ru_edit.py` prints the limit per entry).
- Move names: 64 px in the small battle font. Move descriptions: 6 rows of 122 px.
- Ability descriptions: 1 row of 191 px and at most 35 encoded bytes (use `ru_fixed`).
- Pokédex descriptions: 3 rows of 231 px. Mission descriptions: 3 rows of 172 px. Mission objectives: 2 rows of
  202 px.
- Battle messages: one battler name per row; the battle window clips past 208 px.

## References

There is no official Russian FireRed. Use PokeAPI and Bulbapedia for official names, `resources/ru_terms.json` and
`glossaries/ru.json` for the settled terms. For renderer questions, read the ROM statically first; scripted mGBA
tests are a last check.

## Verification

Add a focused fixture/test for every layout or token bug, run `python -m pytest`, and rebuild with
`python scripts/build_ru.py` when the ROM is available.
