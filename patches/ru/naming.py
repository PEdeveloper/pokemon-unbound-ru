"""Russian naming-screen keyboard patch.

The naming screen has two independent data sets:

* ``sKeyboardChars`` is the 3 x 4 x 8 table used when A is pressed.
* ``sNamingScreenKeyboardText`` contains the visible rows and their CLEAR
  spacing controls.

The original keyboard has seven letter columns and a separate punctuation
column on each letter row. Russian needs 33 letters, so the first 28 letters
of each case stay on its normal page and the remaining five from each case are
placed on the symbols page. The visual rows are owned by this patch as well;
otherwise the generic text injector can relocate only some rows and make the
cursor select a different character than the one shown on screen.
"""
from __future__ import annotations

from lib.pcs_text import Charmap, RU_CHAR_TO_BYTE, RU_LOWER, RU_UPPER

KEYBOARD_CHARS_OFFSET = 0x3E22D0
PAGE_SIZE = 0x20
LETTER_COLUMNS = 7
LETTER_ROWS = 4
LETTERS_PER_CASE_PAGE = LETTER_COLUMNS * LETTER_ROWS
NAME_PROMPT = "Твоё имя?"

# Fixed slots used by the page-switch sprite text. These are validated and
# rewritten in place, because relocating one of them leaves the sprite data
# reading the original ROM address.
PAGE_LABEL_SLOT_LENGTHS = {0x41B33D: 6, 0x41B343: 6, 0x41B349: 7, 0x41B350: 8}
PAGE_LABEL_POINTER_OFFSETS = (0x45ABEC, 0x45ABF4, 0x45ABFC)
PAGE_LABEL_POINTERS = {
    0x45ABEC: 0x41B33D,
    0x45ABF4: 0x41B343,
    0x45ABFC: 0x41B350,
}

# The right-hand page-switch labels are text strings in the original ROM.
# Keep the text entries short enough for their fixed-width source slots; the
# naming screen itself draws the complete label from these four pointers.
PAGE_LABELS = {
    0x41B33D: ("UPPER", "ВЫШЕ"),
    0x41B343: ("lower", "НИЖЕ"),
    0x41B349: ("OtherS", "ДРУГИЕ"),
    0x41B350: ("SYMBOLS", "СИМВОЛЫ"),
}
PAGE_LABEL_POINTERS = {
    0x45ABEC: 0x41B33D,
    0x45ABF4: 0x41B343,
    0x45ABFC: 0x41B350,
}
PAGE_LABELS_ENTRY_IDS = tuple(f"scr_{offset:X}" for offset in PAGE_LABELS)
PAGE_LABEL_POINTER_ENTRY_IDS = ("scr_41B343", "scr_41B349")


def _write_page_label(context, offset: int, target: str) -> None:
    cmap = context.cmap
    encoded = cmap.encode(target)
    slot_length = PAGE_LABEL_SLOT_LENGTHS[offset]
    if len(encoded) > slot_length:
        raise ValueError(
            f"page label {target!r} does not fit 0x{offset:X}: "
            f"{len(encoded)} > {slot_length}"
        )
    current = bytes(context.rom[offset : offset + slot_length])
    original = Charmap(target_lang="it").encode(PAGE_LABELS[offset][0]).ljust(
        slot_length, b"\xFF"
    )
    patched = encoded.ljust(slot_length, b"\xFF")
    if current not in {original, patched}:
        raise ValueError(
            f"unexpected page label at 0x{offset:X}: {current.hex(' ')}"
        )
    if not context.dry_run:
        context.rom[offset : offset + slot_length] = patched


def _write_page_labels(context) -> None:
    for offset, (_original, target) in PAGE_LABELS.items():
        _write_page_label(context, offset, target)

    for pointer_offset, target_offset in PAGE_LABEL_POINTERS.items():
        expected = (0x08000000 + target_offset).to_bytes(4, "little")
        current = bytes(context.rom[pointer_offset : pointer_offset + 4])
        if pointer_offset not in PAGE_LABEL_POINTER_OFFSETS:
            raise ValueError(f"unexpected page-label pointer offset: 0x{pointer_offset:X}")
        if current != expected:
            raise ValueError(
                f"unexpected page-label pointer at 0x{pointer_offset:X}: "
                f"{current.hex(' ')}"
            )


