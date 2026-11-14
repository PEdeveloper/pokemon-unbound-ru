"""Offline official Russian Pokémon names (PokeAPI has no Russian).

The game's ``pokemon_names`` entries are indexed by Unbound's internal species
number, which does not follow the national Pokédex, so entries are matched by
their English name instead of by index. The table lives in
``resources/ru_pokemon_names.json`` (built reproducibly by
``scripts/build_ru_pokemon_names.py`` from Bulbapedia's official list).
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

NAMES_PATH = Path(__file__).resolve().parent.parent / "resources" / "ru_pokemon_names.json"

SEMANTIC_PLACEHOLDER_RE = re.compile(r"\[[a-z][a-z0-9-]*-[0-9]+\]")

# Unbound abbreviates some species names to fit the fixed 10-character slot
# (e.g. "Barraskewda" -> "Baraskewda"). Map those back to the canonical
# English key so the official Russian name is still found.
GAME_TRUNCATED_ALIASES = {
    "baraskewda": "barraskewda",
    "basculegon": "basculegion",
    "blacphalon": "blacephalon",
    "centskorch": "centiskorch",
    "corvknight": "corviknight",
    "corvsquire": "corvisquire",
    "crabminble": "crabominable",
    "fletchindr": "fletchinder",
    "poltegeist": "polteageist",
    "stonjorner": "stonjourner",
}

# Game-specific entries that are not species on Bulbapedia's list.
EXTRA_NAMES = {
    "egg": "Яйцо",
}

# Cyrillic letters used for the Unown letter forms ("Unown B" -> "Аноун Б").
UNOWN_LETTERS = {
    "A": "А", "B": "Б", "C": "Ц", "D": "Д", "E": "Е", "F": "Ф", "G": "Г",
    "H": "Х", "I": "И", "J": "Ж", "K": "К", "L": "Л", "M": "М", "N": "Н",
    "O": "О", "P": "П", "Q": "К", "R": "Р", "S": "С", "T": "Т", "U": "У",
    "V": "В", "W": "В", "X": "Х", "Y": "У", "Z": "З",
    "!": "!", "?": "?",
}


def normalize_name(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def load_names() -> list[dict]:
    return json.loads(NAMES_PATH.read_text(encoding="utf-8"))["names"]


def build_lookup() -> dict[str, str]:
    lookup = {
        normalize_name(row["english"]): row["russian"]
        for row in load_names()
    }
    for truncated, canonical in GAME_TRUNCATED_ALIASES.items():
        lookup.setdefault(truncated, lookup[canonical])
    lookup.update(EXTRA_NAMES)
    return lookup


_LOOKUP = build_lookup()


def _resolve(base: str) -> str | None:
    key = normalize_name(base)
    russian = _LOOKUP.get(key)
    if russian is not None:
        return russian
    if base.startswith("Unown "):
        letter = base[len("Unown "):].strip().upper()
        return "Аноун " + UNOWN_LETTERS.get(letter, letter)
    return None


def apply_ru_pokemon_names(entries) -> int:
    """Set ``entry["translated"]`` for pokemon_names entries with a known name.

    Returns the number of entries filled in. Entries that already carry a
    translation are left untouched; unknown names (placeholders and eggs other
    than "Egg") are left for the LLM pass.
    """
    applied = 0
    for entry in entries:
        if entry.get("category") != "pokemon_names":
            continue
        if isinstance(entry.get("translated"), str) and entry["translated"].strip():
            continue
        source = entry.get("translation_source")
        if not isinstance(source, str) or not source.strip():
            continue
        base = SEMANTIC_PLACEHOLDER_RE.sub("", source).strip()
        russian = _resolve(base)
        if not russian:
            continue
        translated = source.replace(base, russian, 1) if base and base != source else russian
        entry["translated"] = translated
        applied += 1
    return applied
