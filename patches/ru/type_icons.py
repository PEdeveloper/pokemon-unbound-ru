"""Redraw the type icons and the summary move-panel pills in Russian.

The 32x12 type icons are raw 4bpp pictures with the type name in a 4x7
pixel font: white ink (index 15) with a drop shadow (14) to the right, below
and diagonally. Unbound keeps two sheets:

* 0x961A00, 128x104, used in battle: the 19 icons on a 4-column grid;
* 0xB1EC64, 128x152, used by the summary screen: the same grid (Fairy sits
  at 0,136) plus the move-panel pills TYPE, POWER, ACCURACY, PP and EFFECT,
  dark ink (15) on a light pill (14) whose letters stick out above and below
  the pill with a one-pixel outline.

Names are erased to each icon row's own background (some icons are two-tone)
and redrawn centred like the originals. PP stays: it reads as Russian «РР».
The sheets are raw and keep their size, so they are rewritten in place.
"""
from __future__ import annotations

import hashlib
from collections import Counter

from lib.pixel_text import Canvas, draw_word, word_pixels, word_width
from patches.ru._ui_glyphs import CAP_HEIGHT, ICON_GLYPHS, LABEL_GLYPHS

BATTLE_SHEET = 0x961A00
SUMMARY_SHEET = 0xB1EC64
SHEET_WIDTH = 128
SOURCE_SHA1 = {
    0x961A00: ("890c651775b47b4ae1bb518402879c43f39f6f14", 104),
    0xB1EC64: ("1ab90036d5aa5e9244e04e91151aeafcf8207d2b", 152),
}
INK, SHADOW, TRANSPARENT = 15, 14, 0
ICON_WIDTH, TEXT_TOP, TEXT_ROWS = 32, 2, 8  # rows 2-8 ink, row 9 shadow

GRID = ("NORMAL", "FIRE", "WATER", "GRASS", "ELECTR", "ROCK", "GROUND", "ICE", "FLYING", "FIGHT", "GHOST",
        "BUG", "POISON", "PSYCHC", "STEEL", "DARK", "DRAGON", "???", "FAIRY")
RUSSIAN = {
    "NORMAL": "НОРМАЛ", "FIRE": "ОГОНЬ", "WATER": "ВОДА", "GRASS": "ТРАВА", "ELECTR": "ЭЛЕКТР",
    "ROCK": "КАМЕНЬ", "GROUND": "ЗЕМЛЯ", "ICE": "ЛЁД", "FLYING": "ПОЛЁТ", "FIGHT": "БОЙ", "GHOST": "ПРИЗР",
    "BUG": "ЖУК", "POISON": "ЯД", "PSYCHC": "ПСИХО", "STEEL": "СТАЛЬ", "DARK": "ТЬМА", "DRAGON": "ДРАКОН",
    "FAIRY": "ФЕЯ",
}
# Icon positions (left, top) per sheet; the summary sheet moves Fairy.
ICONS = {
    0x961A00: {name: ((n % 4) * 32, 24 + (n // 4) * 16) for n, name in enumerate(GRID)},
    0xB1EC64: {**{name: ((n % 4) * 32, 24 + (n // 4) * 16) for n, name in enumerate(GRID[:18])},
               "FAIRY": (0, 136)},
}
# Summary pills: (left, top) of the 48x9 box, Russian word.
PILLS = {
    "TYPE": ((64, 90), "ТИП"),
    "POWER": ((0, 106), "СИЛА"),
    "ACCURACY": ((64, 106), "ТОЧН."),
    "EFFECT": ((64, 122), "ЭФФЕКТ"),
}
PILL_BOX = (48, 9)
PILL_BODY_ROWS = range(2, 7)
PILL_CENTER = 18.5

# The 4x7 picture font, shared with the other UI labels.
GLYPHS = ICON_GLYPHS
PILL_GLYPHS = LABEL_GLYPHS


def _row_background(canvas, left, y, width):
    counts = Counter(
        canvas.get(x, y) for x in range(left, left + width) if canvas.get(x, y) not in (INK, SHADOW, TRANSPARENT)
    )
    if not counts:
        raise ValueError(f"type icon row {y} has no background")
    return counts.most_common(1)[0][0]


def redraw_icon(canvas, left, top, word):
    for y in range(top + TEXT_TOP, top + TEXT_TOP + TEXT_ROWS):
        background = _row_background(canvas, left, y, ICON_WIDTH)
        for x in range(left, left + ICON_WIDTH):
            if canvas.get(x, y) in (INK, SHADOW):
                canvas.set(x, y, background)
    width = word_width(word, GLYPHS)
    if width + 1 > ICON_WIDTH:
        raise ValueError(f"{word} does not fit a type icon")
    rise = max(len(GLYPHS[char]) for char in word) - CAP_HEIGHT
    if rise:
        # Accent rows land on the icon's own background rows above the caps.
        for y in range(top + TEXT_TOP - rise, top + TEXT_TOP):
            background = _row_background(canvas, left, y, ICON_WIDTH)
            for x in range(left + 1, left + ICON_WIDTH - 1):
                if canvas.get(x, y) != background:
                    raise ValueError(f"no room above {word} at {x},{y}")
    draw_word(canvas, left + (ICON_WIDTH - width) // 2, top + TEXT_TOP, word, GLYPHS, INK,
              shadow=SHADOW, height=CAP_HEIGHT)


def redraw_pill(canvas, left, top, word):
    box_w, box_h = PILL_BOX
    for y in range(top, top + box_h):
        for x in range(left, left + box_w):
            value = canvas.get(x, y)
            if value not in (INK, SHADOW, TRANSPARENT):
                raise ValueError(f"pill {word}: unexpected index {value} at {x},{y}")
            if value != TRANSPARENT:
                canvas.set(x, y, SHADOW if (y - top) in PILL_BODY_ROWS else TRANSPARENT)
    width = word_width(word, PILL_GLYPHS)
    origin_x = left + int(PILL_CENTER - width / 2 + 0.5)
    ink = {(origin_x + x, top + 1 + y) for x, y in word_pixels(word, PILL_GLYPHS)}
    for x, y in ink:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (x + dx, y + dy) not in ink and canvas.get(x + dx, y + dy) == TRANSPARENT:
                    canvas.set(x + dx, y + dy, SHADOW)
    for x, y in ink:
        canvas.set(x, y, INK)


def build_sheet(offset, data):
    canvas = Canvas(data, SHEET_WIDTH)
    for name, (left, top) in ICONS[offset].items():
        if name in RUSSIAN:
            redraw_icon(canvas, left, top, RUSSIAN[name])
    if offset == SUMMARY_SHEET:
        for (left, top), word in PILLS.values():
            redraw_pill(canvas, left, top, word)
    return canvas.tobytes()


def apply(context):
    rom = context.rom
    reports = []
    for offset, (sha1, height) in SOURCE_SHA1.items():
        size = SHEET_WIDTH * height // 2
        data = bytes(rom[offset:offset + size])
        if hashlib.sha1(data).hexdigest() != sha1:
            raise ValueError(f"type icon sheet at 0x{offset:X} differs from the supported ROM")
        new = build_sheet(offset, data)
        if not context.dry_run:
            rom[offset:offset + size] = new
        reports.append(f"0x{offset:X}")
    return {
        "kind": "russian_type_icons",
        "writes": len(reports),
        "sheets": reports,
        "pills": [word for _box, word in PILLS.values()],
    }
