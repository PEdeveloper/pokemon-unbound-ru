---
name: unbound-capacity-curation
description: Resolve Pokemon Unbound total free-space deficits and rigid fixed-slot fit failures through safe translation curation. Use when injector capacity is insufficient, no_relocation text exceeds its slot, ru_fixed is required, or ability/display limits fail; use unbound-relocation-compaction for bulk map-driven fitting of ordinary pointer-based relocations.
---

# Unbound Capacity Curation

Preserve a complete, natural translation while reducing encoded PCS size. This is editorial curation guided by
injector evidence, not lossy controlfix or automatic truncation.

## Inputs And Output

- Input: source ROM, `translation/ru/`, the failing `scripts/build_ru.py` output or `ru_check.py` errors, and the
  category scope.
- Output: edited `ru`/`ru_fixed` values in `translation/ru/texts/`, a passing `build_ru.py`, and a concise review list.
- Work one category at a time; combine small categories up to roughly 1,000 entries.

## Workflow

1. Reproduce with `python scripts/ru_check.py` (slot overflows of fixed entries) and `python scripts/build_ru.py`,
   or run the injector with `--dry-run` on `out/ru/unbound-texts-ru.json`. Record missing entries/bytes, remaining
   free space, and every fixed/no-relocation error.
2. Select one failing category or rigid contract. Keep ids, English, the slot/display budget, and renderer context.
3. Rewrite with shorter natural syntax while keeping meaning, official terms, tokens and punctuation. Use
   `scripts/ru_edit.py ID "..." --dry-run` to see bytes and pixels before writing.
4. Abbreviate only after natural shortening fails, and only recognizably (`Роскошн. шар`). Never drop clauses,
   placeholders, gameplay facts or controls to fit.
5. For `no_relocation`, fixed-size and ability-description limits keep the full wording in `ru` and add a complete,
   token-safe `ru_fixed`.
6. Rerun `ru_check.py`, the tests and `build_ru.py`; iterate until the contract passes or the remaining deficit is
   quantified.

## Stop Conditions

Stop and report when meaning cannot fit naturally, a token would change, the failure is pointer ownership or
free-space logic, or a renderer needs a runtime patch. Never use `--allow-lossy-fit`.

## Verification And Report

- `build_ru.py` passes with zero missing candidates, truncations, ability compactions, pointer mismatches,
  implausible pointers, encode errors, and a clean readback.
- Compare token sets against `en`, not the previous Russian.
- Report category, entries reviewed/changed, bytes recovered, representative before/after wording, ROM/map paths.
