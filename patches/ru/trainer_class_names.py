"""Full Russian names for trainer classes longer than their 13-byte slot.

CFRU prints a trainer class name from a pointer when the first four bytes of
its gTrainerClassNames slot (0x23E558, 13 bytes per class) hold one (byte 3 is
0x08 or 0x09): Unbound itself stores "Light of Ruin Leader" and "Black
Ferrothorn Boss" that way, and a scripted mGBA battle showed a 0x08 pointer
works as well. The names below do not fit 12 letters («Укротитель драконов»,
«Теневой Администратор» as the dialogue calls them), so each is written to
free space and its pointer to the start of the slot. The slot's JSON entry
(a short fallback such as «Драконовод») is claimed, so the injector leaves the
slot alone. Battle text prints class and name on a line of their own
(translation/ru/texts/battle_messages.json), where the full names fit.
"""
from __future__ import annotations

CLASS_TABLE = 0x23E558
SLOT = 13
GBA_ROM = 0x08000000

# index -> (English slot text, Russian name)
LONG_NAMES = {
    15: ("Camping Duo", "Дуэт туристов"),
    33: ("Dragon Tamer", "Укротитель драконов"),
    37: ("Parasol Lady", "Леди с зонтиком"),
    38: ("Black Horizo", "Чёрный Горизонт"),
    48: ("Shadow Admin", "Теневой Администратор"),
    49: ("Ex Shadow Ad", "Бывший Теневой Администратор"),
    53: ("Expert Duo", "Дуэт экспертов"),
    54: ("Sis and Bro", "Сестра и брат"),
    87: ("Elite Four", "Элитная четвёрка"),
    96: ("SIS AND BRO", "Сестра и брат"),
    103: ("Aroma Lady", "Дама ароматов"),
}
ENGLISH_CHARS = {
    **{chr(ord("A") + i): 0xBB + i for i in range(26)},
    **{chr(ord("a") + i): 0xD5 + i for i in range(26)},
    " ": 0x00,
}


def english_slot(text):
    return bytes(ENGLISH_CHARS[char] for char in text) + b"\xff"


def apply(context):
    rom = context.rom
    names = []
    for index, (english, russian) in LONG_NAMES.items():
        slot = CLASS_TABLE + index * SLOT
        expected = english_slot(english)
        current = bytes(rom[slot : slot + len(expected)])
        if current != expected:
            raise ValueError(f"trainer class {index} slot 0x{slot:X} is {current.hex(' ')}, not {english!r}")
        encoded = context.encode_text(russian)
        target = context.allocate_near(len(encoded), slot, alignment=1, max_distance=0x2000000)
        if target is None:
            raise ValueError(f"no free space for trainer class {index} {russian!r}")
        if not context.dry_run:
            rom[target : target + len(encoded)] = encoded
            rom[slot : slot + 4] = (GBA_ROM + target).to_bytes(4, "little")
        # The JSON entry for the slot is tbl_trainer_classes_<index>_<slot>.
        context.handled_entry_ids.add(f"tbl_trainer_classes_{index:05d}_{slot:06X}")
        names.append(russian)
    return {"kind": "russian_trainer_class_pointers", "writes": 2 * len(names), "labels": names}
