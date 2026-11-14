---
name: unbound-debug-build
description: Build a focused Pokemon Unbound test ROM from selected ids or categories of the Russian translation. Use for rapid menu/UI checks or isolating a corruption/freeze to a subset of strings; do not use for release artifacts or capacity failures.
---

# Unbound Debug Build

The full build (`python scripts/build_ru.py`) takes about a minute and is usually the right test. Use a focused
build only to isolate a problem: inject a subset of the assembled translation and compare behavior.

## Workflow

1. Assemble the translation: run `python scripts/build_ru.py` once, or in Python
   `ru_texts.Translation().document()`.
2. Write a subset to `out/debug-texts.json`: keep the selected entries translated and set every other entry's
   `translated` to its English (`strip_hma_quotes(original)`) so the injector leaves it alone. Keep the order of
   `entries.json`.
3. Inject:

```bash
python 005_hybrid_injector.py rom/unbound.gba out/debug-texts.json -o out/debug-unbound-ru.gba --target-lang ru --map-output out/debug-map.json
python scripts/apply_ru_splash.py out/debug-unbound-ru.gba
```

Runtime patches (fonts, graphics) always apply with `--target-lang ru`; without them Cyrillic is unreadable.

## Rules

Never modify or overwrite the source ROM. Keep debug artifacts under `out/debug-*`. State which ids/categories the
focused build does not cover; relocation addresses differ from the full build.

## Verification

- Injector counters are zero (pointer mismatches, encode errors, truncations).
- Inspect the map for the selected entries. Report ROM and map paths.
