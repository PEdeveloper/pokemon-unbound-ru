"""Add a «Русский перевод — Команда Р.Е.» page to the end credits.

Unbound's credits run a FireRed-style script (0x1FB12D8, 4-byte steps:
command, page, duration) over a table of 12-byte pages (0x1FB0DB0: title
pointer, names pointer, flags). Steps 0-70 show pages 0-51 between scene
changes, then the ending runs. Page 52 is unused: both of its pointers aim at
the script's own terminator, which doubles as an empty string.

The patch fills page 52 with the translation credit, laid out like the
single-name pages («Режиссёр» / «Скели»), and inserts a step that shows it
after the last page (FireRed: Game Freak, Nintendo) and before the ending.
The script grows by one step, so it moves to free space and the nine literal
pool words of the credits code that point at it are retargeted. «Р.Е.» is
written in Cyrillic, which looks the same as the team's Latin initials.
"""
from __future__ import annotations

import struct

PAGES = 0x1FB0DB0
PAGE_SIZE = 12
CREDIT_PAGE = 52
SCRIPT = 0x1FB12D8
SCRIPT_STEPS = 75  # 71 page/scene steps, 3 ending steps, the terminator
INSERT_AT = 71  # after "show page 51", before the ending
STEP = struct.pack("<BBH", 0, CREDIT_PAGE, 267)  # show the page as long as the others
SCRIPT_REFERENCES = 9
GBA_ROM = 0x08000000

EMPTY_PAGE = struct.pack("<III", GBA_ROM + SCRIPT + 4 * (SCRIPT_STEPS - 1), GBA_ROM + SCRIPT + 4 * (SCRIPT_STEPS - 1), 0)
LAST_PAGE_STEP = struct.pack("<BBH", 0, 51, 300)
TERMINATOR = bytes.fromhex("ffabcdab")

TITLE = "{FE}{FE}Русский перевод{FE}{FE}{FE}{FE}"
NAMES = "{FE}{FE}{FE} Команда Р.Е.{FE}{FE}{FE}"


def _allocate(context, data, origin):
    target = context.allocate_near(len(data), origin, alignment=4, max_distance=0x2000000)
    if target is None:
        raise ValueError("no free space for the translation credit")
    if not context.dry_run:
        context.rom[target : target + len(data)] = data
    return target


def apply(context):
    rom = context.rom
    page = PAGES + CREDIT_PAGE * PAGE_SIZE
    if bytes(rom[page : page + PAGE_SIZE]) != EMPTY_PAGE:
        raise ValueError(f"credits page {CREDIT_PAGE} at 0x{page:X} is not the unused empty page")
    script = bytes(rom[SCRIPT : SCRIPT + 4 * SCRIPT_STEPS])
    if script[4 * (INSERT_AT - 1) : 4 * INSERT_AT] != LAST_PAGE_STEP or not script.endswith(TERMINATOR):
        raise ValueError(f"credits script at 0x{SCRIPT:X} is not the expected one")
    literal = struct.pack("<I", GBA_ROM + SCRIPT)
    references = [at for at in range(0, len(rom) - 3, 4) if rom[at : at + 4] == literal]
    if len(references) != SCRIPT_REFERENCES:
        raise ValueError(f"credits script has {len(references)} references, expected {SCRIPT_REFERENCES}")

    title = _allocate(context, context.encode_text(TITLE), page)
    names = _allocate(context, context.encode_text(NAMES), page)
    new_script = script[: 4 * INSERT_AT] + STEP + script[4 * INSERT_AT :]
    moved = _allocate(context, new_script, SCRIPT)
    if not context.dry_run:
        rom[page : page + 8] = struct.pack("<II", GBA_ROM + title, GBA_ROM + names)
        for at in references:
            rom[at : at + 4] = struct.pack("<I", GBA_ROM + moved)
    return {
        "kind": "russian_translation_credit",
        "writes": 3 + len(references),
        "labels": ["Русский перевод", "Команда Р.Е."],
        "script": f"0x{moved:X}",
    }
