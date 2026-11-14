"""Cyrillic (Russian) font support for Pokemon Unbound.

Unbound's font data uses four packed 2bpp pixels per byte. Although the
vanilla FireRed source has a different half-row lookup path, the Unbound ROM's
existing Latin glyphs and the working in-game reference build confirm that its
renderer expects the direct packed-pair layout used here: pair 11 is treated as
background and pairs 00/01/10 are background/foreground/shadow.

Each glyph is a 16x16 cell made of four 8x8 tiles; the renderer draws the top
14 rows. The separate Russian FireRed ROM is useful for visual metrics, but
its vanilla half-row table must not be copied into Unbound.

This module decodes/encodes that format and retains the GNU Unifont builder as
an offline fallback. The release Russian atlas is extracted from the local
Russian FireRed reference ROM in ``lib.ru_reference_font`` and copied into the
same Latin letter slots.
"""

from __future__ import annotations

from lib.pcs_text import (
    RU_UPPER,
    RU_LOWER,
    RU_UPPER_EXTRA_BYTES,
    RU_LOWER_EXTRA_BYTES,
)

# The four full-width Latin fonts share the same glyph/width layout. Each is
# 512 glyphs (64 bytes each) followed by a 256-byte width table. Offsets are
# for Pokemon Unbound v2.1.1.1 (MD5 9cad8e771940e7f7094d13911552cef0).
FONT_OFFSETS = (
    (0x1F3100, 0x1FB100),  # NormalCopy1
    (0x1FF300, 0x207300),  # Normal
    (0x20F618, 0x217618),  # Male
    (0x21F930, 0x227930),  # Female
)

GLYPHS_PER_FONT = 512
GLYPH_SIZE = 64
WIDTH_TABLE_SIZE = 256

_BG = 0
_FG = 1
_SHADOW = 2


def _decode_byte(byte: int) -> list[int]:
    """Decode one byte into 4 pixels (leftmost first), each 0-3 (2bpp)."""
    return [
        (byte >> 6) & 3,
        (byte >> 4) & 3,
        (byte >> 2) & 3,
        (byte >> 0) & 3,
    ]


def _encode_byte(pixels: list[int]) -> int:
    """Encode 4 pixels (leftmost first, 0-3) into one byte."""
    return sum((pixel & 3) << (2 * (3 - index)) for index, pixel in enumerate(pixels))


def decode_glyph(data: bytes, glyph_id: int) -> list[list[int]]:
    """Decode one glyph into 16 rows x 16 columns of 0-3 pixel values.

    Each 8x8 tile is 8 rows of 2 bytes. The engine renders the high byte's
    half-row first and the low byte's half-row second; within each half-row
    the high 2-bit pair is on the left.
    """
    start = glyph_id * GLYPH_SIZE
    glyph = data[start : start + GLYPH_SIZE]
    rows: list[list[int]] = []
    for tile_y in range(2):
        for row in range(8):
            bits: list[int] = []
            for tile_x in range(2):
                tile = glyph[(tile_y * 2 + tile_x) * 16 : (tile_y * 2 + tile_x) * 16 + 16]
                # DecompressGlyphTile reads a little-endian half-row word,
                # then its packed lookup result places the high byte first on
                # screen, followed by the low byte.
                right = tile[row * 2]       # low byte = second/right half
                left = tile[row * 2 + 1]    # high byte = first/left half
                bits.extend(_decode_byte(left))
                bits.extend(_decode_byte(right))

            rows.append(bits)
    return rows


def encode_glyph(rows: list[list[int]]) -> bytes:
    """Encode 16 rows x 16 columns of 0-3 pixel values into 64 bytes."""
    out = bytearray()
    for tile_y in range(2):
        for tile_x in range(2):
            tile = bytearray()
            for row in range(8):
                pixels = rows[tile_y * 8 + row][tile_x * 8 : tile_x * 8 + 8]
                # DecompressGlyphTile renders the high half-row first, so
                # the low byte stores the right half and the high byte the
                # left half.
                tile.append(_encode_byte(pixels[4:8]))  # low byte = right four pixels
                tile.append(_encode_byte(pixels[0:4]))  # high byte = left four pixels
            out.extend(tile)
    return bytes(out)


def render_glyph(rows: list[list[int]], height: int = 14) -> str:
    """Render a glyph as ASCII art for inspection."""
    return "\n".join(
        "".join(
            "#" if pixel == _FG else "s" if pixel == _SHADOW else "."
            for pixel in row
        )
        for row in rows[:height]
    )


