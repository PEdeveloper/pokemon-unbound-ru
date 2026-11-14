"""Text operands of trainerbattle and bufferstring (lib/script_operands.py)."""
from __future__ import annotations

from lib.script_operands import is_bufferstring_text_operand, is_trainerbattle_text_operand
POINTER = (0x08000040).to_bytes(4, "little")


def _trainerbattle(kind, pointer_offsets):
    """A small ROM with one ``trainerbattle kind`` at offset 8."""
    rom = bytearray(128)
    rom[8:10] = bytes((0x5C, kind))
    for offset in pointer_offsets:
        rom[8 + offset:12 + offset] = POINTER
    return rom


def test_level_scaled_single_battle_has_intro_and_defeat_texts():
    rom = _trainerbattle(13, (6, 10))
    assert is_trainerbattle_text_operand(rom, 8 + 6)
    assert is_trainerbattle_text_operand(rom, 8 + 10)
    assert not is_trainerbattle_text_operand(rom, 8 + 2)


def test_two_opponent_battle_has_six_texts():
    offsets = (10, 14, 18, 22, 26, 30)
    rom = _trainerbattle(11, offsets)
    assert all(is_trainerbattle_text_operand(rom, 8 + offset) for offset in offsets)


def test_continuation_script_is_not_a_text_operand():
    rom = _trainerbattle(1, (6, 10, 14))
    assert is_trainerbattle_text_operand(rom, 8 + 10)
    assert not is_trainerbattle_text_operand(rom, 8 + 14)


def test_every_text_operand_of_the_command_must_be_a_pointer():
    # A stray 0x5C 0x00 before one pointer is not a trainerbattle.
    rom = _trainerbattle(0, (6,))
    assert not is_trainerbattle_text_operand(rom, 8 + 6)


def test_bufferstring_uses_firered_and_cfru_string_vars():
    rom = bytearray(16)
    rom[4:6] = b"\x85\x01"
    rom[6:10] = (0x08000004).to_bytes(4, "little")
    assert is_bufferstring_text_operand(rom, 6)
    rom[5] = 0x0A  # CFRU string var 10, printed as \\0C
    assert is_bufferstring_text_operand(rom, 6)
    rom[5] = 0x0B
    assert not is_bufferstring_text_operand(rom, 6)
