"""Redraw the naming-screen button labels in Russian.

The right-hand panel of the naming keyboard is a raw 40x104 OBJ sheet at
0xE985D8 (5x13 tiles); FireRed's naming-screen sprite sheets point into it
from 0x3E267C onwards. Three parts carry English words:

* the BACK button (rows 32-47): ``BACK`` in the 4x7 UI capitals, ink 1 in an
  8-neighbour outline c on the button fill d;
* the hint under it (rows 48-54): a white ``B`` key cell, then ``BUTTON`` in a
  3x5 font, ink 1 in an 8-neighbour white glow f on the panel colour 4;
* the page names ``UPPER``, ``lower`` and ``others`` (24x8 sprites, rows
  80-103): ink 1 with a drop shadow, each on its own background.

They become НАЗАД, КНОПКА [B], ЗАГЛ, строч and прочее. The key cell moves to
the right end of its hint, like the arrow cell of the START hint, so the hint
reads «КНОПКА B». The OK button (ОК reads the same in Cyrillic) and the SELECT
and START hints stay. The sheet is raw, so it is rewritten in place.
"""
from __future__ import annotations

import hashlib

from lib.pixel_text import Canvas, draw_word, word_pixels, word_width
from patches.ru._ui_glyphs import LETTERS

SHEET = 0xE985D8
SHEET_WIDTH, SHEET_HEIGHT = 40, 104
SHEET_SIZE = SHEET_WIDTH * SHEET_HEIGHT // 2
SOURCE_SHA1 = "29f5b0cdb90a111049aa44105a92ab623c61a1ab"
INK = 0x1

# BACK button: the English word is erased inside its outline box and the new
# one is centred on the English lettering (columns 11-29). Its outline must
# land on the fill, clear of the rounded frame corners.
BACK_WORD = "НАЗАД"
BACK_FILL, BACK_OUTLINE = 0xD, 0xC
BACK_ERASE = (10, 36, 30, 44)
BACK_AREA = (7, 36, 32, 44)  # the fill inside the rounded frame corners
BACK_LETTERING = (11, 29)
BACK_TOP = 37

# B BUTTON hint, in a 3x5 font; "+" marks its anti-alias colour 3, as on
# the A of START.
HINT_WORD = "КНОПКА"
HINT_GLYPHS = {
    "К": ("#.#", "#.#", "##.", "#.#", "#.#"),
    "Н": ("#.#", "#.#", "###", "#.#", "#.#"),
    "О": ("###", "#.#", "#.#", "#.#", "###"),
    "П": ("###", "#.#", "#.#", "#.#", "#.#"),
    "А": ("+#+", "#.#", "###", "#.#", "#.#"),
}
HINT_PANEL, HINT_GLOW, HINT_SHADE = 0x4, 0xF, 0x3
HINT_AREA = (3, 48, 35, 54)  # between the panel frame columns 2 and 36
HINT_LEFT, HINT_TOP = 4, 49
KEY_SOURCE, KEY_TARGET, KEY_WIDTH = 3, 30, 6  # first column of the key cell

# Lowercase of the page names: five-row x-height, р descends one row. Neither
# word has an ascender, so the x-height starts one row below the sprite top
# and the descender keeps its shadow inside the eight rows.
LOWER_GLYPHS = {
    "с": (".##", "#..", "#..", "#..", ".##"),
    "т": ("###", ".#.", ".#.", ".#.", ".#."),
    "р": ("##.", "#.#", "#.#", "#.#", "##.", "#.."),
    "о": (".#.", "#.#", "#.#", "#.#", ".#."),
    "ч": ("#.#", "#.#", ".##", "..#", "..#"),
    "п": ("###", "#.#", "#.#", "#.#", "#.#"),
    "е": (".#.", "#.#", "###", "#..", ".##"),
}
PAGE_WIDTH, PAGE_HEIGHT = 24, 8
# (top row, background, shadow, English, Russian, glyphs, first text row)
PAGES = (
    (80, 0x7, 0x6, "UPPER", "ЗАГЛ", LETTERS, 0),
    (88, 0x9, 0x8, "lower", "строч", LOWER_GLYPHS, 1),
    (96, 0xB, 0xA, "others", "прочее", LOWER_GLYPHS, 1),
)


