# -*- coding: utf-8 -*-
"""Re-paginate Russian dialogue: fill both message-box rows before prompting.

The translated text keeps the original word stream byte-for-byte; only the
page/scroll breaks are repositioned. Each screen gets two rows (the box
height), breaks prefer sentence ends, and orphan screens of one word are
avoided.

Scope: ``scripts`` entries, plus ``pointer_texts`` entries that already page
and read as prose. Everything else (token-heavy lists, fixed-slot entries,
hand-curated ids) keeps its layout.

Verification: for every changed entry the flattened text with all layout
markers removed must be identical before and after, and the semantic token
multiset must be unchanged.

This is a library: scripts/ru_fix_tools.py (and so scripts/ru_edit.py) runs
it on every rewritten line. It is not a bulk tool any more; the stored
translation was hand-tuned after the original bulk pass and is not a fixed
point of it.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.translation_tokens import TOKEN_RE, LAYOUT_TOKENS  # noqa: E402

# Hand-curated entries: their pagination is deliberate, leave untouched.
SKIP_IDS = {
    'scr_1F11888', 'scr_1F11B0E', 'scr_1F1194E', 'scr_1F2CC17',
}

# A layout break is a real newline, a literal \l / \p / \pn / \n token, or a
# run of blank lines (real newlines). Parsing walks the raw string.
SPLIT_RE = re.compile(r'(\\pn|\\[pln]|\n+)')
SENTENCE_END_RE = re.compile(r'[.!?…:]"?(?:\\qc)?\]?\)?\.?$')

# Fast-path guard used by controlfix: texts drowning in control codes are UI
# frames, not prose, and their token positions must not shift at all.
MAX_TOKENS = 40

CYRILLIC = re.compile(r'[А-Яа-яЁё]')
RAW_BYTE = re.compile(r'\{[0-9A-Fa-f]{2}\}')


def split_rows(text):
    r"""Split into ``[(row_text, boundary)]`` preserving order.

    ``boundary`` is the break that follows the row: ``\n`` (line), ``\l``
    (scroll), or ``page`` (\p / \pn / blank line). The final row has
    boundary ``""``.
    """
    out = []
    pos = 0
    for m in SPLIT_RE.finditer(text):
        piece = text[pos:m.start()]
        sep = m.group(0)
        pos = m.end()
        out.append((piece, sep))
    out.append((text[pos:], ''))
    return out


def flatten(text):
    # A layout break stands where a word boundary is; removing it outright
    # would glue words together ("что\lпоймал" -> "чтопоймал").
    plain = TOKEN_RE.sub(lambda m: ' ' if m.group(0) in LAYOUT_TOKENS else m.group(0), text)
    plain = plain.replace('\n', ' ')
    return re.sub(r'\s+', ' ', plain).strip()


def eligible(entry):
    if entry.get('id') in SKIP_IDS:
        return False
    if entry.get('category') not in ('scripts', 'pointer_texts'):
        return False
    text = entry.get('translated') or ''
    if not text or '[pause]' in text:
        return False
    if entry.get('translated_fixed'):
        return False
    if '\\pn' in text and entry.get('category') == 'pointer_texts':
        return False
    # needs at least one prompt boundary to repack
    if not re.search(r'\n\s*\n|\\[lp]', text):
        return False
    if len(TOKEN_RE.findall(text)) > MAX_TOKENS:
        return False
    if entry.get('category') == 'pointer_texts':
        plain = flatten(text)
        words = plain.split()
        if len(words) < 4:
            return False
        letters = [c for c in plain if c.isalpha()]
        if not letters or sum(1 for c in letters if CYRILLIC.match(c)) < 0.7 * len(letters):
            return False
        if RAW_BYTE.search(text):
            return False
    return True


def row_words(row):
    return len([w for w in flatten(row).split() if w])


def is_sentence_end(row):
    return bool(SENTENCE_END_RE.search(row.rstrip()))


def partition(rows):
    """Split rows into screens of 1-2 rows, preferring sentence boundaries."""
    n = len(rows)
    if n <= 2:
        return [rows]
    INF = float('inf')
    best = [None] * (n + 1)
    cost = [INF] * (n + 1)
    cost[0] = 0
    for i in range(n):
        if cost[i] >= INF:
            continue
        for size in (1, 2, 3):
            j = i + size
            if j > n:
                break
            is_last = j == n
            if size == 3:
                # Only as the final screen: two plain rows plus one scrolled
                # row, the way controlfix formats an oversized page.
                if not is_last:
                    continue
                c = cost[i] + 3
            elif size == 1:
                if i == 0:
                    continue  # the first screen always fills both rows
                if is_last:
                    c = cost[i] + 4
                    if row_words(rows[i]) <= 2:
                        c += 14  # orphan final page with 1-2 words
                else:
                    if not is_sentence_end(rows[i]):
                        continue  # no sparse screens mid-speech
                    c = cost[i] + 3
            else:
                c = cost[i]
                if is_sentence_end(rows[j - 1]):
                    c -= 6
                elif not is_last:
                    c += 1
            if c < cost[j]:
                cost[j] = c
                best[j] = (i, size)
    # walk back
    screens = []
    j = n
    while j > 0:
        if best[j] is None:
            return [rows]  # fallback: single screen
        i, _size = best[j]
        screens.append(rows[i:j])
        j = i
    screens.reverse()
    return screens


def join_screens(screens):
    pages = []
    for screen in screens:
        text = screen[0]
        if len(screen) >= 2:
            text += '\n' + screen[1]
        for extra in screen[2:]:
            text += '\\l' + extra
        pages.append(text)
    return '\n\n'.join(pages)


def repack(text):
    parsed = split_rows(text)
    rows = [row for row, _sep in parsed if row.strip() != '']
    if len(rows) < 3:
        return None
    # Leading empty rows are decorative padding: keep them verbatim.
    prefix = ''
    while parsed and parsed[0][0].strip() == '' and parsed[0][1]:
        prefix += parsed[0][0] + parsed[0][1]
        parsed = parsed[1:]
    if not prefix and text[:1] == '\n':
        prefix = '\n'
    new_rows = [row for row, _sep in parsed if row.strip() != '']
    screens = partition(new_rows)
    rebuilt = prefix + join_screens(screens)
    return rebuilt if rebuilt != text else None
