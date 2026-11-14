"""Redraw the status-condition badges in Russian.

Unbound draws ``PSN PAR SLP FRZ BRN`` (plus ``PKRS`` and ``FNT`` on the
Pokémon screens) as pictures, in a 4x6 pixel font with 1-pixel strokes inside
a framed 18x8 badge. There are eight copies:

* four raw 24x40 sheets of five badges used in battle (0xD11E64, 0xD124A4,
  0xD12684, 0xD12864: frame 7, ink 1, one background per sheet);
* four LZ77 32x64 sheets of seven badges used by the party and summary
  screens (0xB1E11C, 0xB1E280, 0xE82EA0, 0xE9BF48: frame 9 or 1, ink 2, one
  background per badge).

Each word is erased to its badge background (the ``k`` of PKRS also dips into
the bottom frame row, which gets its frame colour back) and the Russian
abbreviation is drawn in the same font, one pixel from the left frame like
the originals. Every badge is checked before it is touched, so another ROM
revision fails loudly instead of being half-patched.
"""
from __future__ import annotations

from collections import Counter

from lib.gba_lz77 import decompress
from lib.pixel_text import Canvas, draw_word, word_width, write_lz_stream

WORDS = ("ОТР", "ПАР", "СОН", "ЗАМ", "ОЖГ", "ВИР", "БЕЗ")

# 4x6 font of the badges; Т, М and Ж need five columns, like the source T.
GLYPHS = {
    "О": (".##.", "#..#", "#..#", "#..#", "#..#", ".##."),
    "Т": ("#####", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "Р": ("###.", "#..#", "#..#", "###.", "#...", "#..."),
    "П": ("####", "#..#", "#..#", "#..#", "#..#", "#..#"),
    "А": (".##.", "#..#", "#..#", "####", "#..#", "#..#"),
    "С": (".##.", "#..#", "#...", "#...", "#..#", ".##."),
    "Н": ("#..#", "#..#", "#..#", "####", "#..#", "#..#"),
    "З": (".##.", "#..#", "..#.", "...#", "#..#", ".##."),
    "М": ("#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#"),
    "Ж": ("#.#.#", "#.#.#", ".###.", "#.#.#", "#.#.#", "#.#.#"),
    "Г": ("####", "#...", "#...", "#...", "#...", "#..."),
    "В": ("###.", "#..#", "###.", "#..#", "#..#", "###."),
    "И": ("#..#", "#.##", "#.##", "##.#", "##.#", "#..#"),
    "Б": ("####", "#...", "###.", "#..#", "#..#", "###."),
    "Е": ("####", "#...", "###.", "#...", "#...", "####"),
}
INNER_WIDTH = 16
TEXT_LEFT = 1

# (offset, sheet width, frame column, ink, badges)
RAW_SHEETS = tuple((offset, 24, 0, 1, 5) for offset in (0xD11E64, 0xD124A4, 0xD12684, 0xD12864))
LZ_SHEETS = tuple((offset, 32, 7, 2, 7) for offset in (0xB1E11C, 0xB1E280, 0xE82EA0, 0xE9BF48))


def redraw_badges(data, width, frame_x, ink, badges):
    """Return the sheet bytes with ``badges`` badges redrawn."""
    canvas = Canvas(data, width)
    inner = range(frame_x + 1, frame_x + 1 + INNER_WIDTH)
    for badge, word in zip(range(badges), WORDS):
        top = badge * 8
        frame = canvas.get(frame_x, top)
        if canvas.get(frame_x + INNER_WIDTH + 1, top + 3) != frame:
            raise ValueError(f"status badge {badge}: right frame differs")
        counts = Counter(canvas.get(x, y) for x in inner for y in range(top + 1, top + 7))
        counts.pop(ink, None)
        if len(counts) != 1:
            raise ValueError(f"status badge {badge}: background is not one colour: {dict(counts)}")
        background = next(iter(counts))
        for x in inner:
            if canvas.get(x, top + 7) not in (frame, ink):
                raise ValueError(f"status badge {badge}: unexpected bottom frame at x={x}")
            canvas.set(x, top + 7, frame)
            for y in range(top + 1, top + 7):
                canvas.set(x, y, background)
        if word_width(word, GLYPHS) + TEXT_LEFT > INNER_WIDTH:
            raise ValueError(f"{word} does not fit a status badge")
        draw_word(canvas, inner.start + TEXT_LEFT, top + 1, word, GLYPHS, ink)
    return canvas.tobytes()


def apply(context):
    rom = context.rom
    reports = []
    for offset, width, frame_x, ink, badges in RAW_SHEETS:
        size = width * badges * 8 // 2
        new = redraw_badges(bytes(rom[offset:offset + size]), width, frame_x, ink, badges)
        if not context.dry_run:
            rom[offset:offset + size] = new
        reports.append(f"0x{offset:X}")
    for offset, width, frame_x, ink, badges in LZ_SHEETS:
        data, _length = decompress(rom, offset)
        new = redraw_badges(data, width, frame_x, ink, badges)
        target, packed = write_lz_stream(context, offset, new)
        reports.append(f"0x{offset:X}->0x{target:X} ({packed} bytes)")
    return {
        "kind": "russian_status_badges",
        "words": list(WORDS),
        "writes": len(reports),
        "sheets": reports,
    }
