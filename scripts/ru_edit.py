# -*- coding: utf-8 -*-
"""Show or change one string of the Russian translation, with layout checks.

    python scripts/ru_edit.py ID                    show the entry
    python scripts/ru_edit.py ID "Новый текст"      new wording, laid out
                                                    for the entry's window
    python scripts/ru_edit.py ID --file new.txt     wording from a UTF-8 file
    python scripts/ru_edit.py ID "..." --layout     keep the given line breaks
    python scripts/ru_edit.py ID "..." --full       edit "ru" of an entry that
                                                    also has "ru_fixed"
    python scripts/ru_edit.py ID --remove           drop the Russian (English stays)
    python scripts/ru_edit.py ID --note "..."       set the note ("" removes it)
    add --dry-run to check and show without writing

Find IDs with scripts/ru_find.py. Write the text as the game reads it:
runtime tokens such as \\\\13, [player], \\CC0B4201 or \\qo...\\qc stay as in
the English (only the \\qo/\\qc quotes may be added or removed). In a command
line "\\n" means a new row; "\\l" scrolls and an empty row ("\\n\\n") starts a
new page. Without --layout the line breaks are recomputed: rows must fit the
window the English proves, and no word may be lost. Nothing is written while
a check fails.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter

from ru_fix_tools import ROOT, RuFixer, ValueEditor

from lib.gen3_font import text_pixel_width
from lib.translation_tokens import semantic_token_counts, strip_hma_quotes

TYPOGRAPHIC = {"\\qo", "\\qc", "{B4}", "{B3}"}
ROW_RE = re.compile(r"\\l|\\p|\n")


def command_line_text(text):
    """A literal backslash-n typed in a shell is a line break."""
    return re.sub(r"(?<!\\)\\n", "\n", text)


def quote_delta(fixer, entry_id, text):
    current = semantic_token_counts(fixer.value(fixer.by_id[entry_id]))
    new = semantic_token_counts(text)
    return Counter({
        token: new[token] - current[token]
        for token in set(new) | set(current)
        if token in TYPOGRAPHIC and new[token] != current[token]
    })


def show_value(label, value, cmap):
    print(f"{label}:")
    for page in value.split("\n\n"):
        for row in ROW_RE.split(page):
            print(f"  {text_pixel_width(row, cmap):4d}px | {row}")
        print("  ------")


def show(fixer, entry_id):
    entry = fixer.by_id[entry_id]
    translation = fixer.translation
    original = strip_hma_quotes(entry.get("original", ""))
    where = translation.files[entry_id].relative_to(ROOT)
    print(f"{entry_id}  [{entry['category']}]  {where}")
    args = fixer.wrap_args
    budget = fixer.controlfix.entry_pixel_budget(entry, entry.get("original", ""), args, fixer.value(entry), fixer.cmap)
    rows = fixer.controlfix.entry_max_lines(entry, entry.get("original", ""), args)
    # The same caps 004 applies to these windows.
    if entry["category"] == "move_descriptions":
        budget = min(budget or args.move_description_max_pixels, args.move_description_max_pixels)
    elif entry["category"] == "mission_descriptions":
        budget = min(budget or args.mission_description_max_pixels, args.mission_description_max_pixels)
        rows = args.mission_description_max_lines
    limits = []
    if budget:
        limits.append(f"row up to {budget}px")
    if rows:
        limits.append(f"{rows} rows")
    if entry.get("no_relocation") or not entry.get("pointer_sources"):
        limits.append(f"fixed slot {entry.get('byte_length')} bytes")
    if limits:
        print("window: " + ", ".join(limits))
    if entry.get("note"):
        print(f"note: {entry['note']}")
    show_value("EN", original, fixer.cmap)
    if entry.get("translated") != original:
        show_value("RU", entry.get("translated", ""), fixer.cmap)
    else:
        print("RU: (not translated: the English is shown)")
    if isinstance(entry.get("translated_fixed"), str) and entry["translated_fixed"]:
        show_value("RU_FIXED (shown in game)", entry["translated_fixed"], fixer.cmap)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("id")
    parser.add_argument("text", nargs="?")
    parser.add_argument("--file", help="read the new wording from this UTF-8 file")
    parser.add_argument("--layout", action="store_true", help="keep the given line breaks")
    parser.add_argument("--full", action="store_true", help='edit "ru" even if the entry has "ru_fixed"')
    parser.add_argument("--remove", action="store_true", help="drop the Russian; the English stays")
    parser.add_argument("--note", help='set the note ("" removes it)')
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    fixer = RuFixer()
    entry_id = args.id
    if entry_id not in fixer.by_id:
        raise SystemExit(f"{entry_id}: no such entry (search with scripts/ru_find.py)")
    entry = fixer.by_id[entry_id]
    text = args.text
    if args.file:
        text = open(args.file, encoding="utf-8").read().rstrip("\n")
    elif text is not None:
        text = command_line_text(text)

    if text is not None:
        delta = quote_delta(fixer, entry_id, text)
        if args.full:
            ValueEditor(fixer).transform(entry_id, lambda _old: text, fields=("translated",))
        elif args.layout:
            fixer.layout(entry_id, text, tokens=delta)
        else:
            fixer.rewrite(entry_id, text, tokens=delta)
    elif args.remove:
        entry["translated"] = strip_hma_quotes(entry.get("original", ""))
        entry.pop("translated_fixed", None)
        fixer.changed.append(entry_id)
    if args.note is not None:
        if args.note:
            entry["note"] = args.note
        else:
            entry.pop("note", None)
        fixer.changed.append(entry_id)

    if fixer.changed or fixer.errors:
        fixer.save(dry_run=args.dry_run)
    show(fixer, entry_id)


if __name__ == "__main__":
    main()