# The table of pointers to the visible naming rows in this exact Unbound ROM.
# Order: lower 4 rows, upper 4 rows, symbols 4 rows.
VISUAL_ROW_POINTERS_OFFSET = 0x3E264C
VISUAL_ROW_OFFSETS = (
    0x47A955,
    0x47A976,
    0x47A997,
    0x47A9B8,
    0x47A9D9,
    0x47A9FA,
    0x47AA1B,
    0x47AA3C,
    0x47AA5D,
    0x47AA76,
    0x47AA8F,
    0x47AAA8,
)
VISUAL_ROW_ENTRY_IDS = tuple(f"scr_{offset:X}" for offset in VISUAL_ROW_OFFSETS)

# These fixed strings are read directly by the naming-screen data/code. They
# must stay in their original slots: relocating them through the generic text
# injector either leaves the screen pointing at the English bytes or makes the
# small-font controls render Russian bytes as unrelated Latin glyphs.
NAME_PROMPT_OFFSET = 0x418E47
NAME_PROMPT_SLOT_LENGTH = 11
NAME_PROMPT_POINTER_OFFSET = 0x3E2464
CONTROL_HINT_OFFSET = 0x418E77
CONTROL_HINT_SLOT_LENGTH = 19
CONTROL_HINT_POINTER_OFFSET = 0x09FB64
CONTROL_HINT = r"\btn0CДВИГ \btn00ОК\btn01НАЗАД"
FIXED_NAMING_ENTRY_IDS = (
    "scr_418E47",
    "tbl_menu_link_controls_00006_418E77",
)


def _write_fixed_text(
    context,
    offset: int,
    slot_length: int,
    original: str,
    target: str,
) -> None:
    encoded = context.cmap.encode(target)
    if len(encoded) > slot_length:
        raise ValueError(
            f"fixed naming text {target!r} does not fit 0x{offset:X}: "
            f"{len(encoded)} > {slot_length}"
        )
    current = bytes(context.rom[offset : offset + slot_length])
    expected = Charmap(target_lang="it").encode(original).ljust(slot_length, b"\xFF")
    patched = encoded.ljust(slot_length, b"\xFF")
    if current not in {expected, patched}:
        raise ValueError(
            f"unexpected fixed naming text at 0x{offset:X}: {current.hex(' ')}"
        )
    if not context.dry_run:
        context.rom[offset : offset + slot_length] = patched


def _write_fixed_naming_text(context) -> None:
    _write_fixed_text(
        context,
        NAME_PROMPT_OFFSET,
        NAME_PROMPT_SLOT_LENGTH,
        "Your Name?",
        NAME_PROMPT,
    )
    _write_fixed_text(
        context,
        CONTROL_HINT_OFFSET,
        CONTROL_HINT_SLOT_LENGTH,
        r"\btn0CMove \btn00OK \btn01Back",
        CONTROL_HINT,
    )

    for pointer_offset, target_offset in (
        (NAME_PROMPT_POINTER_OFFSET, NAME_PROMPT_OFFSET),
        (CONTROL_HINT_POINTER_OFFSET, CONTROL_HINT_OFFSET),
    ):
        expected = (0x08000000 + target_offset).to_bytes(4, "little")
        current = bytes(context.rom[pointer_offset : pointer_offset + 4])
        if current != expected:
            raise ValueError(
                f"unexpected naming fixed-text pointer at 0x{pointer_offset:X}: "
                f"{current.hex(' ')}"
            )



# Each tuple is (CLEAR amount, character). The CLEAR control positions are
# deliberately retained: they are the game's horizontal keyboard geometry.
_VISUAL_ROWS = (
    ((11, "a"), (6, "b"), (6, "c"), (26, "d"), (6, "e"), (6, "f"), (6, " "), (26, ".")),
    ((11, "g"), (6, "h"), (7, "i"), (27, "j"), (6, "k"), (6, "l"), (7, " "), (26, ",")),
    ((11, "m"), (6, "n"), (7, "o"), (26, "p"), (6, "q"), (7, "r"), (6, "s"), (27, " ")),
    ((12, "t"), (6, "u"), (6, "v"), (26, "w"), (6, "x"), (6, "y"), (6, "z"), (26, " ")),
    ((11, "A"), (6, "B"), (6, "C"), (26, "D"), (6, "E"), (6, "F"), (6, " "), (26, ".")),
    ((11, "G"), (6, "H"), (6, "I"), (26, "J"), (6, "K"), (6, "L"), (6, " "), (26, ",")),
    ((11, "M"), (6, "N"), (6, "O"), (26, "P"), (6, "Q"), (6, "R"), (6, "S"), (26, " ")),
    ((11, "T"), (6, "U"), (6, "V"), (26, "W"), (6, "X"), (6, "Y"), (6, "Z"), (26, " ")),
    ((11, "0"), (16, "1"), (16, "2"), (16, "3"), (16, "4"), (16, " ")),
    ((11, "5"), (16, "6"), (16, "7"), (16, "8"), (16, "9"), (16, " ")),
    ((11, "!"), (16, "?"), (16, "♂"), (16, "♀"), (16, "/"), (16, "-")),
    ((11, "…"), (16, "“"), (16, "”"), (18, "‘"), (18, "'"), (18, " ")),
)

