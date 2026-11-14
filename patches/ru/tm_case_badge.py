"""Redraw the TM Case «HM» badge as «ПМ».

The badge (FireRed's ``gTMCaseHM_Gfx``, raw 16x16 at 0xE99118, pointer
0x1335DC; only the top 12 rows are drawn) spells HM in a 4x6 font, ink 7 on
the orange badge colour 6. The Russian build calls HMs «ПМ» (Потайная машина)
throughout, and Cyrillic М matches the Latin M, so only the H changes: its
crossbar moves from the third row to the top. Every pixel of the H is checked
before the four changed pixels are written.
"""
from __future__ import annotations

from lib.pixel_text import Canvas

BADGE = 0xE99118
BADGE_SIZE = 16 * 16 // 2
INK, BADGE_COLOUR = 0x7, 0x6
LEFT, TOP = 3, 3
H = ("#..#", "#..#", "####", "#..#", "#..#", "#..#")
PE = ("####", "#..#", "#..#", "#..#", "#..#", "#..#")


def redraw(data):
    """Return the badge bytes reading ПМ."""
    canvas = Canvas(data, 16)
    for gy, (old_row, new_row) in enumerate(zip(H, PE)):
        for gx, (old, new) in enumerate(zip(old_row, new_row)):
            x, y = LEFT + gx, TOP + gy
            if canvas.get(x, y) != (INK if old == "#" else BADGE_COLOUR):
                raise ValueError(f"TM Case badge: no H stroke at {x},{y}")
            canvas.set(x, y, INK if new == "#" else BADGE_COLOUR)
    return canvas.tobytes()


def apply(context):
    rom = context.rom
    new = redraw(bytes(rom[BADGE : BADGE + BADGE_SIZE]))
    if not context.dry_run:
        rom[BADGE : BADGE + BADGE_SIZE] = new
    return {"kind": "russian_tm_case_badge", "labels": ["ПМ"], "writes": 1, "badge": f"0x{BADGE:X}"}
