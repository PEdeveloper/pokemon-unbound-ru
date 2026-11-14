# -*- coding: utf-8 -*-
"""Check the Russian translation (translation/ru/); the build runs it first.

    python scripts/ru_check.py [--warnings]

Errors (the build stops):
  * texts/ and entries.json disagree: a missing or unknown id, an id in two
    files, an edited "en", a field that is not a string;
  * a character the Russian font cannot draw (it would vanish from the ROM),
    or draws as another letter (é is «ы»: the accented-Latin slots hold
    Щ-Я) unless the English has it too (bytes kept from the source);
  * a value longer than the fixed-size slot it is written into (entries
    without pointer sources or marked no_relocation never move);
  * "ru_fixed" whose runtime buffers differ from "ru" (the injector refuses).

Warnings (listed with --warnings): runtime buffers ([player], [buffer1],
\\\\13, \\?00 ...) that differ from the English. A rewording may merge or drop
one on purpose ("lock [buffer1] up" said once), so each is worth a look.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter

from ru_texts import ENTRIES_NAME, Translation

from lib.pcs_text import RU_LATIN_LOOKALIKES, Charmap
from lib.translation_tokens import TOKEN_RE, semantic_token_counts

RAW_BYTE_RE = re.compile(r"\{[0-9A-Fa-f]{2}\}")
# Runtime buffers: battle buffers, script placeholders, named buffers.
BUFFER_RE = re.compile(r"^(\\\\[0-9A-F]{2}|\\\?[0-9A-F]{2}|\[(player|rival|buffer\d)\])$")


def plain_chars(text):
    return {char for char in RAW_BYTE_RE.sub("", TOKEN_RE.sub("", text)) if char not in "\n\r"}


def unencodable(text, cmap):
    """Characters that would silently vanish when ``text`` is encoded."""
    return sorted(char for char in plain_chars(text) if cmap.encode(char) == b"\xff")


def misdrawn(text, en, cmap):
    """Characters the Russian font draws as another letter, as {char: drawn}."""
    found = {}
    for char in plain_chars(text) - set(en) - set(RU_LATIN_LOOKALIKES) - {"'"}:
        encoded = cmap.encode_char(char)
        drawn = cmap.bytes_to_char.get(encoded[0]) if encoded else None
        if drawn and drawn != char:
            found[char] = drawn
    return found


def buffers(text):
    return Counter({token: n for token, n in semantic_token_counts(text).items() if BUFFER_RE.match(token)})


def is_bound(record):
    """Written in place, never relocated: its slot is the limit."""
    return bool(record.get("no_relocation")) or not record.get("pointer_sources")


def check(translation, cmap=None):
    """Return (errors, warnings) for the whole translation."""
    cmap = cmap or Charmap("ru")
    errors = list(translation.problems())
    warnings = []
    for record in translation.entries:
        entry_id = record["id"]
        text = translation.texts.get(entry_id)
        if not isinstance(text, dict):
            continue
        en = text.get("en", "")
        ru = text.get("ru")
        fixed = text.get("ru_fixed")
        full = ru if isinstance(ru, str) else en
        if isinstance(fixed, str) and fixed and semantic_token_counts(fixed) != semantic_token_counts(full):
            errors.append(f"{entry_id}: ru_fixed and ru have different runtime buffers/controls")
        shown = fixed if isinstance(fixed, str) and fixed else full
        if shown == en:
            continue
        bad = unencodable(shown, cmap)
        if bad:
            errors.append(f"{entry_id}: the font cannot draw {''.join(bad)!r}")
        for char, drawn in sorted(misdrawn(shown, en, cmap).items()):
            errors.append(f"{entry_id}: the font draws {char!r} as {drawn!r}")
        if is_bound(record):
            size = len(cmap.encode(shown))
            if size > int(record.get("byte_length") or 0):
                errors.append(
                    f"{entry_id}: {size} bytes do not fit the {record.get('byte_length')}-byte slot"
                )
        expected, actual = buffers(en), buffers(shown)
        if expected != actual:
            missing = dict(expected - actual)
            extra = dict(actual - expected)
            warnings.append(f"{entry_id}: buffers differ from the English (missing {missing}, extra {extra})")
    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--warnings", action="store_true", help="list every warning")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    translation = Translation()
    errors, warnings = check(translation)
    texts = len(list(translation.texts_dir.glob("*.json")))
    translated = sum(1 for text in translation.texts.values() if isinstance(text, dict) and "ru" in text)
    print(f"{len(translation.entries)} entries in {ENTRIES_NAME}, {texts} texts files, {translated} translated")
    for line in errors:
        print(f"ERROR   {line}")
    if args.warnings:
        for line in warnings:
            print(f"WARNING {line}")
    print(f"{len(errors)} error(s), {len(warnings)} warning(s)"
          + ("" if args.warnings or not warnings else " (--warnings lists them)"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
