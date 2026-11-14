---
name: unbound-injection-qa
description: Build or audit the Russian Pokemon Unbound ROM and diagnose relocation safety. Use for build_ru.py failures, injector counters, free-space/map analysis, pointer mismatches, readback mismatches, corruption, freezes linked to relocated text, or in-place-versus-relocated behavior; use unbound-relocation-compaction for bulk ordinary relocation fitting and unbound-capacity-curation for total-capacity or rigid-slot failures.
---

# Unbound Injection QA

## Inputs And Output

- Input ROM `rom/unbound.gba` must match MD5 `9cad8e771940e7f7094d13911552cef0`.
- Input text is `translation/ru/`; `scripts/build_ru.py` assembles it into the controlfixed
  `out/ru/unbound-texts-ru.json` the injector reads.
- Output: `out/ru/unbound-ru.gba` (private), `out/ru/unbound-ru.bps`, `out/ru/hybrid-map-ru.json`. Never commit or
  release ROM files.

## Build

```bash
python scripts/build_ru.py
```

It runs `ru_check.py`, the injector (`005_hybrid_injector.py ... --target-lang ru --map-output ...`), the splash,
a readback of every translated string, and BPS creation. For a capacity or pointer preflight run the injector
directly with `--dry-run` on `out/ru/unbound-texts-ru.json`. Never use `--allow-lossy-fit`.

## Safety Model

- Generic writes begin only after every applied relocation candidate has a validated source and allocated destination.
  Candidates without space and oversized fixed slots stay unchanged and are reported, never truncated.
- PCS text is byte-addressable; alignment 1 is valid.
- `vetted_ff` destinations must remain inside `VETTED_FREE_SPACE_RANGES` and outside `FREE_SPACE_EXCLUDE_RANGES`.
- Runtime patches in `patches/ru/` run before generic writes and claim the entries they own
  (`runtime_patch_entry_ids` in the map); the generic writer skips those ids.
- `no_relocation` text must fit in place through complete token-safe wording, normally `ru_fixed`.
- Entries with `shared_tail_of` are always relocated: their bytes belong to another string.
- The readback (`readback_problems` in `scripts/build_ru.py`) follows every pointer source of a relocated entry, or
  the address of an in-place one, and compares the bytes with the encoded translation. A mismatch means two writes
  overlap; typical cause: a false pointer into another string's middle. Fix the data (neutralize the false entry),
  not the check.
- `--reclaim-script-slots` is not used for the Russian build.
- The pointer proof (`scripts/ru_sources.py`) runs on every source the build actually rewrote. Proven: table entries,
  script text operands (`loadpointer 0`, `message`, `messageautoscroll`, `trainerbattle`, `bufferstring`, the CFRU
  string loader), a Thumb `ldr` literal, or a table of text pointers at a regular stride. Anything else must be
  reviewed: a word inside graphics, the bytes of two script commands (`29 e2 08 | 29 f6 09` read as `0x09F62908`),
  or a call/goto operand is removed from `entries.json`; a real reference goes to
  `translation/ru/verified_sources.json` with the reason.

## Diagnosis

Inspect the map for input count, free/used/remaining bytes, relocated and deduplicated entries, pointer writes,
runtime patches, `missing_relocations`, `missing_fixed_slots`, skips and per-category no-space data. Trace suspicious
ids through their address, pointer sources, destination, storage kind and encoded size.

When a relocation rewrites a "pointer" that is really data (graphics, tables), the ROM breaks far from any text.
Check the source neighborhood: real sources sit in pointer tables, code literal pools (Thumb code before them),
script commands (`loadpointer`, `message`, `trainerbattle`, `bufferstring`) or the CFRU battle string loader
(`FA 20 E0 03 02`). Compare the built ROM with the source ROM at the source and target offsets.

Runtime checks are optional scripted mGBA tests (Lua) outside the repository; prefer static analysis.

## Success Criteria

`build_ru.py` finishes: zero pointer mismatches, implausible pointers, pointer overlaps, no-space skips, encode
errors, fixed/no-relocation truncations, ability compactions, missing relocations and fixed slots, "readback: every
translated string is intact" and "pointers: every rewritten pointer is a proven text reference". Report ROM, patch
and map paths with the decisive counts.
