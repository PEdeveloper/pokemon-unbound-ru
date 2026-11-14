# -*- coding: utf-8 -*-
"""The Russian translation as stored in ``translation/ru/``.

``entries.json``
    One technical record per ROM string, in injection order: ``id``,
    ``category``, ``address``, ``pointer_sources``, ``byte_length``, the
    English source string (``original``, in HMA quotes) and the table and
    relocation data 001_extract_unbound_text.py produced. Machine data: the
    injector depends on it and on its order; it is not edited by hand.

``texts/*.json``
    The wording, ``{id: {"en": ..., "ru": ..., "ru_fixed": ..., "note": ...}}``:

    * ``en``       the English source, repeated for reading (never edited);
    * ``ru``       what the game shows; absent = the English stays;
    * ``ru_fixed`` the variant for a fixed-size slot (move/item/species
                   names...); when present the game shows it instead of ``ru``;
    * ``note``     why an entry is unusual (data mistaken for text, a tail
                   shared with another string...).

    Any file may hold any id; ``scripts_*.json`` split the dialogue by ROM
    address, every other file is one category.

:func:`Translation.document` assembles both into the controlfixed JSON
(``{"entries": [...]}``) that 005_hybrid_injector.py and
004_controlfix_translations.py read.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.translation_tokens import strip_hma_quotes  # noqa: E402

TRANSLATION_DIR = ROOT / "translation" / "ru"
ENTRIES_NAME = "entries.json"
TEXTS_NAME = "texts"
TEXT_FIELDS = ("en", "ru", "ru_fixed", "note")
# Fields of an assembled entry that come from the wording, not entries.json.
WORDING_FIELDS = ("translated", "translated_fixed", "note")


def dump_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def load_json(path):
    """Parse one store file; a hand-editing slip names the file and spot."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"{path}: line {error.lineno}, column {error.colno}: {error.msg}") from None


def write_entries(entries, path):
    """One record per line: small diffs, and the file stays greppable."""
    lines = ",\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries)
    Path(path).write_text(f"[\n{lines}\n]\n", encoding="utf-8")


def text_record(entry):
    """The wording of an assembled/controlfixed entry as a texts record."""
    en = strip_hma_quotes(entry.get("original", ""))
    record = {"en": en}
    translated = entry.get("translated")
    if isinstance(translated, str) and translated != en:
        record["ru"] = translated
    fixed = entry.get("translated_fixed")
    if isinstance(fixed, str):
        record["ru_fixed"] = fixed
    if entry.get("note"):
        record["note"] = entry["note"]
    return record


class Translation:
    """entries.json + texts/*.json, with the assembled controlfixed view."""

    def __init__(self, directory=TRANSLATION_DIR):
        self.directory = Path(directory)
        self.entries_path = self.directory / ENTRIES_NAME
        self.texts_dir = self.directory / TEXTS_NAME
        self.entries = load_json(self.entries_path)
        self.records = {entry["id"]: entry for entry in self.entries}
        self.texts = {}
        self.files = {}
        self.file_order = {}
        self.duplicates = []
        for path in sorted(self.texts_dir.glob("*.json")):
            data = load_json(path)
            self.file_order[path] = list(data)
            for entry_id, record in data.items():
                if entry_id in self.texts:
                    self.duplicates.append((entry_id, self.files[entry_id].name, path.name))
                self.texts[entry_id] = record
                self.files[entry_id] = path
        self.dirty = set()

    # ------------------------------------------------------------- assembly
    def entry(self, entry_id):
        """The controlfixed entry for one id (a fresh dict)."""
        entry = dict(self.records[entry_id])
        text = self.texts.get(entry_id, {})
        en = strip_hma_quotes(entry.get("original", ""))
        ru = text.get("ru")
        entry["translated"] = ru if isinstance(ru, str) else en
        fixed = text.get("ru_fixed")
        if isinstance(fixed, str):
            entry["translated_fixed"] = fixed
        if text.get("note"):
            entry["note"] = text["note"]
        return entry

    def document(self):
        """``{"entries": [...]}`` in injection order, as the injector reads it."""
        return {"entries": [self.entry(record["id"]) for record in self.entries]}

    # ---------------------------------------------------------------- checks
    def problems(self):
        """Structural problems: ids, the repeated English, field types."""
        found = []
        for entry_id, first, second in self.duplicates:
            found.append(f"{entry_id}: in both {first} and {second}")
        for entry_id in self.records:
            if entry_id not in self.texts:
                found.append(f"{entry_id}: no record in texts/")
        for entry_id, text in self.texts.items():
            where = self.files[entry_id].name
            record = self.records.get(entry_id)
            if record is None:
                found.append(f"{where}: {entry_id} is not in {ENTRIES_NAME}")
                continue
            if not isinstance(text, dict):
                found.append(f"{where}: {entry_id} is not an object")
                continue
            unknown = sorted(set(text) - set(TEXT_FIELDS))
            if unknown:
                found.append(f"{where}: {entry_id} has unknown fields {unknown}")
            for field in TEXT_FIELDS:
                if field in text and not isinstance(text[field], str):
                    found.append(f"{where}: {entry_id}.{field} is not a string")
            if text.get("en") != strip_hma_quotes(record.get("original", "")):
                found.append(f"{where}: {entry_id}.en differs from the ROM source; do not edit en")
        return found

    # ---------------------------------------------------------------- edits
    def update(self, entry):
        """Store the wording of an edited assembled entry."""
        entry_id = entry["id"]
        record = text_record(entry)
        if self.texts.get(entry_id) != record:
            self.texts[entry_id] = record
            self.dirty.add(self.files[entry_id])

    def save(self):
        """Write the texts files that changed; returns their paths."""
        written = []
        for path in sorted(self.dirty):
            data = {entry_id: self.texts[entry_id] for entry_id in self.file_order[path]}
            path.write_text(dump_json(data), encoding="utf-8")
            written.append(path)
        self.dirty.clear()
        return written
