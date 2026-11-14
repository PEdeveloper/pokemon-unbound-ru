# AGENTS.md

## Session Mode

Start every new session in `/caveman ultra` mode.

## Project

The Russian translation of Pokémon Unbound by team P.E., with the toolchain that builds it. The toolchain comes from
[Simopich/unbound-translator](https://github.com/Simopich/unbound-translator) (MIT); this repository keeps only the
Russian translation. Human docs are in Russian (`README.md`, `translation/ru/README.md`).

- Source ROM: `rom/unbound.gba`, English Pokémon Unbound v2.1.1.1, MD5 `9cad8e771940e7f7094d13911552cef0`. ROMs,
  saves, built ROMs and `.env` are private: never commit, upload or release them. Releases ship one BPS patch.
- Windows, macOS and Linux with Python 3.10+. The build uses only the standard library; tests need `pytest`.
- Use the PCS codec in `lib/pcs_text.py` (`Charmap("ru")`); no Meowth/HMA runtime dependencies.

## Commands

```bash
python scripts/build_ru.py                       # out/ru/unbound-ru.gba + unbound-ru.bps (needs the ROM)
python scripts/ru_find.py "text" [--en|--ru] [--regex] [--category C] [--untranslated] [--limit N]
python scripts/ru_edit.py ID ["new text"] [--file F] [--layout] [--full] [--remove] [--note "..."] [--dry-run]
python scripts/ru_check.py [--warnings]
python -m pytest
```

Pass text with backslash tokens (`\\07`, `\\13`) to `ru_edit.py` through `--file`: shells may eat backslashes.

## Layout

- `translation/ru/texts/*.json`: the wording, `{id: {"en", "ru"?, "ru_fixed"?, "note"?}}`. The source of truth.
- `translation/ru/entries.json`: technical records (address, pointer sources, byte length...), one per line; their
  order is the injection order. Curated output of `001`; never regenerate it.
- `scripts/ru_texts.py`: the store library. `scripts/ru_fix_tools.py`: `RuFixer` for scripted edits with layout
  and safety checks. `scripts/repage_ru_dialogue.py`: dialogue pagination used by both.
- `scripts/build_ru.py`: check, assemble, inject, splash, readback, pointer proof, BPS. `scripts/apply_ru_splash.py`
  and `patches/ru/splash/`: the "P.E. presents" splash.
- `scripts/ru_sources.py` + `translation/ru/verified_sources.json`: every pointer the build rewrites must be a proven
  text reference (script operand, Thumb literal pool, text table) or listed there with a reason.
- `patches/ru/*.py`: runtime ROM patches, one behavior per file (fonts, redrawn UI graphics, tables). Files starting
  with `_` are glyph data, not patches.
- `001`–`006` and `lib/`: the upstream pipeline (extract, prepare, LLM translate, controlfix, inject, decontrolfix).
- `glossaries/ru.json`: Unbound proper names. `resources/ru_pokemon_names.json` and `resources/ru_terms.json`:
  official Russian names.
- `.agents/skills/unbound-*`: task workflows. Use the matching skill instead of growing this file.

## Invariants

### Translation

- Change wording only in `translation/ru/texts/`, through `ru_edit.py`/`RuFixer` or careful hand edits followed by
  `ru_check.py`. Never edit `en`, `entries.json` order, or technical fields by hand.
- Keep every runtime token of `en` (`[player]`, `[bufferN]`, `\\13`, `\?00`, colors, `\CC..`, `\btn..`); reorder
  freely. `ru_check.py --warnings` lists deliberate token deltas; each needs a `note`.
- `ru_fixed` only for fixed-size slots, complete and with the same tokens as `ru`. Never cut meaning silently.
- Data decoded as text (graphics, tables, Thumb code, false pointers into a string's middle) stays untranslated with
  a `note`; `tests/test_ru_translation.py` lists those ids. Translating them corrupts the ROM. The same goes for
  false pointer sources of real text (words in graphics, bytes of script commands, call/goto operands): remove them
  from `entries.json`, never verify them.
- Message and battle boxes show two rows; a third `\n` row on a page is never seen. Continue with `\l` or a new page.
- The Russian font has no Latin beyond look-alikes (A B C E H K M O P T X...); accented Latin draws as Щ-я (`é` is
  «ы»); quotes are `\qo`/`\qc`; no «». `ru_check.py` rejects the rest.
- Terms and style: official Russian names; ОЗ, ПМ (HM), ТМ, Ящик, Кошель монет, Гардероб, АДМ, Зет-сила, Ур;
  «ты» in system text; the player may be a girl, so no gendered forms aimed at the player; buffer words
  («его»/«её», item names) are fixed, so rephrase the line around them; battle lines put the owner first with a
  colon, one battler name per row.

### Build And Injection

- Release builds come only from `scripts/build_ru.py`; it must report zero pointer mismatches, implausible pointers,
  overlaps, no-space skips, encode errors, truncations, ability compactions, a clean readback, and only proven
  rewritten pointers.
- `--allow-lossy-fit` and `--reclaim-script-slots` are not used for this translation.
- Target-language behavior goes in `patches/ru/`, never in shared scripts; patches validate original bytes, honor
  dry runs and claim the entry ids they own.

### Extraction

- Keep `001` lossless; prove the owning table, script operand or code reference before accepting a string.
- A new string reaches the translation as one hand-made record with exact pointer sources.

## Verification

- Docs only: `git diff --check`.
- Python: `python -m py_compile <files>` and `python -m pytest`.
- Wording: `python scripts/ru_check.py`; with the ROM, `python scripts/build_ru.py`.
- Layout/token fixes: a focused regression test in `tests/`.
- Extraction changes: rerun `001` and explain every category-count delta.
- Runtime behavior: optional scripted mGBA tests (Lua), kept outside the repository.
- Preserve unrelated worktree changes; no destructive Git or file cleanup without permission.

## Task Skills

- `unbound-ru-editing`: find, edit and check Russian wording; neutralize data entries.
- `unbound-injection-qa`: build the ROM and audit relocation/map/readback safety.
- `unbound-runtime-patch`: ROM behavior or graphics that text cannot express.
- `unbound-text-extraction`: find and prove missing ROM text.
- `unbound-layout-controlfix`: controlfix layout rules and renderer budgets.
- `unbound-capacity-curation`, `unbound-relocation-compaction`: fit text into slots or free space.
- `unbound-translation-run`: the LLM translation pipeline (003).
- `unbound-debug-build`: focused test ROMs.
- `unbound-release-pipeline`: the GitHub release workflow.
- `unbound-docs-sync`: keep docs and skills aligned.

## Release Contract

`.github/workflows/release.yml` runs on a manual dispatch or a `v*` tag. It downloads the English ROM from the secret
`UNBOUND_ENGLISH_ROM_URL`, verifies its MD5, runs `python scripts/build_ru.py` and publishes only
`out/ru/unbound-ru.bps`. It never uploads a ROM.
