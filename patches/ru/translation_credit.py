"""Preserve original credit names and add the Russian translation credit.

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

The original name lists are copied with their spelling and layout. The
F9 glyph codes select the Latin letter copies installed by the font patch,
so the name lists and Russian headings can appear on the same screen.
"""
from __future__ import annotations

import struct
from string import ascii_letters

from lib.pcs_text import CHAR_TO_BYTE, F9_PREFIX

PAGES = 0x1FB0DB0
PAGE_SIZE = 12
CREDIT_PAGE = 52
SCRIPT = 0x1FB12D8
SCRIPT_STEPS = 75  # 71 page/scene steps, 3 ending steps, the terminator
INSERT_AT = 71  # after "show page 51", before the ending
STEP = struct.pack("<BBH", 0, CREDIT_PAGE, 267)  # show the page as long as the others
SCRIPT_REFERENCES = 9
GBA_ROM = 0x08000000
FIRST_NAME = 0x1EEFE3F
LAST_NAME = 0x1EF0C4C
SPECIAL_THANKS_PAGE = 18
SPECIAL_THANKS_NAME = "『BOSS』"
LATIN_GLYPHS = {
    CHAR_TO_BYTE[char]: glyph
    for glyph, char in enumerate(ascii_letters + "é", start=0x140)
}
OPEN_BRACKET_GLYPH = 0x175
CLOSE_BRACKET_GLYPH = 0x176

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


def _extra_glyph(glyph):
    return bytes((F9_PREFIX, glyph - 0x100))


def _encode_names(source):
    return b"".join(
        _extra_glyph(LATIN_GLYPHS[byte]) if byte in LATIN_GLYPHS else bytes((byte,))
        for byte in source
    )


def _special_thanks_name():
    inner = bytes(CHAR_TO_BYTE[char] for char in SPECIAL_THANKS_NAME[1:-1])
    return _extra_glyph(OPEN_BRACKET_GLYPH) + _encode_names(inner) + _extra_glyph(CLOSE_BRACKET_GLYPH)


def _preserve_credit_names(context):
    rom = context.rom
    data = bytearray()
    names = []
    for page in range(CREDIT_PAGE):
        source = PAGES + page * PAGE_SIZE + 4
        start = struct.unpack_from("<I", rom, source)[0] - GBA_ROM
        if not FIRST_NAME <= start <= LAST_NAME:
            raise ValueError(f"unexpected credits name pointer on page {page}: 0x{start:X}")
        end = rom.index(0xFF, start, start + 256)
        original = rom[start : end + 1]
        encoded = _encode_names(original)
        if page == SPECIAL_THANKS_PAGE:
            if not encoded.endswith(b"\xFE\xFE\xFF"):
                raise ValueError("the special thanks page has no blank line for the new credit")
            encoded = encoded[:-2] + b"\x00" + _special_thanks_name() + encoded[-2:]
        names.append((source, len(data)))
        data.extend(encoded)
        context.handled_entry_ids.add(f"scr_{start:X}")

    block = _allocate(context, data, PAGES)
    if not context.dry_run:
        for source, offset in names:
            struct.pack_into("<I", rom, source, GBA_ROM + block + offset)
    return len(names)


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

    restored_names = _preserve_credit_names(context)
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
        "writes": 4 + len(references) + restored_names,
        "labels": ["Русский перевод", "Команда Р.Е.", SPECIAL_THANKS_NAME],
        "original_name_pages": restored_names,
        "script": f"0x{moved:X}",
    }
