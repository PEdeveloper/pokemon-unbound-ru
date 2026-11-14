"""Patch a fixed UI hint missed by the text extractor.

The ROM contains one direct, non-pointer string ``Select for easy use.`` at
0x1A539D. It is only 20 visible bytes wide, so the Russian wording must be
short and must be written in place rather than routed through relocation.
"""
from __future__ import annotations

from lib.pcs_text import Charmap

OFFSET = 0x1A539D
SOURCE = "Select for easy use."
TARGET = "Нажми A для доступа."
SOURCE_CMAP = Charmap("it")


def apply(context):
    expected = SOURCE_CMAP.encode(SOURCE)
    patched = context.cmap.encode(TARGET)
    if len(expected) != len(patched):
        raise ValueError(
            f"direct UI hint size changed: {len(expected)} -> {len(patched)}"
        )
    current = bytes(context.rom[OFFSET : OFFSET + len(expected)])
    if current not in {expected, patched}:
        raise ValueError(
            f"unexpected direct UI hint at 0x{OFFSET:X}: {current.hex(' ')}"
        )
    if current == expected and not context.dry_run:
        context.rom[OFFSET : OFFSET + len(patched)] = patched
    return {
        "kind": "russian_direct_ui_hint",
        "writes": int(current == expected),
        "offset": f"0x{OFFSET:X}",
        "target": TARGET,
    }
