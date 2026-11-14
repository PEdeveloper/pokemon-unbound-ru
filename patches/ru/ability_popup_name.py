"""Show the bare Pokémon name on the ability pop-up.

CFRU's ability pop-up prints "<name>'s" over the ability name: the routine
at 0x089A8F40 copies the nickname, appends a right quote (0xB4) and, unless
the name ends in S/s, an "s" (0xE7). In the Russian charmap 0xE7 is «с», so
the box read «Тапу Коко`с». Russian has no such possessive; the box shows the
name alone above the ability.

The patch makes the end-of-string pointer the end of the name and jumps to
the terminator store, skipping the quote and the "s":

    089A8F44  movs r2, #0xB4  ->  adds r2, r3, #0   (r2 = end of the name)
    089A8F46  strb r2, [r3]   ->  b 0x089A8F58      (movs r3, #0xFF; strb r3, [r2])
"""
from __future__ import annotations

PATCH_OFFSET = 0x9A8F44
ORIGINAL = bytes.fromhex("b4221a705a1ccd2904d0e72902d0e7225a709a1c")
PATCH = bytes.fromhex("1a1c07e0")


def apply(context):
    current = bytes(context.rom[PATCH_OFFSET : PATCH_OFFSET + len(ORIGINAL)])
    if current != ORIGINAL:
        raise ValueError(f"ability pop-up name code at 0x{PATCH_OFFSET:X} is {current.hex(' ')}")
    if not context.dry_run:
        context.rom[PATCH_OFFSET : PATCH_OFFSET + len(PATCH)] = PATCH
    return {"kind": "russian_ability_popup_name", "writes": 1, "code": f"0x{PATCH_OFFSET:X}"}
