"""Show the Pokédex category without the " Pokémon" suffix.

FireRed's Pokédex page prints the species category followed by the string at
0x415F8F (" Pokémon", referenced once, from the literal pool at 0x1058C0). A
Russian category put before «Покемон» reads as a calque («Летуч. мышь
Покемон»), and about a seventh of the categories are adjectives, so putting
«Покемон-» in front does not work either («Покемон-легендарный»). The category
stands alone instead: the suffix becomes an empty string.
"""
from __future__ import annotations

SUFFIX_OFFSET = 0x415F8F
SUFFIX_ENTRY_ID = "scr_415F8F"
ENGLISH = bytes.fromhex("00cae3df1be1e3e2ff")  # " Pokémon" and its terminator


def apply(context):
    current = bytes(context.rom[SUFFIX_OFFSET : SUFFIX_OFFSET + len(ENGLISH)])
    if current not in (ENGLISH, b"\xff" + ENGLISH[1:]):
        raise ValueError(f"Pokédex category suffix at 0x{SUFFIX_OFFSET:X} is {current.hex(' ')}")
    if not context.dry_run:
        context.rom[SUFFIX_OFFSET] = 0xFF
    context.handled_entry_ids.add(SUFFIX_ENTRY_ID)
    return {"kind": "russian_pokedex_category", "writes": 1, "suffix": f"0x{SUFFIX_OFFSET:X}"}
