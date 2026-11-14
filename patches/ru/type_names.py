"""Translate the type-name tables the text extraction does not own.

Unbound stores the eighteen type names three times:

* ``0xA4EAD4`` -- a seven-byte-per-entry table, extracted as ``type_names``
  and translated through the ordinary JSON path;
* ``0x961B50`` -- a second copy in the same format that no extraction category
  claims, used by the starter-selection prompt among others;
* ``0x1F97830`` -- a packed list of full-length names inside a script region.

Only the first one was ever translated. That did not matter while the ROM used
the Latin font, but the Russian build replaces those glyphs, so the leftover
English renders as Cyrillic noise: ``Steel`` draws as ``Стддк`` and ``Rock`` as
``Рнвй``, which is what the starter prompt showed.

The seven-byte table is written in place: its readers reach it through
hardcoded offsets. Every name is the noun of the type icons (Огонь, Вода,
Жук...), which also reads naturally in "покемона типа [тип]". The packed names
are written in their own spans too, except Камень and Огонь, which need more
bytes than "Rock" and "Fire" left: they move to free space and their pointer
slots (two type tables and a bufferstring operand) are retargeted. The English
content and every pointer are verified before anything is written, so the
patch fails loudly on a different ROM revision.
"""

from __future__ import annotations

# Seven bytes per entry, six visible characters plus the terminator. Entry 9 is
# the mystery type and entries 18-22 are blank padding in the source ROM; both
# are kept exactly as they are.
STRIDE_TABLE_OFFSET = 0x961B50
STRIDE = 7
STRIDE_TABLE = (
    ("Normal", "Нормал"),
    ("Fight", "Бой"),
    ("Flying", "Полёт"),
    ("Poison", "Яд"),
    ("Ground", "Земля"),
    ("Rock", "Камень"),
    ("Bug", "Жук"),
    ("Ghost", "Призр"),
    ("Steel", "Сталь"),
    ("???", None),
    ("Fire", "Огонь"),
    ("Water", "Вода"),
    ("Grass", "Трава"),
    ("Electr", "Электр"),
    ("Psychc", "Психо"),
    ("Ice", "Лёд"),
    ("Dragon", "Дракон"),
    ("Dark", "Тьма"),
    ("Fight", "Бой"),
    ("     ", None),
    ("      ", None),
    ("     ", None),
    ("     ", None),
    ("Fairy", "Фея"),
)

# The packed list gives each name only as many bytes as its English spelling
# used; the two names that need more move to free space (RELOCATED_POINTERS).
PACKED_TABLE = (
    (0x1F97830, "Normal", "Нормал"),
    (0x1F97837, "Fighting", "Бой"),
    (0x1F97840, "Flying", "Полёт"),
    (0x1F97847, "Poison", "Яд"),
    (0x1F9784E, "Ground", "Земля"),
    (0x1F97855, "Rock", "Камень"),
    (0x1F9785A, "Bug", "Жук"),
    (0x1F9785E, "Ghost", "Призр"),
    (0x1F97864, "Steel", "Сталь"),
    (0x1F9786A, "Fire", "Огонь"),
    (0x1F9786F, "Water", "Вода"),
    (0x1F97875, "Grass", "Трава"),
    (0x1F9787B, "Electric", "Электр"),
    (0x1F97884, "Psychic", "Психо"),
    (0x1F9788C, "Ice", "Лёд"),
    (0x1F97890, "Dragon", "Дракон"),
    (0x1F97897, "Dark", "Тьма"),
    (0x1F9789C, "Fairy", "Фея"),
)
# Every slot that points at a relocated packed name: the type tables at
# 0x1E86800 and 0x1FB2284 and, for Rock, a bufferstring operand.
RELOCATED_POINTERS = {
    0x1F97855: (0x1E868F0, 0x1E90527, 0x1FB2294),
    0x1F9786A: (0x1E86860, 0x1FB22A4),
}
GBA_ROM = 0x08000000

# The packed names live inside script literals that extraction did claim. Their
# full Russian wording does not fit the original spans, so the injector would
# leave them in English; this patch owns them instead.
PACKED_ENTRY_IDS = frozenset(f"scr_{offset:X}" for offset, _en, _ru in PACKED_TABLE)


