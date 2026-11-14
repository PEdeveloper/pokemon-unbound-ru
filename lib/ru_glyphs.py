"""Compact Russian glyph data extracted from the local FireRed reference ROM.

The source atlas is embedded in :mod:`lib.ru_reference_font` so ROM builds are
reproducible and do not depend on the reference ROM being present.
"""

from lib.ru_reference_font import RU_GLYPHS, RU_WIDTHS

__all__ = ["RU_GLYPHS", "RU_WIDTHS"]
