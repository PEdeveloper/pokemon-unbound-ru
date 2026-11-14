# -*- coding: utf-8 -*-
"""Layout and safety machinery for edits of the Russian translation.

:class:`RuFixer` edits ``translation/ru/`` (see scripts/ru_texts.py) through
its assembled controlfixed view and writes the changed texts files back:

* rewritten text is laid out with 004_controlfix_translations.py's own pixel
  layout and re-paginated with scripts/repage_ru_dialogue.py;
* the layout may not drop or change words and must fit the window the
  English source proved;
* semantic tokens stay the same unless the edit declares a delta;
* every character must be encodable by the Russian charmap;
* a ``translated_fixed`` value, a ``no_relocation`` entry and an entry without
  pointer sources must keep fitting their original byte slot.

Edits are expressed on the *flattened* text (layout breaks turned into
spaces), so an edit does not depend on where the current layout wrapped.
Nothing is written while any check fails. scripts/ru_edit.py is the command
line front end.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from lib.gen3_font import text_pixel_width  # noqa: E402
from lib.pcs_text import Charmap  # noqa: E402
from lib.translation_tokens import TOKEN_RE, semantic_token_counts, strip_hma_quotes  # noqa: E402
from ru_texts import Translation  # noqa: E402

WRAP_ARGS = dict(
    target_lang="ru", layout_mode="auto", no_wrap=False, wrap_width=35,
    description_wrap_width=24, plain_script_max_pixels=180,
    move_description_max_pixels=122, ability_description_max_pixels=191,
    ability_description_max_lines=1, ability_description_max_chars=34,
    mission_description_max_pixels=172, mission_description_max_lines=3,
    mission_objective_wrap_width=35, mission_objective_max_lines=2,
    mission_objective_max_total=65, pokedex_description_wrap_width=43,
    pokedex_description_max_lines=3, pokedex_description_max_total=124,
    item_description_wrap_width=34, item_description_max_lines=3,
    mission_name_max_width=0, start_menu_label_max_width=13,
    setting_name_max_width=93,
)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # Registered first, as importlib's recipe does: dataclasses look their
    # module up in sys.modules (001_extract_unbound_text.py needs it).
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------
# Sentence-aware pagination
#
# 004's join_script_lines_like_source deals the wrapped rows out over as many
# pages as the English used. When the Russian needs fewer rows than the
# source had pages, every page still gets a row, so a two-row reply is shown
# as "Удобные, и" [A] "носить легко!". Here pages are cut between sentences
# instead: each page is wrapped on its own, the page count follows the source
# when the sentences allow it, and a sentence is split across pages only when
# it alone does not fit three rows.
# --------------------------------------------------------------------------
PAGE_SPLIT_RE = re.compile(r"\\p|\\pn|\n\s*\n")
ARROW_RE = re.compile(r"\\a[lrud]")
ROW_SPLIT_RE = re.compile(r"\n|\\l|\\n")
# Tokens that may trail the punctuation that ends a sentence.
TRAILING_TOKENS_RE = re.compile(
    r"(?:\\qc|\\CC08[0-9A-F]{2}|\[(?!player\]|rival\]|buffer)[a-z_0-9]+\]|[\"'»\)])+$"
)
ABBREVIATIONS = {"проф.", "ур.", "т.д.", "т.е.", "д.", "г.", "им.", "ст.", "др."}
# A page break after a pause (\.) is fine, after a full stop it is better.
PAUSE_COST = 0.7
SPLIT_SENTENCE_COST = 3.0
SCROLL_PAGE_COST = 1.5
SHORT_PAGE_COST = 0.3
PAGE_COUNT_COST = 2.5
ALIGN_COST = 4.0


def sentence_end(word):
    """0 = ends a sentence, PAUSE_COST = ends on a pause, None = mid-sentence."""
    bare = TRAILING_TOKENS_RE.sub("", word)
    if bare.lower() in ABBREVIATIONS:
        return None
    if bare.endswith("\\.") or bare.endswith("\\.?"):
        return PAUSE_COST
    if bare and bare[-1] in ".!?…":
        return 0.0
    return None


ENGLISH_ABBREVIATIONS = {"prof.", "mr.", "mrs.", "ms.", "dr.", "st.", "lv.", "no.", "vs.", "jr.", "sr."}


def english_sentence_end(word):
    bare = TRAILING_TOKENS_RE.sub("", word)
    if bare.lower() in ENGLISH_ABBREVIATIONS:
        return False
    return bool(bare) and bare[-1] in ".!?…"


def is_mid_sentence_page_break(text):
    """Whether a one-row page of ``text`` stops in the middle of a sentence."""
    pages = text.split("\n\n")
    for page in pages[:-1]:
        rows = [row for row in ROW_SPLIT_RE.split(page) if row.strip()]
        words = page.split()
        if len(rows) == 1 and words and sentence_end(words[-1]) is None:
            return True
    return False


class RuFixer:
    def __init__(self, translation=None):
        self.translation = translation if translation is not None else Translation()
        self.controlfix = load_module("ru_fix_controlfix", ROOT / "004_controlfix_translations.py")
        self.repage = load_module("ru_fix_repage", ROOT / "scripts" / "repage_ru_dialogue.py")
        self.cmap = Charmap("ru")
        self.final = self.translation.document()
        self.by_id = {entry["id"]: entry for entry in self.final["entries"]}
        self.originals = {entry["id"]: entry.get("original", "") for entry in self.final["entries"]}
        budgets, max_lines = self.controlfix.build_source_layout(self.final["entries"], self.originals)
        self.wrap_args = argparse.Namespace(
            **WRAP_ARGS,
            wrap_categories=self.controlfix.DEFAULT_WRAP_CATEGORIES,
            source_pixel_budgets=budgets,
            category_max_lines=max_lines,
        )
        self.wrap_categories = {
            category.strip()
            for category in self.controlfix.DEFAULT_WRAP_CATEGORIES.split(",")
            if category.strip()
        } | self.controlfix.PIXEL_LAYOUT_EXTRA_CATEGORIES
        self.twins = {}
        for entry in self.final["entries"]:
            self.twins.setdefault(entry.get("original"), []).append(entry["id"])
        self.errors = []
        self.changed = []
        self.log = []

    # ------------------------------------------------------------------ query
    def entry(self, entry_id):
        try:
            return self.by_id[entry_id]
        except KeyError:
            self.errors.append(f"{entry_id}: no such entry")
            return None

    def value(self, entry):
        fixed = entry.get("translated_fixed")
        if isinstance(fixed, str) and fixed.strip():
            return fixed
        return entry.get("translated") or ""

    def current(self, entry_id):
        entry = self.entry(entry_id)
        return self.repage.flatten(self.value(entry)) if entry else ""

    def original(self, entry):
        return strip_hma_quotes(self.originals.get(entry["id"], entry.get("original", "")))

    # ------------------------------------------------------------------ edits
    def substitute(self, entry_id, *pairs, tokens=None, twins=True):
        """Replace substrings of the flattened text; every ``old`` must occur.

        With ``twins`` the same pairs also apply to entries that share the
        English original when they contain every ``old`` substring.
        """
        targets = [entry_id]
        if twins and self.entry(entry_id):
            for twin in self.twins.get(self.by_id[entry_id].get("original"), []):
                if twin != entry_id and all(old in self.current(twin) for old, _new in pairs):
                    targets.append(twin)
                    self.log.append(f"{twin}: same fix as twin {entry_id}")
        for target in targets:
            text = self.current(target)
            for old, new in pairs:
                count = text.count(old)
                if count != 1:
                    self.errors.append(f"{target}: {old!r} occurs {count} times")
                    continue
                text = text.replace(old, new)
            self.rewrite(target, text, tokens=tokens)

    def rewrite(self, entry_id, text, tokens=None):
        """Replace the whole wording (flattened text) and lay it out again."""
        entry = self.entry(entry_id)
        if not entry:
            return
        text, _ = self.controlfix.normalize_unencodable_text(text, self.cmap)
        self._check_tokens(entry, text, tokens)
        fixed = isinstance(entry.get("translated_fixed"), str) and entry["translated_fixed"].strip()
        if fixed:
            laid = self._wrap_fixed(entry, text)
            self._commit(entry, laid, field="translated_fixed")
        else:
            laid = self._lay_out(entry, text)
            self._commit(entry, laid)

    def layout(self, entry_id, text, tokens=None):
        """Set a hand-made layout verbatim (still checked for overflow)."""
        entry = self.entry(entry_id)
        if not entry:
            return
        self._check_tokens(entry, text, tokens)
        if self._overflows(entry, text):
            self.errors.append(f"{entry_id}: curated layout overflows its window")
        self._commit(entry, text)

    # -------------------------------------------------------------- internals
    def _overflows(self, entry, text):
        """Whether ``text`` overflows the window and is no better than before.

        Name-like slots (Pokémon, moves, maps...) are often flagged by the
        pixel heuristic already; there only a wider value is a regression.
        """
        original = self.original(entry)
        if not self.controlfix.entry_layout_overflows(text, entry, original, self.wrap_args, self.cmap):
            return False
        old = self.value(entry)
        if old and self.controlfix.entry_layout_overflows(old, entry, original, self.wrap_args, self.cmap):
            return self._widest(text) > self._widest(old)
        return True

    def _widest(self, text):
        rows = [row for row in re.split(r"\n|\\[lnp]", text) if row.strip()]
        return max((text_pixel_width(row, self.cmap) for row in rows), default=0)

    def _check_tokens(self, entry, text, delta):
        expected = semantic_token_counts(self.value(entry))
        expected.update(delta or Counter())
        expected = +expected
        actual = semantic_token_counts(text)
        if actual != expected:
            self.errors.append(f"{entry['id']}: tokens {dict(actual)} != {dict(expected)}")
        bad = self.controlfix.unencodable_characters(text, self.cmap)
        if bad:
            self.errors.append(f"{entry['id']}: unencodable {bad}")

    def _lay_out(self, entry, text):
        """Controlfix pixel layout, then the repage pass, with no word loss."""
        original = self.original(entry)
        laid, _wrapped, _long, skipped = self.controlfix.wrap_translation(
            text, entry, original, self.wrap_args, self.wrap_categories, self.cmap
        )
        if skipped:
            self.errors.append(f"{entry['id']}: controlfix refused to wrap")
        candidate = dict(entry, translated=laid)
        if self.repage.eligible(candidate):
            repacked = self.repage.repack(laid)
            if repacked and self.repage.flatten(repacked) == self.repage.flatten(laid):
                laid = repacked
        if is_mid_sentence_page_break(laid):
            laid = self._better_pages(entry, text) or laid
        if self._overflows(entry, laid):
            self.errors.append(f"{entry['id']}: layout overflows its window")
        if self.repage.flatten(laid).replace(" ", "") != self.repage.flatten(text).replace(" ", ""):
            self.errors.append(f"{entry['id']}: layout dropped or changed words")
        return laid

    def paginatable(self, entry):
        """Message-box prose whose pages may be cut between sentences."""
        if entry.get("category") not in ("scripts", "pointer_texts"):
            return False
        if entry.get("translated_fixed") or entry.get("id") in self.repage.SKIP_IDS:
            return False
        text = entry.get("translated") or ""
        if "\\?" in text or "_effective]" in text or self.repage.RAW_BYTE.search(text):
            return False
        if ARROW_RE.search(text):
            # Direction signs: one destination per row, not sentences.
            return False
        letters = [char for char in TOKEN_RE.sub(" ", text) if char.isalpha()]
        cyrillic = sum(1 for char in letters if self.repage.CYRILLIC.match(char))
        return bool(letters) and cyrillic >= 0.7 * len(letters)

    def _better_pages(self, entry, text):
        """Sentence-aware layout if it fits the window, else None."""
        if not self.paginatable(dict(entry, translated=text)):
            return None
        laid = self.paginate(entry, text)
        if not laid or is_mid_sentence_page_break(laid):
            return None
        original = self.original(entry)
        if self.controlfix.entry_layout_overflows(laid, entry, original, self.wrap_args, self.cmap):
            return None
        if self.repage.flatten(laid) != self.repage.flatten(text):
            return None
        return laid

    def paginate(self, entry, text):
        """Cut ``text`` into message-box pages between sentences.

        Pages follow the source's page count and proportions when the
        sentences allow it; a page holds two rows (three with a scroll in a
        scrolling box) and is wrapped against the entry's pixel budget.
        """
        original = self.original(entry)
        budget = self.controlfix.entry_pixel_budget(entry, original, self.wrap_args, text, self.cmap)
        if not budget or budget <= 0:
            return None
        source_rows = self.controlfix.source_page_row_counts(original) or [2]
        scrolls = entry.get("category") == "scripts" or "\\l" in original
        max_rows = 3 if scrolls else max(source_rows)

        def wrap(words):
            return self.controlfix.wrap_words_by_pixels(" ".join(words), budget, self.cmap)

        # Sentences; one longer than a page is cut into page-sized chunks.
        sentences, current = [], []
        for word in text.split():
            current.append(word)
            cost = sentence_end(word)
            if cost is not None:
                sentences.append((current, cost))
                current = []
        if current:
            sentences.append((current, 0.0))
        pieces = []
        for words, cost in sentences:
            rows = wrap(words)
            if len(rows) <= max_rows:
                pieces.append((words, cost))
                continue
            step = 2 if scrolls else max_rows
            for index in range(0, len(rows), step):
                chunk = " ".join(rows[index:index + step]).split()
                last = index + step >= len(rows)
                pieces.append((chunk, cost if last else SPLIT_SENTENCE_COST))
        count = len(pieces)
        page_rows = {}
        for start in range(count):
            words = []
            for end in range(start + 1, count + 1):
                words = words + pieces[end - 1][0]
                rows = wrap(words)
                if len(rows) > max_rows:
                    break
                page_rows[start, end] = rows

        # Where the source turned its pages: the mean of the share of text
        # and the share of sentences before each turn, matched against the
        # same measure of the Russian.
        source_pages = [page for page in PAGE_SPLIT_RE.split(original) if page.strip()]
        lengths = [len(self.repage.flatten(page)) for page in source_pages] or [1]
        ends = [
            sum(english_sentence_end(word) for word in self.repage.flatten(page).split())
            for page in source_pages
        ] or [1]
        source_sentences = max(1, sum(ends))
        targets, seen_chars, seen_ends = [], 0, 0
        for length, page_ends in zip(lengths[:-1], ends[:-1]):
            seen_chars += length
            seen_ends += page_ends
            targets.append((seen_chars / sum(lengths) + seen_ends / source_sentences) / 2)
        positions, seen_chars, seen_ends = [], 0, 0
        total_chars = sum(len(" ".join(words)) + 1 for words, _cost in pieces)
        for words, boundary in pieces:
            seen_chars += len(" ".join(words)) + 1
            seen_ends += boundary != SPLIT_SENTENCE_COST
            positions.append((seen_chars / total_chars + seen_ends / len(sentences)) / 2)

        infinity = float("inf")
        best = None
        for pages in range(1, count + 1):
            cost = [[infinity] * (count + 1) for _ in range(pages + 1)]
            back = [[0] * (count + 1) for _ in range(pages + 1)]
            cost[0][0] = 0.0
            for page in range(1, pages + 1):
                for end in range(page, count + 1):
                    for start in range(page - 1, end):
                        if cost[page - 1][start] == infinity or (start, end) not in page_rows:
                            continue
                        rows = len(page_rows[start, end])
                        value = cost[page - 1][start]
                        if rows > 2:
                            value += SCROLL_PAGE_COST
                        elif rows == 1 and pages > 1:
                            value += SHORT_PAGE_COST
                        if end < count:
                            value += pieces[end - 1][1]
                            if pages == len(lengths) and page < pages:
                                value += ALIGN_COST * abs(positions[end - 1] - targets[page - 1])
                        if value < cost[page][end]:
                            cost[page][end] = value
                            back[page][end] = start
            if cost[pages][count] == infinity:
                continue
            value = cost[pages][count] + PAGE_COUNT_COST * abs(pages - len(lengths))
            if best is None or value < best[0]:
                best = (value, pages, back)
        if best is None:
            return None
        _value, pages, back = best
        bounds, end = [], count
        for page in range(pages, 0, -1):
            start = back[page][end]
            bounds.append((start, end))
            end = start
        bounds.reverse()
        if scrolls:
            rendered = [self.controlfix.format_script_page(page_rows[bound]) for bound in bounds]
        else:
            rendered = ["\n".join(page_rows[bound]) for bound in bounds]
        return "\n\n".join(rendered)

    def repaginate(self, entry_id):
        """Re-cut the current wording of an entry whose page splits a sentence."""
        entry = self.entry(entry_id)
        if not entry or not is_mid_sentence_page_break(entry.get("translated") or ""):
            return False
        text = self.repage.flatten(entry["translated"])
        laid = self._better_pages(entry, text)
        if not laid:
            return False
        self._commit(entry, laid)
        return True

    def _wrap_fixed(self, entry, text):
        """Greedy pixel wrap of a fixed-slot value into its proven rows."""
        original = self.original(entry)
        if "\n" not in self.value(entry) and "\n" not in original:
            # A one-row slot (a name, a one-line description) stays one row.
            if self._overflows(entry, text):
                self.errors.append(f"{entry['id']}: fixed value is wider than its slot")
            return text
        budget = self.controlfix.entry_pixel_budget(entry, original, self.wrap_args, text, self.cmap)
        rows = self.controlfix.entry_max_lines(entry, original, self.wrap_args) or 2
        lines = []
        for word in text.split(" "):
            joined = f"{lines[-1]} {word}" if lines else word
            if lines and text_pixel_width(joined, self.cmap) <= budget:
                lines[-1] = joined
            else:
                lines.append(word)
        wrapped = "\n".join(lines)
        if len(lines) > rows:
            self.errors.append(f"{entry['id']}: fixed value needs {len(lines)} rows, window has {rows}")
        if self._overflows(entry, wrapped):
            self.errors.append(f"{entry['id']}: wrapped fixed value overflows")
        return wrapped

    def _commit(self, entry, laid, field="translated"):
        size = len(self.cmap.encode(laid))
        slot = int(entry.get("byte_length") or 0)
        bound = field == "translated_fixed" or entry.get("no_relocation") or not entry.get("pointer_sources")
        if bound and size > slot:
            self.errors.append(f"{entry['id']}: {size} bytes do not fit the {slot}-byte slot")
        if laid != entry.get(field):
            self.changed.append(entry["id"])
        entry[field] = laid

    # ------------------------------------------------------------------ output
    def save(self, dry_run=False):
        for line in self.log:
            print(line)
        if self.errors:
            print("\n".join(self.errors))
            raise SystemExit(f"{len(self.errors)} problem(s); nothing written")
        for entry_id in sorted(set(self.changed)):
            self.translation.update(self.by_id[entry_id])
        print(f"changed entries: {len(set(self.changed))}")
        if dry_run:
            return []
        written = self.translation.save()
        for path in written:
            print(f"wrote {path.relative_to(ROOT)}")
        return written


class ValueEditor:
    """Direct edits of stored values: no rewrapping, but encodability and
    slot checks."""

    def __init__(self, fixer):
        self.fixer = fixer

    def _check(self, entry, field, text):
        fixer = self.fixer
        try:
            size = len(fixer.cmap.encode(text))
        except Exception as error:  # noqa: BLE001 - report, never write
            fixer.errors.append(f"{entry['id']}: cannot encode {text!r}: {error}")
            return False
        slot = int(entry.get("byte_length") or 0)
        # The injector relocates any value, fixed or not, that has a pointer.
        bound = entry.get("no_relocation") or not entry.get("pointer_sources")
        if bound and size > slot:
            fixer.errors.append(f"{entry['id']}: {size} bytes do not fit the {slot}-byte slot")
            return False
        return True

    def transform(self, entry_id, change, fields=("translated", "translated_fixed")):
        """Apply ``change`` (text -> text or None for an error) to each field."""
        fixer = self.fixer
        entry = fixer.entry(entry_id)
        if entry is None:
            return
        for field in fields:
            value = entry.get(field)
            if not isinstance(value, str) or not value:
                continue
            new = change(value)
            if new is None or new == value:
                continue
            if not self._check(entry, field, new):
                continue
            entry[field] = new
            fixer.changed.append(entry_id)

    def set_exact(self, entry_id, text):
        """Store ``text`` verbatim and drop any fixed value."""
        fixer = self.fixer
        entry = fixer.entry(entry_id)
        if entry is None or not self._check(entry, "translated", text):
            return
        if entry.get("translated") == text and "translated_fixed" not in entry:
            return
        entry.pop("translated_fixed", None)
        entry["translated"] = text
        fixer.changed.append(entry_id)

    def restore_original(self, entry_id):
        entry = self.fixer.entry(entry_id)
        if entry is not None:
            self.set_exact(entry_id, strip_hma_quotes(entry["original"]))

    def replace(self, entry_id, old, new):
        def change(text):
            if text.count(old) != 1:
                self.fixer.errors.append(f"{entry_id}: {old!r} occurs {text.count(old)} times in {text!r}")
                return None
            return text.replace(old, new)

        entry = self.fixer.entry(entry_id)
        if entry is not None:
            field = "translated_fixed" if entry.get("translated_fixed") else "translated"
            self.transform(entry_id, change, fields=(field,))

    def set_value(self, entry_id, text):
        """Replace the value the injector writes: the fixed one if present."""
        entry = self.fixer.entry(entry_id)
        if entry is None:
            return
        field = "translated_fixed" if entry.get("translated_fixed") else "translated"
        self.transform(entry_id, lambda _old: text, fields=(field,))