def parse_unifont_hex(path: str) -> dict[int, list[list[int]]]:
    """Parse a GNU Unifont .hex file into {codepoint: rows of 0/1 pixels}."""
    glyphs: dict[int, list[list[int]]] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or ":" not in line:
                continue
            cp_text, data = line.split(":", 1)
            try:
                codepoint = int(cp_text, 16)
            except ValueError:
                continue
            width = 16 if len(data) == 64 else 8
            rows: list[list[int]] = []
            for row in range(len(data) // (width // 4)):
                segment = data[row * width // 4 : (row + 1) * width // 4]
                bits: list[int] = []
                for byte in bytes.fromhex(segment):
                    for bit in range(7, -1, -1):
                        bits.append((byte >> bit) & 1)
                rows.append(bits)
            glyphs[codepoint] = rows
    return glyphs


def _ink_width(row: list[int]) -> int:
    filled = [index for index, pixel in enumerate(row) if pixel in (_FG, _SHADOW)]
    if not filled:
        return 0
    return filled[-1] - filled[0] + 1


def _fg_width(row: list[int]) -> int:
    filled = [index for index, pixel in enumerate(row) if pixel == _FG]
    if not filled:
        return 0
    return filled[-1] - filled[0] + 1


# Unifont draws its baseline at row 13 (descenders run to row 15) while the
# game font draws its baseline at row 10 (descenders run to row 12). Shifting
# Unifont rows up by this many rows aligns the two baselines.
_BASELINE_SHIFT = 3

# The original FireRed Latin glyphs occupy roughly six pixels of an eight-pixel
# cell. Unifont's Cyrillic glyphs are eight pixels wide, which makes otherwise
# correctly wrapped Russian dialogue overflow vertically into extra pages. Draw
# the Cyrillic body into seven columns so its visual weight stays readable while
# its advances remain close to the stock font.
_COMPACT_CONTENT_WIDTH = 7


def unifont_to_game_glyph(source_rows: list[list[int]]) -> list[list[int]]:
    """Convert a 16-row Unifont glyph into a 16x16 game glyph.

    The glyph is left-aligned in the 8px content area (columns 0-7), shifted up
    so the Unifont baseline lands on the game baseline, drawn with value 1
    (foreground), and given the same left + down drop shadow (value 2) that the
    bundled Latin font uses.
    """
    width = len(source_rows[0]) if source_rows else 0
    if width not in (8, 16):
        raise ValueError(f"Unexpected Unifont glyph width: {width}")

    game: list[list[int]] = [[_BG] * 16 for _ in range(16)]
    for source_row, row in enumerate(source_rows):
        game_row = source_row - _BASELINE_SHIFT
        if 0 <= game_row < 16:
            for column in range(min(width, 8)):
                if row[column]:
                    compact_column = min(
                        _COMPACT_CONTENT_WIDTH - 1,
                        column * _COMPACT_CONTENT_WIDTH // 8,
                    )
                    game[game_row][compact_column] = _FG

    # Drop shadow: one pixel left and one pixel down of every foreground pixel.
    foreground = [
        (row, column)
        for row in range(16)
        for column in range(16)
        if game[row][column] == _FG
    ]
    for row, column in foreground:
        if column - 1 >= 0 and game[row][column - 1] == _BG:
            game[row][column - 1] = _SHADOW
        if row + 1 < 16 and game[row + 1][column] == _BG:
            game[row + 1][column] = _SHADOW

    return game


def _add_diaeresis(rows: list[list[int]]) -> None:
    """Add the two-dot diaeresis (for Ё/ё) above a glyph.

    The game font draws its caps starting two rows lower than the Unifont caps
    this module produces, so there is only one free row above a cap. A compact
    single-row diaeresis (fg dot plus a left shadow) fits there without
    colliding with the letter body.
    """
    for column in (2, 5):
        rows[0][column] = _SHADOW
    for column in (3, 6):
        rows[0][column] = _FG


def build_russian_glyphs(unifont: dict[int, list[list[int]]]) -> tuple[dict[int, bytes], dict[int, int]]:
    """Build Cyrillic glyph bytes and advance widths for every Russian letter slot.

    Returns (byte -> 64-byte glyph, byte -> advance width).
    """
    glyphs: dict[int, bytes] = {}
    widths: dict[int, int] = {}

    upper_bytes = [0xBB + i for i in range(26)] + list(RU_UPPER_EXTRA_BYTES)
    lower_bytes = [0xD5 + i for i in range(26)] + list(RU_LOWER_EXTRA_BYTES)
    pairs = [(ch, b) for ch, b in zip(RU_UPPER, upper_bytes)] + [
        (ch, b) for ch, b in zip(RU_LOWER, lower_bytes)
    ]

    for char, byte in pairs:
        # Ё/ё reuse the Е/е body with a diaeresis on top.
        base_char = {"Ё": "Е", "ё": "е"}.get(char, char)
        source = unifont.get(ord(base_char))
        if source is None:
            raise KeyError(f"Unifont is missing U+{ord(base_char):04X} ({base_char!r})")

        rows = unifont_to_game_glyph(source)
        if char in "Ёё":
            _add_diaeresis(rows)

        glyphs[byte] = encode_glyph(rows)
        # The engine copies the first `width` columns of the compact glyph, so
        # the advance must reach the rightmost ink column from the cell origin.
        # Using the ink span here clips glyphs whose left side is indented
        # (notably Ъ/Э and their lowercase forms).
        rightmost = max(
            (
                column
                for row in rows[1:14]
                for column, pixel in enumerate(row)
                if pixel in (_FG, _SHADOW)
            ),
            default=3,
        )
        widths[byte] = max(4, min(9, rightmost + 1))

    return glyphs, widths


def build_font_blob(rom: bytes, glyphs: dict[int, bytes]) -> bytes:
    """Return a patched 512-glyph font blob based on the ROM's existing font."""
    base = FONT_OFFSETS[1][0]  # Normal font glyph data
    blob = bytearray(rom[base : base + GLYPHS_PER_FONT * GLYPH_SIZE])
    for byte, glyph in glyphs.items():
        blob[byte * GLYPH_SIZE : (byte + 1) * GLYPH_SIZE] = glyph
    return bytes(blob)


def build_width_table(widths: dict[int, int]) -> list[int]:
    """Return the 256-entry width table with Russian letters overridden."""
    from lib.gen3_font import NORMAL_GLYPH_WIDTHS

    table = list(NORMAL_GLYPH_WIDTHS)
    for byte, width in widths.items():
        table[byte] = width
    return table