def _read_string(rom, offset, limit):
    raw = bytes(rom[offset : offset + limit])
    end = raw.find(0xFF)
    return raw if end < 0 else raw[:end]


def _write_string(context, offset, span, text):
    """Write text into an exact byte span, terminator included.

    The tail of the span is filled with terminators. Nothing reads it -- each
    name is read from its own start offset -- but leaving the end of a longer
    English word behind makes every later ROM dump look corrupted.
    """
    encoded = context.cmap.encode(text)
    if len(encoded) > span:
        raise ValueError(
            f"Russian type name {text!r} needs {len(encoded)} bytes but only "
            f"{span} are available at 0x{offset:X}"
        )
    padded = encoded + b"\xff" * (span - len(encoded))
    if not context.dry_run:
        context.rom[offset : offset + span] = padded
    return len(encoded)


def _relocate_string(context, offset, span, text):
    """Write ``text`` to free space and retarget every known pointer to ``offset``."""
    encoded = context.cmap.encode(text)
    slots = RELOCATED_POINTERS[offset]
    old_pointer = (GBA_ROM + offset).to_bytes(4, "little")
    for slot in slots:
        if bytes(context.rom[slot : slot + 4]) != old_pointer:
            raise ValueError(
                f"Russian type-name patch: slot 0x{slot:X} does not point at 0x{offset:X}"
            )
    target = context.allocate_near(len(encoded), offset, alignment=1, max_distance=0x2000000)
    if target is None:
        raise ValueError(f"Russian type-name patch: no free space for {text!r}")
    if not context.dry_run:
        context.rom[target : target + len(encoded)] = encoded
        for slot in slots:
            context.rom[slot : slot + 4] = (GBA_ROM + target).to_bytes(4, "little")
        context.rom[offset : offset + span] = b"\xff" * span
    return target


def apply(context):
    latin = context.cmap if context.cmap.target_lang != "ru" else None
    writes = 0

    # --- second seven-byte table -------------------------------------------
    for index, (english, russian) in enumerate(STRIDE_TABLE):
        offset = STRIDE_TABLE_OFFSET + index * STRIDE
        current = _read_string(context.rom, offset, STRIDE)
        expected = _expected_latin_bytes(english)
        if current != expected:
            raise ValueError(
                f"Russian type-name patch: unexpected entry {index} at "
                f"0x{offset:X} (got {current.hex(' ')}, expected "
                f"{expected.hex(' ')})"
            )
        if russian is None:
            continue
        _write_string(context, offset, STRIDE, russian)
        writes += 1

    # --- packed full-name list ---------------------------------------------
    for position, (offset, english, russian) in enumerate(PACKED_TABLE):
        span = (
            PACKED_TABLE[position + 1][0] - offset
            if position + 1 < len(PACKED_TABLE)
            else len(english) + 1
        )
        current = _read_string(context.rom, offset, span)
        expected = _expected_latin_bytes(english)
        if current != expected:
            raise ValueError(
                f"Russian type-name patch: unexpected packed name at "
                f"0x{offset:X} (got {current.hex(' ')}, expected "
                f"{expected.hex(' ')})"
            )
        if offset in RELOCATED_POINTERS:
            _relocate_string(context, offset, span, russian)
        else:
            _write_string(context, offset, span, russian)
        writes += 1

    context.handled_entry_ids.update(PACKED_ENTRY_IDS)
    context.handled_entry_ids.add(f"scr_{STRIDE_TABLE_OFFSET:X}")

    return {
        "kind": "russian_type_names",
        "writes": writes,
        "stride_table": f"0x{STRIDE_TABLE_OFFSET:X}",
        "packed_table": f"0x{PACKED_TABLE[0][0]:X}",
        "handled_entries": len(PACKED_ENTRY_IDS) + 1,
    }


def _expected_latin_bytes(text):
    """Encode source text with the Latin table the clean ROM was built with."""
    from lib.pcs_text import Charmap

    return Charmap("it").encode(text)[:-1]
