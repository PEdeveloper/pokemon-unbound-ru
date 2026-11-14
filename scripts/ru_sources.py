# -*- coding: utf-8 -*-
"""Prove that every pointer the build rewrites really points at text.

When a translation is longer than its slot, the injector moves it and rewrites
every pointer source listed in entries.json. A source that is not really a
text pointer (a word inside graphics, the bytes of two script commands, a
goto target) gets overwritten too, and the ROM breaks far from any text. The
extractor's aligned-pointer scan does find such words, so build_ru.py accepts
a rewritten source only when one of these proves it:

* the entry belongs to a structured table (``tbl_*`` ids);
* the source is the text operand of a script command: ``loadpointer 0``,
  ``message``, ``messageautoscroll``, ``trainerbattle``, ``bufferstring``,
  or CFRU's battle string loader (``setword 0x0203E020``/``0x0203C020``);
* a Thumb ``ldr rX, [pc, #imm]`` in code loads it from a literal pool;
* it sits in a table: equally spaced neighbours also point at text;
* it is listed, with the reason, in translation/ru/verified_sources.json.
"""
from __future__ import annotations

import json
from pathlib import Path

from ru_texts import TRANSLATION_DIR

from lib.pcs_text import decode_pcs
from lib.script_operands import is_bufferstring_text_operand, is_trainerbattle_text_operand

ROM_BASE = 0x08000000
ROM_END = 0x0A000000
VERIFIED_NAME = "verified_sources.json"
BATTLE_STRING_LOADERS = (b"\xFA\x20\xE0\x03\x02", b"\xFA\x20\xC0\x03\x02")
LOADPOINTER_0 = b"\x0F\x00"
MESSAGE_OPCODES = (0x67, 0x9B)  # message, messageautoscroll


def word(rom, offset):
    return int.from_bytes(rom[offset:offset + 4], "little")


def halfword(rom, offset):
    return rom[offset] | rom[offset + 1] << 8


def is_thumbish(value):
    """Common Thumb encodings (loads, stores, moves, adds, branches, push/pop)."""
    return ((value & 0xF800) in (0x4800, 0x6800, 0x6000, 0x2000, 0x2800, 0xF000, 0xF800, 0x1C00, 0x1800, 0x0000)
            or (value & 0xFE00) in (0xB400, 0xBC00, 0x1A00)
            or (value & 0xFF00) in (0x4700, 0x4600, 0xD000, 0xD100, 0xE000, 0xE700))


def thumb_literal_load(rom, source):
    """Offset of a Thumb ``ldr rX, [pc, #imm]`` that loads ``source``, or None."""
    if source % 4:
        return None
    for offset in range(source - 4, max(0, source - 1024), -2):
        value = halfword(rom, offset)
        if (value & 0xF800) == 0x4800 and ((offset + 4) & ~3) + (value & 0xFF) * 4 == source:
            neighbours = [halfword(rom, offset + 2 * k) for k in range(-6, 7) if k]
            if sum(map(is_thumbish, neighbours)) >= 6:
                return offset
    return None


def points_at_text(rom, value):
    if not ROM_BASE <= value < ROM_END:
        return False
    decoded = decode_pcs(rom, value - ROM_BASE, 160)
    return decoded.terminated and decoded.raw_count == 0 and sum(c.isalpha() for c in decoded.text) >= 2


def text_table_stride(rom, source):
    """A stride at which neighbouring words also point at text, or None."""
    if source % 4:
        return None
    for stride in range(4, 76, 4):
        near = {
            offset for offset in (source - 2 * stride, source - stride, source + stride, source + 2 * stride)
            if points_at_text(rom, word(rom, offset))
        }
        if {source - stride, source + stride} <= near or {source - stride, source - 2 * stride} <= near \
                or {source + stride, source + 2 * stride} <= near:
            return stride
    return None


def proof(rom, entry_id, source):
    """Why ``source`` is a text pointer, or None when nothing proves it."""
    if entry_id.startswith("tbl_"):
        return "table entry"
    if rom[source - 2:source] == LOADPOINTER_0:
        return "loadpointer"
    if rom[source - 1] in MESSAGE_OPCODES:
        return "message"
    if is_trainerbattle_text_operand(rom, source):
        return "trainerbattle"
    if is_bufferstring_text_operand(rom, source):
        return "bufferstring"
    if rom[source - 5:source] in BATTLE_STRING_LOADERS:
        return "battle string loader"
    if thumb_literal_load(rom, source) is not None:
        return "thumb literal pool"
    if text_table_stride(rom, source):
        return "text table"
    return None


def load_verified(directory=TRANSLATION_DIR):
    path = Path(directory) / VERIFIED_NAME
    if not path.exists():
        return {}
    return {(item["entry"], item["source"]): item["why"] for item in json.loads(path.read_text(encoding="utf-8"))}


def unproven_rewrites(rom, built, report, verified):
    """Rewritten pointer sources that nothing proves to be text references."""
    problems = []
    for relocation in report["relocations"]:
        for value in relocation["pointer_sources"]:
            source = int(value, 16)
            if rom[source:source + 4] == built[source:source + 4]:
                continue
            if (relocation["id"], value) in verified or proof(rom, relocation["id"], source):
                continue
            problems.append(
                f"{relocation['id']}: pointer source {value} is not a proven text reference"
                f" (bytes around it: {rom[source - 8:source].hex(' ')} | {rom[source + 4:source + 8].hex(' ')})"
            )
    return problems
