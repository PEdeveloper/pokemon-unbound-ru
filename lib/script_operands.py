"""Text operands of the event-script commands Unbound's scripts use.

Offsets count bytes from the command opcode. ``trainerbattle`` types 0-9 are
FireRed's; types 10-16 are the CFRU multi, two-opponent, tag and level-scaled
battles, with the layouts Unbound's own scripts use.
"""

from __future__ import annotations

GBA_POINTER_BASE = 0x08000000
TRAINERBATTLE = 0x5C
BUFFERSTRING = 0x85
MAX_STRING_VAR = 0x0A

# trainerbattle type -> offsets of its text operands (intro, defeat, "not
# enough Pokémon", and the second opponent's texts). Continuation-script
# operands (types 1, 2, 6 and 8) are not text and are left out.
TRAINERBATTLE_TEXT_OPERANDS = {
    0: (6, 10),
    1: (6, 10),
    2: (6, 10),
    3: (6,),
    4: (6, 10, 14),
    5: (6, 10),
    6: (6, 10, 14),
    7: (6, 10, 14),
    8: (6, 10, 14),
    9: (6, 10),
    10: (12, 16),
    11: (10, 14, 18, 22, 26, 30),
    12: (10,),
    13: (6, 10),
    14: (6, 10, 14),
    15: (6,),
    16: (10, 14, 18, 22, 26, 30),
}
_TRAINERBATTLE_TEXT_OFFSETS = sorted(
    {offset for offsets in TRAINERBATTLE_TEXT_OPERANDS.values() for offset in offsets}
)


def _is_rom_pointer(rom: bytes, offset: int) -> bool:
    if offset < 0 or offset + 4 > len(rom):
        return False
    value = int.from_bytes(rom[offset : offset + 4], "little")
    return GBA_POINTER_BASE <= value < GBA_POINTER_BASE + len(rom)


def is_trainerbattle_text_operand(rom: bytes, source: int) -> bool:
    """Whether ``source`` is a text operand of a well-formed ``trainerbattle``.

    Every text operand of the command must hold a ROM pointer, so a stray 0x5C
    byte near an unrelated pointer does not qualify.
    """
    for offset in _TRAINERBATTLE_TEXT_OFFSETS:
        start = source - offset
        if start < 0 or rom[start] != TRAINERBATTLE:
            continue
        operands = TRAINERBATTLE_TEXT_OPERANDS.get(rom[start + 1], ())
        if offset in operands and all(_is_rom_pointer(rom, start + operand) for operand in operands):
            return True
    return False


def is_bufferstring_text_operand(rom: bytes, source: int) -> bool:
    """Whether ``source`` is the text operand of ``bufferstring``.

    FireRed has string vars 0-2; CFRU adds more, and Unbound's scripts buffer
    into 5, 6, 8 and 10 too (printed as ``\\\\07``, ``\\\\08``, ``\\\\0A``, ``\\\\0C``).
    """
    return source >= 2 and rom[source - 2] == BUFFERSTRING and rom[source - 1] <= MAX_STRING_VAR