_SOURCE_SPECIAL_BYTES = {
    "♂": bytes([0xB5]),
    "♀": bytes([0xB6]),
    "…": bytes([0xB0]),
    "“": bytes([0xB1]),
    "”": bytes([0xB2]),
    "‘": bytes([0xB3]),
    "'": bytes([0xB4]),
}


def _visual_template(row: tuple[tuple[int, str], ...], cmap: Charmap) -> bytes:
    result = bytearray()
    for clear_amount, char in row:
        result.extend((0xFC, 0x11, clear_amount))
        encoded = cmap.encode_char(char) or _SOURCE_SPECIAL_BYTES.get(char)
        if encoded is None or len(encoded) != 1:
            raise ValueError(f"naming keyboard character is not one-byte encodable: {char!r}")
        result.extend(encoded)
    result.append(0xFF)
    return bytes(result)


def _char_positions(template: bytes) -> tuple[int, ...]:
    positions: list[int] = []
    index = 0
    while index < len(template) - 1:
        if template[index : index + 2] != b"\xFC\x11":
            raise ValueError(f"unexpected naming keyboard control at byte {index}")
        index += 3
        positions.append(index)
        index += 1
    if index != len(template) - 1 or template[-1] != 0xFF:
        raise ValueError("naming keyboard row has an invalid terminator")
    return tuple(positions)


def _write_visual_row(context, offset: int, row_index: int, chars: str) -> None:
    latin = Charmap(target_lang="it")
    template = _visual_template(_VISUAL_ROWS[row_index], latin)
    current = bytes(context.rom[offset : offset + len(template)])
    if len(current) != len(template):
        raise ValueError(f"naming row at 0x{offset:X} is outside the ROM")

    positions = _char_positions(template)
    if len(chars) != len(positions):
        raise ValueError(f"naming row {row_index} has {len(chars)} characters, expected {len(positions)}")

    # Validate the fixed CLEAR layout but allow an already-patched character
    # byte so rebuilding a ROM remains idempotent.
    for position in positions:
        if current[position - 3 : position - 1] != b"\xFC\x11":
            raise ValueError(f"naming row 0x{offset:X} has an unexpected CLEAR command")
        if current[position + 1] not in (0xFC, 0xFF):
            raise ValueError(f"naming row 0x{offset:X} has an unexpected row layout")

    patched = bytearray(current)
    for position, char in zip(positions, chars):
        encoded = context.cmap.encode_char(char)
        if encoded is None:
            raise ValueError(f"naming keyboard character is not encodable: {char!r}")
        patched[position] = encoded[0]

    if not context.dry_run:
        context.rom[offset : offset + len(patched)] = patched


def _letter_page_rows(
    alphabet: str,
    trailing: tuple[str, str, str, str] = (".", ",", " ", " "),
) -> tuple[str, ...]:
    if len(alphabet) != LETTERS_PER_CASE_PAGE:
        raise ValueError(
            f"letter page requires {LETTERS_PER_CASE_PAGE} characters, got {len(alphabet)}"
        )
    if len(trailing) != LETTER_ROWS:
        raise ValueError(f"letter page requires {LETTER_ROWS} trailing cells")
    return tuple(
        alphabet[index : index + LETTER_COLUMNS] + trailing[row_index]
        for row_index, index in enumerate(range(0, LETTERS_PER_CASE_PAGE, LETTER_COLUMNS))
    )


def _letter_page(chars: str) -> bytes:
    rows = _letter_page_rows(chars)
    return b"".join(bytes(RU_CHAR_TO_BYTE[char] for char in row) for row in rows)


def _symbols_page(chars: str) -> bytes:
    if len(chars) != 24:
        raise ValueError(f"symbols page requires 24 visible characters, got {len(chars)}")
    rows = tuple(chars[index : index + 6] for index in range(0, 24, 6))
    return b"".join(
        bytes(RU_CHAR_TO_BYTE[char] for char in row) + b"\x00\x00"
        for row in rows
    )