def _box(x0, y0, x1, y1):
    return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


def _erase(canvas, box, allowed, background, name):
    pixels = _box(*box)
    unexpected = {canvas.get(x, y) for x, y in pixels} - set(allowed)
    if unexpected:
        raise ValueError(f"naming label {name}: unexpected colours {sorted(unexpected)}")
    for x, y in pixels:
        canvas.set(x, y, background)


def _outlined(canvas, left, top, word, glyphs, outline, ground, area):
    """Draw ``word`` in ink inside an 8-neighbour ``outline`` on ``ground``.

    Every pixel of the word and its outline must lie in ``area`` on ``ground``.
    """
    x0, y0, x1, y1 = area
    ink = {(left + x, top + y) for x, y in word_pixels(word, glyphs)}
    ring = {(x + dx, y + dy) for x, y in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - ink
    for x, y in ink | ring:
        if not (x0 <= x <= x1 and y0 <= y <= y1) or canvas.get(x, y) != ground:
            raise ValueError(f"naming label {word} leaves its ground at {x},{y}")
    for x, y in ring:
        canvas.set(x, y, outline)
    for x, y in ink:
        canvas.set(x, y, INK)


def redraw(data):
    """Return the sheet bytes with the Russian labels."""
    source = Canvas(data, SHEET_WIDTH)
    canvas = Canvas(data, SHEET_WIDTH)

    _erase(canvas, BACK_ERASE, (INK, BACK_FILL, BACK_OUTLINE), BACK_FILL, "BACK")
    first, last = BACK_LETTERING
    left = (first + last + 1 - word_width(BACK_WORD, LETTERS)) // 2
    _outlined(canvas, left, BACK_TOP, BACK_WORD, LETTERS, BACK_OUTLINE, BACK_FILL, BACK_AREA)

    _erase(canvas, HINT_AREA, (INK, HINT_PANEL, HINT_GLOW, HINT_SHADE), HINT_PANEL, "B BUTTON")
    _x0, y0, _x1, y1 = HINT_AREA
    text_area = (HINT_AREA[0], y0, KEY_TARGET - 2, y1)  # one panel column before the key
    _outlined(canvas, HINT_LEFT, HINT_TOP, HINT_WORD, HINT_GLYPHS, HINT_GLOW, HINT_PANEL, text_area)
    for x, y in word_pixels(HINT_WORD, HINT_GLYPHS, mark="+"):
        canvas.set(HINT_LEFT + x, HINT_TOP + y, HINT_SHADE)
    for dx in range(KEY_WIDTH):
        for y in range(y0, y1 + 1):
            canvas.set(KEY_TARGET + dx, y, source.get(KEY_SOURCE + dx, y))

    for top, background, shadow, english, word, glyphs, text_row in PAGES:
        box = (0, top, PAGE_WIDTH - 1, top + PAGE_HEIGHT - 1)
        _erase(canvas, box, (INK, background, shadow), background, english)
        left = (PAGE_WIDTH - word_width(word, glyphs) - 1) // 2
        ink = word_pixels(word, glyphs)
        right = left + max(x for x, _y in ink) + 1  # shadow column
        bottom = text_row + max(y for _x, y in ink) + 1  # shadow row
        if left < 0 or right >= PAGE_WIDTH or bottom >= PAGE_HEIGHT:
            raise ValueError(f"page name {word} does not fit its {PAGE_WIDTH}x{PAGE_HEIGHT} sprite")
        draw_word(canvas, left, top + text_row, word, glyphs, INK, shadow=shadow)
    return canvas.tobytes()


def apply(context):
    rom = context.rom
    data = bytes(rom[SHEET:SHEET + SHEET_SIZE])
    if hashlib.sha1(data).hexdigest() != SOURCE_SHA1:
        raise ValueError(f"naming-screen button sheet at 0x{SHEET:X} is not the expected source")
    new = redraw(data)
    if not context.dry_run:
        rom[SHEET:SHEET + SHEET_SIZE] = new
    return {
        "kind": "russian_naming_buttons",
        "labels": [BACK_WORD, HINT_WORD + " B"] + [page[4] for page in PAGES],
        "writes": 1,
        "sheet": f"0x{SHEET:X}",
    }
