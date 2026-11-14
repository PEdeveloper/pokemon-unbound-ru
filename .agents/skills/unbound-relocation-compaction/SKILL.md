---
name: unbound-relocation-compaction
description: Compact ordinary pointer-based Pokemon Unbound translations that the injector relocates because they exceed their original PCS slots. Use for map-driven relocation batches, byte-budget shortening, parallel LLM curation with semantic review, and proving that only documented complete blocked strings remain relocated; use unbound-capacity-curation for exhausted free space, no_relocation, ru_fixed, or rigid display limits.
---

# Unbound Relocation Compaction

Fit relocated translations back into their original slots without losing meaning, official terminology, or engine
tokens. This is map-driven editorial curation, not truncation. Relocation itself is safe; compaction only matters
when free space runs low or a relocated string misbehaves.

## Byte Contract

- `byte_length` is the total slot capacity including the `0xFF` terminator.
- A value fits when `len(Charmap("ru").encode(text)) <= byte_length`.
- `Charmap.byte_length()` excludes the terminator; do not use it as the total size.
- Use a fresh map (`out/ru/hybrid-map-ru.json`) as the candidate list; it already excludes entries that fit.

## Workflow

1. Run `python scripts/build_ru.py` (or the injector `--dry-run` on `out/ru/unbound-texts-ru.json`); take the
   `relocations` ids as candidates; record relocation count/bytes and free space.
2. Build disjoint category-aware batches with id, category, English, current Russian, byte budget, encoded size and
   tokens.
3. Shorten with natural concise syntax first, official abbreviations only when necessary; list ids that cannot fit
   completely as blocked.
4. Run a second semantic pass over every batch: compare English, previous Russian and the shortened text; repair
   dropped clauses, weakened conditions, tone and unofficial terms.
5. Apply through `RuFixer` (`scripts/ru_fix_tools.py`): it lays out, checks tokens, encodability and slots, and
   writes only changed texts files.
6. Run `ru_check.py`, `pytest` and `build_ru.py`; compare relocation id sets before and after.

## Stop Conditions

Block and report rather than remove meaning, gameplay clauses, or tokens. Never use `--allow-lossy-fit`. Stop when
the failure is ownership/allocation logic, a rigid slot needing `ru_fixed`, or renderer behavior needing a patch.

## Verification And Report

- Remaining relocation ids are the documented blocked ids plus text that is simply longer by design.
- `build_ru.py` passes all counters and the readback.
- Report entries selected/changed/blocked, before/after relocation count and bytes, free bytes, representative
  fixes, test result, ROM and map paths.