# Keep the separate punctuation column visible on the letter pages. The same
# row tuples are used for the binary selection table and for the visible text
# below, so a cursor position can never select a different character than the
# one printed at that position.
LOWER_PAGE_ROWS = _letter_page_rows(RU_LOWER[:LETTERS_PER_CASE_PAGE])
UPPER_PAGE_ROWS = _letter_page_rows(RU_UPPER[:LETTERS_PER_CASE_PAGE])
LOWER_PAGE = b"".join(bytes(RU_CHAR_TO_BYTE[char] for char in row) for row in LOWER_PAGE_ROWS)
UPPER_PAGE = b"".join(bytes(RU_CHAR_TO_BYTE[char] for char in row) for row in UPPER_PAGE_ROWS)

# The symbols page has six visible cells per row. Ten cells are needed for the
# final five uppercase and five lowercase letters; the remaining cells retain
# digits and the punctuation needed by the naming screen.
SYMBOL_CHARS = RU_UPPER[LETTERS_PER_CASE_PAGE:] + RU_LOWER[LETTERS_PER_CASE_PAGE:] + "0123456789!?/-"
SYMBOL_PAGE_ROWS = tuple(SYMBOL_CHARS[index : index + 6] for index in range(0, 24, 6))
SYMBOL_PAGE = _symbols_page(SYMBOL_CHARS)

assert len(UPPER_PAGE) == len(LOWER_PAGE) == len(SYMBOL_PAGE) == PAGE_SIZE


def _write_table(context) -> None:
    if not context.dry_run:
        context.rom[KEYBOARD_CHARS_OFFSET : KEYBOARD_CHARS_OFFSET + PAGE_SIZE] = LOWER_PAGE
        context.rom[KEYBOARD_CHARS_OFFSET + PAGE_SIZE : KEYBOARD_CHARS_OFFSET + 2 * PAGE_SIZE] = UPPER_PAGE
        context.rom[KEYBOARD_CHARS_OFFSET + 2 * PAGE_SIZE : KEYBOARD_CHARS_OFFSET + 3 * PAGE_SIZE] = SYMBOL_PAGE


def _write_visual_rows(context) -> None:
    # These rows are deliberately the same source data as the input table.
    # The first two rows use their former blank cell for the 27th/28th letter;
    # punctuation stays in the far-right cell and remains selectable.
    rows = LOWER_PAGE_ROWS + UPPER_PAGE_ROWS + SYMBOL_PAGE_ROWS
    for row_index, chars in enumerate(rows):
        _write_visual_row(context, VISUAL_ROW_OFFSETS[row_index], row_index, chars)


def apply(context):
    """Patch the input map and visible rows without touching unrelated text."""
    for index, target in enumerate(VISUAL_ROW_OFFSETS):
        pointer_offset = VISUAL_ROW_POINTERS_OFFSET + index * 4
        expected = 0x08000000 + target
        current = int.from_bytes(context.rom[pointer_offset : pointer_offset + 4], "little")
        if current != expected:
            raise ValueError(
                f"unexpected naming row pointer at 0x{pointer_offset:X}: "
                f"0x{current:08X} (expected 0x{expected:08X})"
            )

    _write_fixed_naming_text(context)
    _write_table(context)
    _write_visual_rows(context)
    _write_page_labels(context)
    # These rows and labels must not be relocated by the generic injector
    # after this patch writes their character bytes in place.
    context.handled_entry_ids.update(VISUAL_ROW_ENTRY_IDS)
    context.handled_entry_ids.update(PAGE_LABELS_ENTRY_IDS)
    context.handled_entry_ids.update(PAGE_LABEL_POINTER_ENTRY_IDS)
    context.handled_entry_ids.update(FIXED_NAMING_ENTRY_IDS)

    return {
        "kind": "russian_naming_keyboard",
        "input_table_offset": f"0x{KEYBOARD_CHARS_OFFSET:X}",
        "visible_rows_pointer_table": f"0x{VISUAL_ROW_POINTERS_OFFSET:X}",
        "letter_rows": 8,
        "symbols_rows": 4,
        "page_label_writes": len(PAGE_LABELS),
        "fixed_text_writes": 2,
        "handled_visual_rows": len(VISUAL_ROW_ENTRY_IDS),
        "letters_on_symbols_page": RU_UPPER[LETTERS_PER_CASE_PAGE:] + RU_LOWER[LETTERS_PER_CASE_PAGE:],
        "page_order": {
            "lower": RU_LOWER[:LETTERS_PER_CASE_PAGE],
            "upper": RU_UPPER[:LETTERS_PER_CASE_PAGE],
            "symbols": SYMBOL_CHARS,
        },
    }
