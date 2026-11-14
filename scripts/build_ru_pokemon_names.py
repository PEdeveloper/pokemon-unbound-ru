#!/usr/bin/env python3
"""Build resources/ru_pokemon_names.json from Bulbapedia's official list.

Pokémon Unbound ships gen 1-8 species (national Pokédex 1-898), and PokeAPI
has no Russian names, so the LLM would otherwise guess/transliterate them. This
script fetches the official Russian spellings (Bulbapedia's "List of Russian
Pokémon names") and emits a machine-readable table.

The game stores species names in fixed 11-byte slots (10 visible characters,
no relocation), so the 13 official names longer than 10 characters are given
shortened forms via COMPACT_OVERRIDES (kept clearly listed for review).

Run: python scripts/build_ru_pokemon_names.py
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WIKITEXT_URL = (
    "https://bulbapedia.bulbagarden.net/w/api.php"
    "?action=parse&page=List_of_Russian_Pok%C3%A9mon_names"
    "&prop=wikitext&format=json&formatversion=2"
)
CACHE_PATH = ROOT / ".cache" / "bulbapedia" / "ru_names.wikitext"
OUTPUT_PATH = ROOT / "resources" / "ru_pokemon_names.json"

MAX_SPECIES = 905  # gen 8 (Sword/Shield) + the Hisui forms Unbound ships

ROW_RE = re.compile(r"\{\{Lop/foreign\|(\d{4})\|([^|]*)\|ru\|([^|]*)\|")

# Official Russian names longer than the game's 10-character slot, with the
# shortened form actually written into the ROM. Review these by hand.
COMPACT_OVERRIDES = {
    39: "Джигглипаф",    # Jigglypuff  (official: Джигглипафф)
    103: "Экзегкьютр",   # Exeggutor   (official: Экзегкьютор)
    122: "М-р Майм",     # Mr. Mime    (official: Мистер Майм)
    142: "Аэродактил",   # Aerodactyl  (official: Аэродактиль)
    160: "Фералигатр",   # Feraligatr  (official: Фералигейтор)
    439: "Майм-Джун",    # Mime Jr.    (official: Майм-Джуниор)
    534: "Конкельдур",   # Conkeldurr  (official: Конкельдурр)
    740: "Крабминабл",   # Crabominable(official: Крабаминабл)
    776: "Тартонэйтр",   # Turtonator  (official: Тартонэйтор)
    822: "Корвисквай",   # Corvisquire (official: Корвисквайр)
    849: "Токстрисит",   # Toxtricity  (official: Токстрисити)
    866: "М-р Райм",     # Mr. Rime    (official: Мистер Райм)
    874: "Стонжорнер",   # Stonjourner (official: Стонджорнер)
    902: "Баскулджен",    # Basculegion (official: Баскулиджен)
}


def fetch_wikitext() -> str:
    if CACHE_PATH.exists():
        return CACHE_PATH.read_text(encoding="utf-8")
    request = urllib.request.Request(
        WIKITEXT_URL,
        headers={"User-Agent": "unbound-translator/1.0 (build script)"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    wikitext = payload["parse"]["wikitext"]
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(wikitext, encoding="utf-8")
    return wikitext


def parse_rows(wikitext: str) -> dict[int, tuple[str, str]]:
    rows: dict[int, tuple[str, str]] = {}
    for ndex, english, russian in ROW_RE.findall(wikitext):
        if "{{" in english or "{{" in russian:
            continue
        number = int(ndex)
        if number in rows:
            continue
        # Nidoran♀/♂ carry a gender glyph that the game already renders via a
        # separate control token, so drop the symbol from the stored name.
        russian = russian.replace("♀", "").replace("♂", "")
        rows[number] = (english, russian)
    return rows


def main() -> int:
    rows = parse_rows(fetch_wikitext())

    missing = [n for n in range(1, MAX_SPECIES + 1) if n not in rows]
    if missing:
        raise SystemExit(f"missing species in source: {missing[:10]}")

    names = []
    problems = []
    for number in range(1, MAX_SPECIES + 1):
        english, russian = rows[number]
        russian = COMPACT_OVERRIDES.get(number, russian)
        if len(russian) > 10:
            problems.append(f"#{number} {english}: {russian} ({len(russian)} chars)")
        names.append({"english": english, "russian": russian})

    if problems:
        raise SystemExit("names still over 10 characters:\n" + "\n".join(problems))

    document = {
        "language": "ru",
        "source": "Bulbapedia 'List of Russian Pokémon names' (official spellings)",
        "note": (
            "National Pokédex 1-905. 14 official names exceed the game's fixed "
            "10-character species-name slot and were given shortened forms; see "
            "COMPACT_OVERRIDES in scripts/build_ru_pokemon_names.py."
        ),
        "count": len(names),
        "names": names,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUTPUT_PATH} ({len(names)} species)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
