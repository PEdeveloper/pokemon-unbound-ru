# Extraction Model

Read this before changing extractor tables, pointer predicates, categories, IDs, or entry metadata.

## Baseline

- Expected source ROM MD5: `9cad8e771940e7f7094d13911552cef0`.
- Healthy baseline: `24,870` unique-address entries, including `11,495` `scripts`, `3,652` `pointer_texts`, `82`
  `mission_descriptions`, `85` `mission_names`, and `14` `plain_scripts`.
- `translation/ru/entries.json` started from this output and is curated by hand (false entries kept untranslated
  with a `note`, dialogue the extractor misses added), so a fresh extraction never matches it exactly. Bring a
  newly proven string into the translation as one record; do not regenerate `entries.json`.
- ROM offsets use `0x...`; GBA pointers are little-endian `0x08000000 + ROM offset`.
- Use `lib/pcs_text.py` for every decode/encode operation.

## Source Order

`001_extract_unbound_text.py` merges sources in this order:

1. Fixed slots through `FixedTable`.
2. Sequential terminated strings through `SequentialTable`.
3. Structured pointer arrays through `PointerTable`.
4. Explicit `MANUAL_TEXT_TABLES` addresses.
5. Narrow `MANUAL_TEXT_RANGES` PCS banks.
6. Script and vetted structured pointers in `scan_pointer_texts`.
7. Strict aligned GBA pointers accepted by language/data-noise filters.
8. `POST_POINTER_MANUAL_TEXT_RANGES`.
9. Duplicate-address merge: specific ownership wins and all pointer sources survive.
10. Optional orphan scan, used as audit evidence only.

## Entry Contract

- `id`: address-stable; scripts use `scr_<ROMADDR>`, tables/manual entries use
  `tbl_<category>_<table_index>_<ROMADDR>`.
- `category`: choose the closest existing category; add one only when ownership or downstream behavior differs.
- `address`: uppercase hexadecimal ROM offset.
- `original`: lossless PCS text including engine tokens and layout markers.
- `byte_length`: original span/slot capacity.
- `is_pointer_based`: true only for a usable pointer owner.
- `pointer_sources`: exact GBA-pointer source offsets, possibly empty.
- `table_name` and `table_index`: structured/manual ownership metadata.
- `no_relocation`: only for known fragile pointer-source ranges.

Downstream filtering, resume state, controlfix, maps, and injection depend on this contract.

## Special Cases

- There are 293 ability names but only the first 255 ability-description pointers decode as valid text. Do not extend
  the description table to the name count.
- `plain_scripts` are full-screen text and later require plain line breaks, not dialogue continuation controls.
- High-bank pointer sources in `0x1E00000-0x1F00000` and `0x1FB0000-0x1FC0000` can target the dedicated
  `0x1EE0000-0x1FB0000` text bank.
- Mission titles use the exact `loadpointer 0, title; call mission_handler` signature. Hero/Heroine variants explain
  85 titles for 84 missions; two side missions reuse description records.
- `NO_RELOCATION_POINTER_SOURCE_RANGES` marks fragile routine text. Do not make these entries relocatable merely to fit
  longer translations.
- Some regions start with up to 16 bytes of movement or script data (`applymovement` scripts like `02 FE`, `goto_if`
  targets `68 02`) and decode as text running into the dialogue stored after them. `scan_pointer_texts` rejects such
  a candidate when a loadword/trainerbattle operand loads prose inside it and the bytes before hold no letters and no
  `FC`/`FD`/`FF`; the dialogue becomes `scr_<its address>` (a dialogue loaded only by `trainerbattle` inherits
  extraction this way). Writing the region start would corrupt NPC movement or script branches. The glued regions
  stay in the translation untranslated, with a `note` naming the dialogue entry.
- `trainerbattle` (all FireRed and CFRU types, see `lib/script_operands.py`) and `bufferstring` text operands are
  script sources only in the high script bank `0x1E00000-0x1F00000`, where Unbound keeps its live scripts. The
  same commands in older banks mostly belong to dead Unbound 1.x/FireRed trainers. Before this rule about 640 live
  trainer lines and buffered words were extracted only when an unrelated aligned pointer happened to hit them, and
  six aligned pointers from graphics data became false entries in the middle of such lines. `bufferstring` accepts
  string vars 0-10: CFRU adds vars past FireRed's 0-2, and Unbound buffers ingredient lists and alternative lines
  into 5, 6, 8 and 10 (printed as `\\07`...`\\0C`).
- Known gap: a few live `message`/`loadpointer` operands sit in older banks (`scr_7710F1`, reached from a map
  object script). A static walk of the map scripts proves liveness: gMapGroups at `0xB70498`, every group pointer
  XORed with `0x00B749DE`; Unbound's opcodes `0x81` and `0x8A` are 1-byte commands. Add such strings to the
  translation one by one; old-bank copies of current lines (`Choose your skin tone.` at `0x8CEAD9`) are dead.
- Data decoded as text: random-letter runs in graphics, 0x00 "spaces", Thumb code reached through `callasm`, and
  aligned "pointers" in graphics or tables that land on a string's middle. They show as English without known words,
  a start not after `FF`/padding/a pointer word, or a source without neighbouring pointers, code or a script opcode.
  Writing them rewrites ROM data, so the translation keeps them untranslated with a `note`
  (`tests/test_ru_translation.py` lists them) and `scripts/build_ru.py` reads every written string back.
- The aligned scan also attaches false extra sources to real dialogue: words in graphics, two script commands read
  as one word, call/goto operands. Relocation rewrote them in the first Russian release (two broken `setflag`
  scripts). `scripts/build_ru.py` now proves every rewritten source (`scripts/ru_sources.py`); keep proofs strict.
- CFRU battle scripts print their own strings with `setword BATTLE_STRING_LOADER, text` (`FA 20 E0 03 02` and the
  pointer) before `printstring 0x184`. The operand is a text source at any byte offset (`is_battle_string_loader_operand`);
  loader-only targets are `pointer_texts` like their aligned siblings, and a bare-buffer string with one word
  (`"\\13’s \\00\n\\01"`) is accepted. Before this rule only the aligned quarter was found: 176 battle strings kept their
  English bytes, and 29 extracted ones missed the operand, so their relocated translations were never printed. One
  string is the tail of another (`"\\0F can’t use the move!"` inside `"But \\0F can’t use the move!"`): it is its own
  entry with `shared_tail_of`, and the injector always relocates it.
