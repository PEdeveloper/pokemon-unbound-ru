"""Patch the save-screen clock suffixes for the Russian font.

The clock uses two tiny strings from more than one ROM location.  The
extractor sees the pointer-backed copies, but the save routine also reads the
literal pair at 0xA4E540/0xA4E543 directly.  Replacing only extracted entries
leaves the direct copy as Latin ``AM``/``PM``; after the Russian font patch
those bytes appear as unrelated Cyrillic glyphs (the reported ``ОЛ``).
"""
from __future__ import annotations

from lib.pcs_text import Charmap

SOURCE_CMAP = Charmap("it")

# (ROM offset, source text, Russian text, extracted entry id if present)
CLOCK_SUFFIXES = (
    (0xA4E540, "AM", "ДП", None),
    (0xA4E543, "PM", "ПП", None),
    (0x1F0687D, " AM", " ДП", "scr_1F0687D"),
    (0x1F06881, " PM", " ПП", "scr_1F06881"),
    (0x1F11DD0, "AM", "ДП", "scr_1F11DD0"),
    (0x1F11DD3, "PM", "ПП", "scr_1F11DD3"),
)


def _write_suffix(context, offset: int, source: str, target: str) -> bool:
    expected = SOURCE_CMAP.encode(source)
    patched = context.cmap.encode(target)
    if len(expected) != len(patched):
        raise ValueError(
            f"clock suffix size changed at 0x{offset:X}: "
            f"{len(expected)} -> {len(patched)}"
        )
    current = bytes(context.rom[offset : offset + len(expected)])
    if current not in {expected, patched}:
        raise ValueError(
            f"unexpected clock suffix at 0x{offset:X}: {current.hex(' ')}"
        )
    if current == patched:
        return False
    if not context.dry_run:
        context.rom[offset : offset + len(patched)] = patched
    return True


def apply(context):
    writes = 0
    handled = []
    for offset, source, target, entry_id in CLOCK_SUFFIXES:
        writes += int(_write_suffix(context, offset, source, target))
        if entry_id:
            context.handled_entry_ids.add(entry_id)
            handled.append(entry_id)

    return {
        "kind": "russian_save_clock_suffixes",
        "writes": writes,
        "suffixes": len(CLOCK_SUFFIXES),
        "direct_offsets": [f"0x{offset:X}" for offset, *_rest in CLOCK_SUFFIXES[:2]],
        "handled_entry_ids": handled,
    }
