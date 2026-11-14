#!/usr/bin/env python3
"""Build resources/ru_terms.json: official Russian move/ability/item names.

PokeAPI has no Russian, and Bulbapedia's consolidated "List of X in other
languages" pages omit Russian (the mainline games were never localized to
Russian). However, individual Bulbapedia articles carry a `ru=` field in their
`{{langtable}}` for entries that got an official Russian name via the TCG,
Pokémon GO, or Pokémon UNITE. This script fetches those articles for every
move/ability/item present in the extracted game text and emits a lookup table
of English -> Russian.

Entries without an official Russian name are left out; the pipeline falls back
to the LLM for those (the glossary already pins the high-frequency terms).

Run: python scripts/build_ru_terms.py [--input out/unbound-texts-prepared.json]
"""

from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://bulbapedia.bulbagarden.net/w/api.php"
CACHE_PATH = ROOT / ".cache" / "bulbapedia" / "ru_terms_pages.json"
OUTPUT_PATH = ROOT / "resources" / "ru_terms.json"

USER_AGENT = "unbound-translator/1.0 (build script)"
BATCH_SIZE = 50

# English name -> Bulbapedia article title. Moves and abilities carry a
# disambiguation suffix; items usually do not (the API resolves redirects).
PAGE_TEMPLATES = {
    "move_names": "{name} (move)",
    "ability_names": "{name} (Ability)",
    "item_names": "{name}",
}

# Some items collide with a non-item article and need the "(item)" suffix.
ITEM_FALLBACK_SUFFIX = " (item)"

# Regexes for the {{langtable}} Russian field. The value is often annotated
# with ''{{tt|*|note}}'' and/or a ''Romanization'', and occasionally lists two
# spellings with a slash.
RU_FIELD_RE = re.compile(r"\bru=([^\n|}]+)")


def sentence_case(value: str) -> str:
    # Bulbapedia Title-Cases these; the established Russian game style is
    # sentence case ("Огненный кулак", not "Огненный Кулак").
    if not value:
        return value
    lowered = value.lower()
    return lowered[0].upper() + lowered[1:]


def extract_russian(wikitext: str) -> str | None:
    match = RU_FIELD_RE.search(wikitext or "")
    if not match:
        return None
    value = match.group(1)
    # Cut at the start of a romanization/italic annotation. Romanizations may
    # contain single quotes, so we split on the doubled '' delimiter instead of
    # trying to match a balanced pair.
    value = value.split("''")[0]
    # Cut at a second form ("...'<br>...") and any {{...}} annotation.
    value = value.split("<br")[0]
    value = value.split("{{")[0]
    value = value.split("/", maxsplit=1)[0]
    value = value.strip().strip("'\"")
    if not value or "[" in value or value == "—":
        return None
    return sentence_case(value)


def fetch_pages(titles: list[str]) -> dict[str, str]:
    """Fetch raw wikitext for article titles, 50 at a time, with caching."""
    if CACHE_PATH.exists():
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    else:
        cached = {}

    missing = [t for t in titles if t not in cached]
    for start in range(0, len(missing), BATCH_SIZE):
        chunk = missing[start : start + BATCH_SIZE]
        params = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
            "titles": "|".join(chunk),
        }
        url = API + "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    payload = json.load(response)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        for page in payload.get("query", {}).get("pages", []):
            revisions = page.get("revisions")
            if not revisions:
                cached[page["title"]] = ""
                continue
            slots = revisions[0].get("slots", {})
            content = slots.get("main", {}).get("content", "")
            cached[page["title"]] = content
        time.sleep(0.5)

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(
        json.dumps(cached, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {t: cached.get(t, "") for t in titles}


def collect_english_names(data) -> dict[str, list[str]]:
    by_category: dict[str, list[str]] = {
        "move_names": [],
        "ability_names": [],
        "item_names": [],
    }
    seen: dict[str, set[str]] = {k: set() for k in by_category}
    for entry in data.get("entries", []):
        category = entry.get("category")
        if category not in by_category:
            continue
        source = entry.get("translation_source")
        if not isinstance(source, str):
            source = entry.get("original", "")
        source = source.strip().strip('"').strip()
        if not source or "?" in source or source in seen[category]:
            continue
        seen[category].add(source)
        by_category[category].append(source)
    return by_category


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def build_titles(names: dict[str, list[str]]) -> dict[str, list[str]]:
    titles: dict[str, list[str]] = {}
    for category, entries in names.items():
        template = PAGE_TEMPLATES[category]
        titles[category] = [template.format(name=name) for name in entries]
    return titles


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=str(ROOT / "out" / "unbound-texts-prepared.json"))
    args = parser.parse_args()

    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    names = collect_english_names(data)

    title_map = build_titles(names)
    all_titles = [t for category_titles in title_map.values() for t in category_titles]
    print(f"fetching {len(all_titles)} articles from Bulbapedia...")
    content = fetch_pages(all_titles)

    document = {"language": "ru", "source": "Bulbapedia article langtables (official TCG/GO/UNITE spellings)"}
    total_found = 0
    total_missing = 0
    for category, category_titles in title_map.items():
        entries = names[category]
        rows = []
        for name, title in zip(entries, category_titles):
            wikitext = content.get(title, "")
            russian = extract_russian(wikitext)
            if not russian and category == "item_names":
                fallback = title + ITEM_FALLBACK_SUFFIX
                if fallback in content:
                    russian = extract_russian(content[fallback])
            if russian:
                rows.append({"english": name, "russian": russian})
            else:
                total_missing += 1
        document[category] = rows
        print(f"  {category}: {len(rows)}/{len(entries)} with official Russian")
        total_found += len(rows)

    document["count"] = total_found
    document["missing"] = total_missing
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUTPUT_PATH} ({total_found} found, {total_missing} missing)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
