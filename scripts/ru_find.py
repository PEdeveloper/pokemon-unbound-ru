# -*- coding: utf-8 -*-
"""Find strings of the Russian translation by English or Russian text.

    python scripts/ru_find.py "Pretty Wing"            in any field
    python scripts/ru_find.py "Крыло" --ru             Russian only
    python scripts/ru_find.py "Wing" --en --category item_names
    python scripts/ru_find.py "Остат(ки|ков)" --regex
    python scripts/ru_find.py scr_1A7137               an ID

Matching ignores case and line breaks. Each hit shows the ID, its category
and texts file, and the text as the game reads it ("\\n" is a new row); edit
it with scripts/ru_edit.py ID "...".
"""
from __future__ import annotations

import argparse
import re
import sys

from ru_texts import ROOT, Translation


def flat(text):
    return text.replace("\n", "\\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query")
    fields = parser.add_mutually_exclusive_group()
    fields.add_argument("--en", action="store_true", help="search the English only")
    fields.add_argument("--ru", action="store_true", help="search the Russian only")
    parser.add_argument("--regex", action="store_true", help="the query is a regular expression")
    parser.add_argument("--category", help="only this category (see entries.json)")
    parser.add_argument("--untranslated", action="store_true", help="only entries without Russian")
    parser.add_argument("--limit", type=int, default=30, help="show at most this many hits (0 = all)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        pattern = re.compile(args.query if args.regex else re.escape(args.query), re.IGNORECASE)
    except re.error as error:
        parser.error(f"bad regular expression: {error}")
    translation = Translation()

    def matches(value):
        return isinstance(value, str) and bool(pattern.search(value.replace("\n", " ")))

    hits = 0
    for record in translation.entries:
        entry_id = record["id"]
        if args.category and record["category"] != args.category:
            continue
        text = translation.texts.get(entry_id, {})
        if args.untranslated and "ru" in text:
            continue
        if args.en:
            found = matches(text.get("en"))
        elif args.ru:
            found = matches(text.get("ru")) or matches(text.get("ru_fixed"))
        else:
            found = any(matches(value) for value in (entry_id, text.get("en"), text.get("ru"),
                                                     text.get("ru_fixed"), text.get("note")))
        if not found:
            continue
        hits += 1
        if args.limit and hits > args.limit:
            continue
        where = translation.files[entry_id].relative_to(ROOT)
        print(f"{entry_id}  [{record['category']}]  {where}")
        print(f"  EN: {flat(text.get('en', ''))}")
        if "ru" in text:
            print(f"  RU: {flat(text['ru'])}")
        if text.get("ru_fixed"):
            print(f"  RU_FIXED: {flat(text['ru_fixed'])}")
        if text.get("note"):
            print(f"  NOTE: {text['note']}")
    shown = hits if not args.limit else min(hits, args.limit)
    print(f"{hits} hit(s)" + ("" if shown == hits else f", first {shown} shown (--limit 0 shows all)"))


if __name__ == "__main__":
    main()
