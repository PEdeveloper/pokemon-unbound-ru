#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path

from lib.gen3_font import text_pixel_width
from lib.pcs_text import Charmap
from lib.translation_tokens import remove_layout_tokens, visible_width


def canonical_ru_fixed(entry_id, value, target_lang):
    """Apply the authoritative Russian fixed-slot value when available."""
    if target_lang != "ru":
        return value
    try:
        from scripts.repair_ru_quality import ID_REPLACEMENTS_FIXED
    except ImportError:
        return value
    replacement = ID_REPLACEMENTS_FIXED.get(entry_id)
    return replacement if isinstance(replacement, str) and replacement else value

CC_TOKEN_PATTERN = r"\\CC(?:04[0-9A-Fa-f]{6}|(?:10|0B)[0-9A-Fa-f]{4}|[0-9A-Fa-f]{4})"

TOKEN_RE = re.compile(
    CC_TOKEN_PATTERN
    + r"|\\btn[0-9A-Fa-f]{2}"
    r"|\\![0-9A-Fa-f\s]+"
    r"|\\\\[0-9A-Fa-f]{2}"
    r"|\\\?[0-9A-Fa-f]{2}"
    r"|\\9[0-9A-Fa-f]{2}"
    r"|\\F[0-9A-Fa-f]"
    r"|\\(?:pk|mn|Po|Ke|Bl|Lo|Ck|Lv|qo|qc|sm|sf|au|ad|al|ar|pn|n|l|p|e|d|\.|<|>|\+|r)"
    r"|\[[A-Za-z0-9_]+\]"
)

LAYOUT_TOKENS = {"\\n", "\\p", "\\l", "\\pn"}
QUOTE_TOKENS = {"\\qo", "\\qc"}
BATTLE_PROMPT_NAME_SECOND_LINE_IDS = {
    "tbl_battle_messages_00412_3FE6D5",
}
# "sharply "/"harshly " precede "rose!"/"fell!" in the stat-change buffer.
# Italian moves the verb into the sentence ("\\00 di \\0F\naumenta" + " di
# molto" + "!"), so there the adverb carries its space in front; other
# targets keep the English order («резко » + «выросла!»).
INVERTED_STAT_MODIFIER_IDS = {
    "tbl_battle_messages_00224_3FCB41",
    "tbl_battle_messages_00226_3FCB50",
}
INVERTED_STAT_MODIFIER_LANGS = {"it"}
COLOR_TOKENS = {
    "[white]",
    "[white2]",
    "[black]",
    "[grey]",
    "[gray]",
    "[red]",
    "[orange]",
    "[green]",
    "[lightgreen]",
    "[blue]",
    "[lightblue]",
    "[white3]",
    "[lightblue2]",
    "[cyan]",
    "[lightblue3]",
    "[navyblue]",
    "[darknavyblue]",
}

DEFAULT_WRAP_CATEGORIES = (
    "scripts,plain_scripts,pokedex_descriptions,move_descriptions,ability_descriptions,item_descriptions,"
    "mission_descriptions,mission_objectives,menu_pokemon_summary,battle_messages,trade_messages"
)
DESCRIPTION_CATEGORIES = {
    "move_descriptions",
    "ability_descriptions",
    "item_descriptions",
    "mission_descriptions",
    "mission_objectives",
}
PLAIN_LINE_WRAP_CATEGORIES = DESCRIPTION_CATEGORIES | {
    "pokedex_descriptions",
    "battle_messages",
    "menu_pokemon_summary",
}
# Message boxes scroll, so a longer translation costs an extra page rather than
# a row drawn outside the window. Every other renderer has a fixed height.
SCROLLING_CATEGORIES = {"scripts", "pointer_texts", "plain_scripts"}
MENU_LINE_BREAK_CATEGORIES = {
    "menu_common",
    "menu_battle",
    "menu_cube",
    "menu_cube_system",
    "menu_game_settings",
    "menu_item_storage",
    "menu_link_controls",
    "menu_list_labels",
    "menu_mining",
    "menu_multiplayer",
    "menu_options",
    "menu_pause",
    "menu_pc",
    "menu_pcoptions",
    "menu_pokemon",
    "menu_pokemon_options",
    "menu_save",
    "menu_saving_messages",
    "menu_standalone_labels",
    "menu_trainer_card",
}

# Game Settings descriptions are drawn in a dedicated two-row window. The
# English entries are stored as one line because their Latin glyphs are narrow;
# leaving Russian prose on that same row clips the right side. Keep this rule
# limited to the 36 description records, not option values or warning dialogs.
# The final "Save selected settings" help line uses the same two-row window.
MENU_SETTINGS_DESCRIPTION_MIN_INDEX = 13
MENU_SETTINGS_DESCRIPTION_MAX_INDEX = 48
MENU_SETTINGS_DESCRIPTION_START_ADDRESS = 0x1F4DD6D
MENU_SETTINGS_DESCRIPTION_END_ADDRESS = 0x1F4E214
MENU_SETTINGS_DESCRIPTION_MAX_PIXELS = 176
MENU_SETTINGS_DESCRIPTION_MAX_LINES = 2


def _entry_numeric_address(entry):
    raw = entry.get("address")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        try:
            return int(raw, 16) if raw.lower().startswith("0x") else int(raw)
        except ValueError:
            pass
    entry_id = entry.get("id", "")
    suffix = entry_id.rsplit("_", 1)[-1] if isinstance(entry_id, str) else ""
    try:
        return int(suffix, 16)
    except ValueError:
        return None


def is_menu_settings_description(entry):
    if entry.get("category") != "menu_game_settings":
        return False
    # The category contains several independent tables whose table_index starts
    # at zero. The address range is the reliable discriminator: it excludes
    # option values such as Easy/Hard while covering only the 35 descriptions
    # displayed beneath a setting.
    address = _entry_numeric_address(entry)
    return (
        isinstance(address, int)
        and MENU_SETTINGS_DESCRIPTION_START_ADDRESS <= address <= MENU_SETTINGS_DESCRIPTION_END_ADDRESS
    )
# Categories that only a pixel-measured budget can lay out safely. Their
# windows differ per entry, so a single character width cannot describe them.
PIXEL_LAYOUT_EXTRA_CATEGORIES = {"pointer_texts"} | MENU_LINE_BREAK_CATEGORIES


# These four full-screen prologue pages are deliberately kept at the same
# number of rows as the English ROM. Russian wording is compacted here rather
# than allowing automatic wrapping to turn an 8-row page into a ninth row that
# is drawn below the GBA viewport.
RUSSIAN_PLAIN_SCRIPT_LAYOUTS = {
    "scr_8CE9CB": (
        "Добро пожаловать в\\n"
        "Покемон Анбаунд!\\n\\n"
        "Учти: это некоммерческая\\n"
        "фанатская игра.\\n\\n"
        "Если за игру пришлось\\n"
        "заплатить, верни деньги!"
    ),
    "scr_1F0F5A6": (
        "Добро пожаловать в\\n"
        "Покемон Анбаунд!\\n\\n"
        "Учти: это некоммерческая\\n"
        "фанатская игра.\\n\\n"
        "Если за игру пришлось\\n"
        "заплатить, верни деньги!"
    ),
    "scr_1C5A04": (
        "Впереди — большой мир,\\n"
        "где тебя ждёт приключение,\\n"
        "а в центре событий будешь ты."
    ),
    "scr_1F0F64D": (
        "Впереди — большой мир,\\n"
        "где тебя ждёт приключение,\\n"
        "а в центре событий будешь ты.\\n\\n"
        "Исследуй его не спеша:\\n"
        "торопиться некуда."
    ),
    "scr_1F0F6FA": (
        "Разговаривай с людьми,\\n"
        "осматривай всё вокруг:\\n"
        "города, дороги и пещеры.\\n\\n"
        "Мир и его жители живы.\\n"
        "Становясь сильнее, ты\\n"
        "поможешь меняться и им."
    ),
    "scr_8CEA72": (
        "Всё почти готово к путешествию\\n"
        "в регион Борриус!\\n"
        "Но сначала\\."
    ),
    "scr_1F0F79C": (
        "Всё почти готово к путешествию\\n"
        "в регион Борриус!\\n"
        "Но сначала\\."
    ),
}

# The English ROM uses the special ``\\pk\\mn`` glyph pair for the word
# “Pokémon”. Those bytes are part of the Latin special-glyph atlas and render
# as unrelated symbols after the Russian font patch. Replace every remaining
# player-facing occurrence in the Russian build with ordinary Cyrillic text.
# The replacements are keyed because the required case differs by message.
RUSSIAN_LITERAL_SPECIAL_WORDS = {
    "tbl_menu_pokemon_00018_417337": (r"\\pk\\mn", "Покемоны"),
    "tbl_menu_pokemon_00021_417242": (r"\\pk\\mn", "покемоном"),
    "tbl_trainer_classes_00001_23E565": (r"\\pk\\mn", ""),
    "tbl_trainer_classes_00044_23E794": (r"\\pk\\mn", ""),
    "tbl_trainer_classes_00090_23E9EA": (r"\\pk\\mn", ""),
    "tbl_trainer_classes_00097_23EA45": (r"\\pk\\mn", ""),
    "tbl_trainer_classes_00101_23EA79": (r"\\pk\\mn", ""),
    "tbl_trainer_classes_00102_23EA86": (r"\\pk\\mn", ""),
}


def replace_russian_literal_special_words(text, entry, target_lang):
    if target_lang != "ru":
        return text, False
    replacement = RUSSIAN_LITERAL_SPECIAL_WORDS.get(entry.get("id"))
    if replacement is None:
        return text, False
    source_token, word = replacement
    updated = text
    # Different extraction stages used one or two literal backslashes for the
    # special glyph pair. Accept both spellings, but always remove the pair
    # before it reaches the Russian charmap.
    for token in (source_token, r"\pk\mn", r"\\pk\\mn"):
        if word:
            updated = updated.replace(token, word)
        else:
            # Trainer-class strings already contain the translated class after
            # the special pair (``\\pk\\mn Тренер``). Remove the pair and its
            # separator together so the fixed 13-byte label does not begin
            # with an invisible leading space.
            updated = updated.replace(token + " ", "")
            updated = updated.replace(token, "")
    return updated, updated != text


def iter_entries(data):
    for table in data.get("tables", []):
        for entry in table.get("entries", []):
            yield entry
    for entry in data.get("free_texts", []):
        yield entry
    for entry in data.get("entries", []):
        yield entry


def strip_hma_quotes(text):
    if isinstance(text, str) and len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text or ""


def source_originals(path):
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {entry["id"]: entry.get("original", "") for entry in iter_entries(data)}


def token_spans(text, predicate=None):
    spans = []
    for match in TOKEN_RE.finditer(text):
        token = match.group(0)
        if predicate is None or predicate(token):
            spans.append((match.start(), match.end(), token))
    return spans


# \qo and \qc draw an opening and closing quotation mark. They are punctuation
# rather than renderer state, and Russian quotes words the English left bare,
# so they are not compared against the source's control sequence.
QUOTE_TOKENS = {"\\qo", "\\qc"}


def critical_token(token):
    return token not in LAYOUT_TOKENS and token not in QUOTE_TOKENS


def replace_token_family(text, original, predicate):
    original_tokens = [token for _start, _end, token in token_spans(original, predicate)]
    translated_spans = token_spans(text, predicate)
    if not original_tokens or len(original_tokens) != len(translated_spans):
        return text, False

    changed = False
    pieces = []
    last = 0
    for (start, end, current), wanted in zip(translated_spans, original_tokens):
        pieces.append(text[last:start])
        pieces.append(wanted)
        last = end
        changed = changed or current != wanted
    pieces.append(text[last:])
    return "".join(pieces), changed


def normalize_color_sequence(text, original):
    """Remove duplicated/reordered colour state tokens around runtime names.

    Translators often moved a coloured buffer but left the old colour marker in
    front of it, producing sequences such as ``[green][red][buffer1][red]``.
    Choose the source colour sequence by the nearest non-colour-token anchor;
    this keeps the buffer green and the following prose red without touching
    the prose or runtime buffers.
    """
    original_colors = [
        (start, token)
        for start, _end, token in token_spans(original)
        if token in COLOR_TOKENS
    ]
    translated_colors = [
        (start, end, token)
        for start, end, token in token_spans(text)
        if token in COLOR_TOKENS
    ]
    if not original_colors or not translated_colors:
        return text, False
    if len(original_colors) == len(translated_colors) and [
        token for _start, _end, token in translated_colors
    ] == [token for _start, token in original_colors]:
        return text, False

    def anchors(value, color_spans):
        all_spans = token_spans(value)
        result = []
        for start, end, token in color_spans:
            anchor = sum(
                1
                for other_start, other_end, other_token in all_spans
                if other_end <= start and other_token not in COLOR_TOKENS
            )
            result.append((start, end, token, anchor))
        return result

    desired = [(start, token, index) for index, (start, token) in enumerate(original_colors)]
    available = anchors(text, translated_colors)
    selected = set()
    previous = -1
    for desired_start, wanted, _index in desired:
        candidates = [
            (position, item)
            for position, item in enumerate(available)
            if position > previous and item[2] == wanted
        ]
        if not candidates:
            continue
        desired_anchor = sum(
            1
            for _start, _end, token in token_spans(original)
            if _end <= desired_start and token not in COLOR_TOKENS
        )
        position, _item = min(
            candidates,
            key=lambda pair: (abs(pair[1][3] - desired_anchor), pair[0]),
        )
        selected.add(position)
        previous = position

    if not selected:
        return text, False
    pieces = []
    last = 0
    changed = False
    for position, (start, end, _token, _anchor) in enumerate(available):
        if position in selected:
            continue
        pieces.append(text[last:start])
        last = end
        changed = True
    pieces.append(text[last:])
    return "".join(pieces), changed


def leading_critical_tokens(text):
    i = 0
    result = []
    while i < len(text):
        match = TOKEN_RE.match(text, i)
        if match and critical_token(match.group(0)):
            result.append(match.group(0))
            i = match.end()
            continue
        if match and match.group(0) in LAYOUT_TOKENS:
            i = match.end()
            continue
        if text[i].isspace():
            i += 1
            continue
        break
    return result


def remove_leading_color_tokens(text):
    changed = True
    while changed:
        changed = False
        stripped = text.lstrip()
        leading_spaces = text[: len(text) - len(stripped)]
        match = TOKEN_RE.match(stripped)
        if match and match.group(0) in COLOR_TOKENS:
            text = leading_spaces + stripped[match.end() :]
            changed = True
    return text


def starts_with_tokens(text, tokens):
    index = 0
    for token in tokens:
        while index < len(text) and text[index].isspace():
            index += 1
        if not text.startswith(token, index):
            return False
        index += len(token)
    return True


def ensure_original_prefix(text, original):
    source_prefix = leading_critical_tokens(original)
    if not source_prefix:
        return text, False

    # Only colours before the first content token are a true prefix. A runtime
    # buffer is content: when the source starts ``[green][buffer1][red]``, the
    # prefix is just ``[green]``. Treating the later ``[red]`` as another
    # prefix moves it in front of the buffer and renders the name in the wrong
    # colour (or adds a duplicate colour marker).
    prefix = []
    for token in source_prefix:
        if token not in COLOR_TOKENS:
            break
        # The translated sentence may move the coloured phrase after an
        # uncoloured preposition (``На [green]Маршруте``). If the state token is
        # already present, do not prepend a second copy just because its
        # position changed.
        if token not in text:
            prefix.append(token)
    if not prefix:
        return text, False

    prefix_text = "".join(prefix)
    stripped = text.lstrip()
    if stripped.startswith(prefix_text) or starts_with_tokens(stripped, prefix):
        return text, False

    # Fullscreen/system text often depends on a leading color token. Replace a
    # translated leading color with the original one instead of stacking colors.
    text = remove_leading_color_tokens(text)
    return prefix_text + text.lstrip(), True


def normalize_braced_controls(text):
    # Keep raw byte placeholders such as {B4}. Remove braces only around actual
    # PCS/HMA control codes that LLMs often wrap in braces.
    text = re.sub(r"\{(\[[A-Za-z0-9_]+\])\}", r"\1", text)
    text = re.sub(
        r"\{(\\(?:CC[0-9A-Fa-f]+|btn[0-9A-Fa-f]{2}|\?[0-9A-Fa-f]{2}|9[0-9A-Fa-f]{2}|F[0-9A-Fa-f]|[pnlr.]|qo|qc))\}",
        r"\1",
        text,
    )
    return text


def normalize_outer_quotes(text):
    text = strip_hma_quotes(text)
    text = re.sub(r'^"\s*(?=(?:\[[A-Za-z0-9_]+\]|\\))', "", text)
    if text.endswith('"') and (
        len(text) == 1
        or text.endswith('."')
        or text.endswith('!"')
        or text.endswith('?"')
        or text.endswith("\\p\"")
        or text.endswith("\\n\"")
        or text.endswith("\\l\"")
    ):
        text = text[:-1]
    return text


def repair_split_controls(text):
    # LLMs sometimes turn quote/control markers into layout + marker, e.g.
    # \nqo, \pqc, \nCC0818. These are not line breaks; they are broken controls.
    text = re.sub(r"\\[np](qo|qc)", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\[np](CC[0-9A-Fa-f]{2,})", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\[np](btn[0-9A-Fa-f]{2})", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\[np](\?[0-9A-Fa-f]{2})", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\[np](![0-9A-Fa-f]{2})", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\\\(qo|qc)", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\\\(CC[0-9A-Fa-f]{2,})", lambda m: "\\" + m.group(1), text)
    text = re.sub(r"\\\\(btn[0-9A-Fa-f]{2})", lambda m: "\\" + m.group(1), text)
    return text


def allows_critical_token_reorder(original):
    original = strip_hma_quotes(original)
    return bool(
        re.match(r"^\\\\(?:0F|10)’s \\\\00(?:\n|\\n)\[player\]$", original)
        or re.match(r"^Using \\\\16, the \\\\00 of(?:\n|\\n)\\\\13 \[player\]$", original)
        or re.fullmatch(
            r"\\\\1C \\\\1D is(?:\n|\\n)about to use \[player\]\."
            r"(?:\n|\\n){2}Will \\\\23 change(?:\n|\\n)Pokémon\?",
            original,
        )
    )


def _lcs_token_positions(wanted, current):
    """Return current-token positions that form the wanted token sequence.

    Translators occasionally leave a colour marker in front of a moved dynamic
    name, producing ``[green][red][buffer1][red]`` instead of the source
    ``[green][buffer1][red]``.  A simple length check cannot repair that: the
    extra marker must be removed before the remaining tokens are renamed.  The
    longest common subsequence keeps the source order and, for repeated colour
    markers, naturally prefers the marker that closes the later segment.
    """
    rows = len(wanted) + 1
    cols = len(current) + 1
    table = [[0] * cols for _ in range(rows)]
    for i in range(1, rows):
        for j in range(1, cols):
            if wanted[i - 1] == current[j - 1]:
                table[i][j] = table[i - 1][j - 1] + 1
            else:
                table[i][j] = max(table[i - 1][j], table[i][j - 1])

    selected = []
    i, j = len(wanted), len(current)
    while i and j:
        if wanted[i - 1] == current[j - 1]:
            selected.append(j - 1)
            i -= 1
            j -= 1
        elif table[i - 1][j] >= table[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return list(reversed(selected))


def align_critical_tokens(text, original):
    """Make critical translated tokens match the source order exactly.

    Layout tokens are intentionally excluded: the wrapping stage owns them.
    For ordinary entries every other token is engine data, so an extra or
    reordered token is never harmless visual punctuation.  Remove surplus
    translated tokens when the source sequence is a subsequence, then replace
    the surviving spellings with the source spellings (for example
    ``[buffer1]`` becomes the source's raw ``\\\\13`` when required).
    """
    wanted = [token for _s, _e, token in token_spans(original, critical_token)]
    spans = token_spans(text, critical_token)
    current = [token for _s, _e, token in spans]
    if current == wanted:
        return text, False
    if not wanted or allows_critical_token_reorder(original):
        return text, False

    # When the counts already agree, token positions are authoritative even if
    # two runtime buffers or raw selectors were translated in another order.
    # This is the same safe normalization used by the original controlfix
    # pass, and avoids treating a reorder as a missing token.
    if len(current) == len(wanted):
        text, replaced = replace_token_family(text, original, critical_token)
        return text, replaced

    selected = _lcs_token_positions(wanted, current)
    if len(selected) != len(wanted):
        # A missing interior token cannot be placed safely without a grammar
        # rule. The existing prefix repair below still handles source-leading
        # state controls, while this function avoids inventing a token in prose.
        return text, False

    selected_set = set(selected)
    pieces = []
    last = 0
    changed = False
    for position, (start, end, _token) in enumerate(spans):
        if position not in selected_set:
            pieces.append(text[last:start])
            last = end
            changed = True
    pieces.append(text[last:])
    text = "".join(pieces)

    text, replaced = replace_token_family(text, original, critical_token)
    return text, changed or replaced


def repair_control_sequences(text, original):
    changed = False

    # The Russian build replaces the Latin-only ``\\pk\\mn`` glyph pair with
    # ordinary Cyrillic wording. Remove that pair from the control reference
    # for this pass; otherwise ensure_original_prefix would immediately add the
    # unusable bytes back to the front of the translated string.
    control_reference = original
    special_pairs = (r"\pk\mn", r"\\pk\\mn")
    if (
        not any(pair in text for pair in special_pairs)
        and re.search(r"[А-Яа-яЁё]", text)
    ):
        for pair in special_pairs:
            control_reference = control_reference.replace(pair, "")

    text, did_change = replace_token_family(
        text, control_reference, lambda token: token in QUOTE_TOKENS
    )
    changed = changed or did_change

    # Colours are included in the complete critical sequence. Do not delete
    # them using a nearest-anchor heuristic: that heuristic can keep a stale
    # marker before a moved buffer and create a second marker later. The LCS
    # alignment below removes only surplus controls and then restores source
    # order.
    text, did_change = align_critical_tokens(text, control_reference)
    changed = changed or did_change

    text, did_change = ensure_original_prefix(text, control_reference)
    changed = changed or did_change

    return text, changed


def collapse_duplicate_state_controls(text):
    pieces = []
    last_index = 0
    previous_token = None
    changed = False

    for start, end, token in token_spans(text):
        between = text[last_index:start]
        if between:
            previous_token = None
        pieces.append(between)

        duplicate = token == previous_token and (
            token in COLOR_TOKENS or token.startswith("\\CC")
        )
        if duplicate:
            changed = True
        else:
            pieces.append(token)
            previous_token = token

        last_index = end

    pieces.append(text[last_index:])
    return "".join(pieces), changed


def raw_placeholder(cmap, ch):
    encoded = cmap.encode_char(ch)
    if encoded and len(encoded) == 1:
        return f"{{{encoded[0]:02X}}}"
    return ch


def escape_hex_text_after_cc(text, original, cmap):
    return text, False


def protect_raw_placeholders(text):
    placeholders = []

    def repl(match):
        key = f"\x00RAW{len(placeholders)}\x00"
        placeholders.append((key, match.group(0)))
        return key

    return re.sub(r"\{[0-9A-Fa-f]{2}\}", repl, text), placeholders


def restore_raw_placeholders(text, placeholders):
    for key, value in placeholders:
        text = text.replace(key, value)
    return text


def fix_apostrophes(text):
    protected, placeholders = protect_raw_placeholders(text)
    protected = protected.replace("’", "{B4}")
    protected = protected.replace("‘", "{B3}")
    protected = protected.replace("'", "{B4}")
    return restore_raw_placeholders(protected, placeholders)


def control_sequence(text):
    return [token for _s, _e, token in token_spans(text, critical_token)]


def controls_match(text, original):
    translated_controls = control_sequence(text)
    original_controls = control_sequence(original)
    if translated_controls == original_controls:
        return True
    # ``\\pk\\mn`` belongs to the Latin special-glyph atlas. The Russian font
    # patch does not contain that atlas, so known Russian menu/class entries
    # replace the pair with Cyrillic prose. Treat removal of this one pair as a
    # deliberate semantic substitution, not a damaged control sequence.
    special_pairs = (r"\pk\mn", r"\\pk\\mn")
    for special_pair in special_pairs:
        if special_pair in original and special_pair not in text:
            stripped_original = original.replace(special_pair, "")
            return control_sequence(text) == control_sequence(stripped_original)
    if allows_critical_token_reorder(original):
        return sorted(translated_controls) == sorted(original_controls)
    return False


def remove_excess_name_tokens(text, original):
    """Remove model-invented duplicate dynamic names, keeping possessive placement."""
    changed = False
    for token in ("[player]", "[rival]"):
        excess = text.count(token) - original.count(token)
        for _ in range(max(0, excess)):
            text = text.replace(token, "", 1)
            changed = True
    return text, changed


def normalize_pokedex_category(text):
    fixed = re.sub(r"^Pokémon\s+", "", text, flags=re.IGNORECASE)
    fixed = re.sub(r"\s+Pokémon$", "", fixed, flags=re.IGNORECASE)
    return fixed, fixed != text


def restore_short_battle_fragment_spacing(text, original, entry, target_lang="it"):
    if entry.get("category") != "battle_messages":
        return text, False
    source = strip_hma_quotes(original)
    if entry.get("id") in INVERTED_STAT_MODIFIER_IDS and target_lang in INVERTED_STAT_MODIFIER_LANGS:
        fixed = " " + text.strip()
        return fixed, fixed != text
    if visible_width(source.strip()) > 20:
        return text, False

    fixed = text
    if source.startswith(" ") and not fixed.startswith(" "):
        fixed = " " + fixed
    if source.endswith(" ") and not fixed.endswith(" "):
        fixed += " "
    return fixed, fixed != text


def normalize_actual_layout_breaks(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    def paragraph_repl(match):
        count = len(match.group(0))
        # The explicit alias prevents paragraph + "k..." from becoming the
        # longer Pokemon glyph token ``\\pk`` during PCS encoding.
        return "\\pn" * (count // 2) + ("\\n" if count % 2 else "")

    text = re.sub(r"\n{2,}", paragraph_repl, text)
    return text.replace("\n", "\\n")


def original_layout_lines(original):
    original_text = strip_hma_quotes(original)
    if "\\n" in original_text:
        lines = original_text.split("\\n")
    elif "\n" in original_text:
        lines = original_text.split("\n")
    else:
        return []
    return [line.strip() for line in lines if line.strip()]


def restore_compact_menu_line_breaks(text, original, entry):
    if entry.get("category") not in MENU_LINE_BREAK_CATEGORIES:
        return text, False
    if "\n" in text or any(token in text for token in LAYOUT_TOKENS):
        return text, False

    original_lines = original_layout_lines(original)
    if len(original_lines) < 2 or len(original_lines) > 4:
        return text, False
    if any(visible_width(remove_layout_tokens(line)[0]) > 16 for line in original_lines):
        return text, False

    translated_parts = text.split()
    if len(translated_parts) != len(original_lines):
        return text, False
    if any(visible_width(part) > 16 for part in translated_parts):
        return text, False

    fixed = "\n".join(translated_parts)
    return fixed, fixed != text


def restore_menu_description_line_breaks(text, original, entry, args=None, cmap=None):
    if entry.get("category") not in MENU_LINE_BREAK_CATEGORIES:
        return text, False
    if "\n" in text or any(token in text for token in LAYOUT_TOKENS):
        return text, False

    original_lines = original_layout_lines(original)
    if len(original_lines) < 2:
        return text, False

    width = max(visible_width(remove_layout_tokens(line)[0]) for line in original_lines)
    if width <= 16:
        return text, False

    if args is not None and use_pixel_layout(args):
        # These menu windows differ in width, so measure this entry's own rows.
        max_pixels = max(
            text_pixel_width(remove_layout_tokens(line)[0], SOURCE_METRIC_CMAP)
            for line in original_lines
        )
        lines, _long_words = fit_lines_by_pixels(
            text, max_pixels, len(original_lines), cmap
        )
    else:
        lines, _long_words = wrap_words(text, width)
    fixed = "\n".join(lines)
    return fixed, fixed != text


# Runtime name slots come in two spellings: the readable placeholders the
# preparation stage writes, and the raw escapes the source text already used.
BUFFER_TOKEN_RE = re.compile(r"\[(?:buffer\d+|player|rival)\]|\\\\[0-9A-Fa-f]{2}")

# Characters the PCS charset has no glyph for. The codec drops them without a
# word, so "Кафе «Магнолия»" reaches the screen as "Кафе Магнолия" and
# "Никогда — нет" as "Никогданет". The game writes quotation marks with its own
# \qo/\qc pair, which is what the source text uses.
UNENCODABLE_TEXT_REPLACEMENTS = (
    ("«", "\\qo"),
    ("»", "\\qc"),
    ("„", "\\qo"),
    ("“", "\\qo"),
    ("”", "\\qc"),
    ("…", "..."),
    # "№" has no glyph, and neither does the Latin "No" it is usually spelled
    # out as. The bare number reads correctly on its own.
    ("№ ", ""),
    ("№", ""),
    ("₽", "$"),
    ("‹", "\\qo"),
    ("›", "\\qc"),
)


def normalize_unencodable_text(text, cmap=None):
    """Rewrite characters the ROM charset cannot represent."""
    fixed = text
    for source, replacement in UNENCODABLE_TEXT_REPLACEMENTS:
        fixed = fixed.replace(source, replacement)
    return fixed, fixed != text


def unencodable_characters(text, cmap):
    """Characters that would silently vanish when this text is encoded."""
    if cmap is None:
        return []
    stripped = re.sub(r"\{[0-9A-Fa-f]{2}\}", "", TOKEN_RE.sub("", text))
    return [
        char
        for char in stripped
        if char not in "\n\r" and cmap.encode(char) == b"\xff"
    ]


def restore_buffer_spacing(text, original):
    """Put back a space between a runtime buffer and the word after it.

    ``[buffer1] seems to know`` became ``[buffer1]кажется``: the name is drawn
    straight into the next word. The space is only restored when the source
    itself had one after that token, so a deliberate suffix -- ``Egg[buffer3]``
    for the plural -- keeps its position.
    """
    source = strip_hma_quotes(original)
    after = set()
    before = set()
    for match in BUFFER_TOKEN_RE.finditer(source):
        token = match.group(0)
        if source[match.end() : match.end() + 1] == " ":
            after.add(token)
        if source[max(0, match.start() - 1) : match.start()] == " ":
            before.add(token)
    if not after and not before:
        return text, False

    letter = re.compile(r"[А-Яа-яЁё]")

    def repl(match):
        token = match.group(0)
        head = ""
        tail = ""
        previous = text[max(0, match.start() - 1) : match.start()]
        following = text[match.end() : match.end() + 1]
        if token in before and letter.match(previous or ""):
            head = " "
        if token in after and letter.match(following or ""):
            tail = " "
        return head + token + tail

    fixed = BUFFER_TOKEN_RE.sub(repl, text)
    return fixed, fixed != text


def restore_edge_spacing(text, original, entry, cmap=None):
    """Put back a leading or trailing space the source fragment carried.

    Several strings are fragments the engine concatenates at runtime: ``"Foe "``
    and ``"The opposing "`` are prefixed to a Pokemon name, ``"Jan. "`` to a
    day, ``"Remaining: "`` to a count. Translation drops the edge space, and the
    two halves are then drawn with nothing between them -- the reported
    "ПротивникИнстер". The space is restored only when the slot still holds it,
    so a fixed-size entry is never pushed past its byte length.
    """
    source = strip_hma_quotes(original)
    if not source or not text:
        return text, False
    if (
        entry.get("id") in INVERTED_STAT_MODIFIER_IDS
        and getattr(cmap, "target_lang", "it") in INVERTED_STAT_MODIFIER_LANGS
    ):
        # The adverb deliberately carries its space on the other side so the
        # assembled Italian sentence reads "aumenta di molto!".
        return text, False

    fixed = text
    if source[:1] == " " and fixed[:1] != " ":
        fixed = " " + fixed
    if source[-1:] == " " and fixed[-1:] != " ":
        fixed = fixed + " "
    if fixed == text:
        return text, False

    slot = entry.get("byte_length")
    if isinstance(slot, int) and cmap is not None and cmap.byte_length(fixed) + 1 > slot:
        return text, False
    return fixed, True


def technical_token_count(text):
    tokens = [
        token
        for _start, _end, token in token_spans(text)
        if token not in LAYOUT_TOKENS and token not in COLOR_TOKENS
    ]
    raw_like = [
        token
        for token in tokens
        if token.startswith("\\!")
        or token.startswith("\\?")
        or token.startswith("\\9")
        or token.startswith("\\CC")
    ]
    return len(tokens), len(raw_like)


def should_skip_wrap(text):
    token_count, raw_like_count = technical_token_count(text)
    return token_count > 32 or raw_like_count > 8


def wrap_width_for_entry(entry, args):
    if entry.get("category") == "pokedex_descriptions":
        return args.pokedex_description_wrap_width
    if entry.get("category") == "mission_objectives":
        return args.mission_objective_wrap_width
    if entry.get("category") == "item_descriptions":
        return args.item_description_wrap_width
    if entry.get("category") in DESCRIPTION_CATEGORIES:
        return args.description_wrap_width
    return args.wrap_width


def wrap_words(text, width):
    words = text.split()
    lines = []
    current = []
    current_width = 0
    long_words = 0

    for word in words:
        word_width = visible_width(word)
        if word_width > width:
            long_words += 1

        added_width = word_width if not current else current_width + 1 + word_width
        if current and added_width > width:
            lines.append(" ".join(current))
            current = [word]
            current_width = word_width
        else:
            current.append(word)
            current_width = added_width

    if current:
        lines.append(" ".join(current))
    return lines, long_words


def wrap_words_by_pixels(text, max_pixels, cmap=None):
    words = text.split()
    lines = []
    current = []
    for word in words:
        candidate = " ".join(current + [word])
        if current and text_pixel_width(candidate, cmap) > max_pixels:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


def original_line_pixel_budget(original, cmap=None):
    """Return the widest line the original renderer was designed to display."""
    source = strip_hma_quotes(original)
    lines = []
    for line in source.splitlines():
        line = line.replace("\\\\l", "\\n").replace("\\\\n", "\\n")
        lines.extend(part for part in line.split("\\n") if part.strip())
    widths = [text_pixel_width(line, cmap) for line in lines]
    return max(widths or [0])


# ---------------------------------------------------------------------------
# Pixel-accurate layout
#
# A character count is only a proxy for rendered width, and it is a poor one
# outside the Latin font. FireRed's Latin glyph advances range from 3 to 12
# pixels and average well under 6, so a 35-character dialogue budget renders as
# roughly 195 pixels. Every Cyrillic glyph in the Russian atlas is 5 to 7
# pixels, so the same 35-character budget renders as 210 pixels -- wider than
# the message window, which clips the end of the line on screen.
#
# Budgets are therefore measured from the English source text: each renderer
# keeps exactly the width and row count the original ROM proved to be safe.
# ---------------------------------------------------------------------------

# Any Latin charmap measures the source; they share one glyph-width table.
SOURCE_METRIC_CMAP = Charmap("it")

# The source contains a handful of mis-extracted lines that are far wider than
# any real window, so the budget uses a high quantile instead of the maximum.
SOURCE_BUDGET_QUANTILE = 0.995

# Languages whose glyph widths make character budgets unusable.
PIXEL_LAYOUT_LANGS = {"ru"}

RENDERED_BREAK_RE = re.compile(r"\\n|\\l|\\p|\\pn|\n")

# Rows whose rendered width is not the sum of their glyph advances: runtime
# buffers expand to a name chosen in-game, and the cursor controls place the
# text that follows at an absolute position instead of after the text before.
UNMEASURABLE_LINE_RE = re.compile(
    r"\[buffer[0-9_a-z]*\]"
    r"|\[player\]"
    r"|\[rival\]"
    r"|\\\\[0-9A-Fa-f]{2}"
    r"|\\\?[0-9A-Fa-f]{2}"
    r"|\\9[0-9A-Fa-f]{2}"
    r"|\\CC1[123]"
)

# Renderers that draw into a window whose width varies per entry rather than
# per category, so the entry's own English layout is the only safe reference.
ENTRY_SCOPED_PIXEL_CATEGORIES = {"pointer_texts"} | MENU_LINE_BREAK_CATEGORIES

# Fallback when a category has no measurable source line at all.
DEFAULT_DIALOGUE_PIXELS = 200

# Below this width a category's widest English row is a label, not a window:
# comparing a translated label against it produces noise rather than clipping.
SENTENCE_WINDOW_MIN_PIXELS = 150

# A short English label proves its window is at least this wide but says
# nothing about the rest of it, so entry-scoped budgets never fall below the
# width of a typical eight-character word.
MIN_ENTRY_PIXEL_BUDGET = 48


def rendered_lines(text):
    """Split text into the rows the renderer actually draws."""
    return RENDERED_BREAK_RE.split(strip_hma_quotes(text))


def rendered_rows(text):
    """Every non-empty row the renderer draws, measurable or not."""
    return [line.strip() for line in rendered_lines(text) if line.strip()]


def measurable_lines(text):
    """Rendered rows whose width does not depend on a runtime buffer."""
    return [
        line for line in rendered_rows(text) if not UNMEASURABLE_LINE_RE.search(line)
    ]


def source_page_rows(text):
    """Return the tallest page the original renderer had to display."""
    source = strip_hma_quotes(text)
    pages = [page for page in re.split(r"\\p|\\pn|\n\s*\n", source) if page.strip()]
    counts = [
        len([line for line in RENDERED_BREAK_RE.split(page) if line.strip()])
        for page in pages
    ]
    return max(counts or [0])


def quantile(values, fraction):
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


def build_source_layout(entries, originals):
    """Measure the width and height every category used in the source ROM."""
    widths = {}
    rows = {}
    for entry in entries:
        category = entry.get("category")
        original = originals.get(entry.get("id")) or entry.get("original", "")
        for line in measurable_lines(original):
            widths.setdefault(category, []).append(
                text_pixel_width(line, SOURCE_METRIC_CMAP)
            )
        page_rows = source_page_rows(original)
        if page_rows:
            rows.setdefault(category, []).append(page_rows)
    return (
        {
            category: quantile(values, SOURCE_BUDGET_QUANTILE)
            for category, values in widths.items()
        },
        {category: max(values) for category, values in rows.items()},
    )


def longest_word_pixels(text, cmap=None):
    plain, _layout = remove_layout_tokens(text or "")
    return max((text_pixel_width(word, cmap) for word in plain.split()), default=0)


def entry_pixel_budget(entry, original, args, text=None, cmap=None):
    """Return the pixel width this entry may use on one rendered row."""
    category = entry.get("category")
    if is_menu_settings_description(entry):
        return MENU_SETTINGS_DESCRIPTION_MAX_PIXELS
    budgets = getattr(args, "source_pixel_budgets", None) or {}
    category_budget = budgets.get(category) or DEFAULT_DIALOGUE_PIXELS

    if category in ENTRY_SCOPED_PIXEL_CATEGORIES:
        rows = rendered_rows(original)
        if len(rows) < 2:
            # One row is no evidence that a window wraps this entry at all.
            return 0
        lines = measurable_lines(original)
        if len(rows) < 3:
            # Two rows of a short message ("There!\nDone!") say nothing about
            # how wide the window is; only a source that actually wrapped
            # across three rows proves a narrower one.
            return category_budget
        if len(lines) < 2:
            # The source rows all carry runtime buffers, so they cannot narrow
            # the window; the category's own widest row is the best estimate.
            return category_budget
        measured = max(text_pixel_width(line, SOURCE_METRIC_CMAP) for line in lines)
        if not measured:
            return category_budget
        # A short English row proves its window is at least that wide but says
        # nothing about the rest of it. A word that cannot fit the measured
        # width would have to be clipped no matter where it is broken, so the
        # widest word the translation actually renders raises the floor.
        floor = max(MIN_ENTRY_PIXEL_BUDGET, longest_word_pixels(text, cmap))
        return min(category_budget, max(measured, floor))
    return category_budget


def is_prose(text):
    """Whether text reads as ordinary sentences rather than raw ROM data."""
    plain, _layout = remove_layout_tokens(text)
    prose = TOKEN_RE.sub("", plain)
    if len(prose.split()) < 3:
        return False
    letters = sum(1 for char in prose if char.isalpha() or char.isspace())
    return letters >= 0.8 * len(prose)


def is_target_prose(text, cmap=None):
    """Whether text reads as sentences written in the target language.

    ``is_prose`` accepts Latin-1 accented letters, which the mis-extracted data
    regions are full of: ``ÊÉÇ \\CCFC À`` passes as prose because Python calls
    every accented byte a letter. A data region can therefore only be told from
    real dialogue by which alphabet it uses.
    """
    if not is_prose(text):
        return False
    plain, _layout = remove_layout_tokens(text)
    prose = TOKEN_RE.sub("", plain)
    letters = [char for char in prose if char.isalpha()]
    if not letters:
        return False
    target = sum(1 for char in letters if "Ѐ" <= char <= "ӿ")
    if cmap is not None and cmap.target_lang != "ru":
        return True
    return target >= 0.7 * len(letters)


def is_prose_pointer_text(text, original):
    """Whether a heuristic pointer text is real prose that a window renders.

    ``pointer_texts`` mixes genuine dialogue and item descriptions with raw
    data that the extractor could not prove is text. Only entries whose source
    was laid out across rows, and whose translation is ordinary prose, are safe
    to relayout; everything else keeps exactly the bytes it already has.
    """
    return len(rendered_rows(strip_hma_quotes(original))) >= 2 and is_prose(text)


def source_max_lines(original):
    """Rows available to an entry, or 0 when its renderer can grow.

    A source entry that scrolls or already spans several pages is displayed by
    a message box, which grows by paging. Everything else is drawn into a
    window of fixed height, so the translation must keep the original rows.
    """
    source = strip_hma_quotes(original)
    if "\\l" in source:
        return 0
    pages = [page for page in re.split(r"\\p|\\pn|\n\s*\n", source) if page.strip()]
    if len(pages) != 1:
        return 0
    return source_page_rows(source)


def entry_max_lines(entry, original, args):
    """Rows this entry's window can draw, or 0 when the renderer can grow.

    Most renderers use one window for the whole category, so the tallest page
    the category ever displayed is the limit. Categories whose window differs
    per entry are measured from that entry's own source layout instead.
    """
    category = entry.get("category")
    if is_menu_settings_description(entry):
        return MENU_SETTINGS_DESCRIPTION_MAX_LINES
    if category == "pokedex_descriptions":
        return args.pokedex_description_max_lines
    if category == "mission_objectives":
        return args.mission_objective_max_lines
    if category == "item_descriptions":
        return args.item_description_max_lines
    if category == "ability_descriptions":
        return args.ability_description_max_lines
    if category in ENTRY_SCOPED_PIXEL_CATEGORIES:
        return source_max_lines(original)
    if category in SCROLLING_CATEGORIES:
        return 0
    return (getattr(args, "category_max_lines", None) or {}).get(category, 0)


def single_row_overflow(text, entry, original, args, cmap=None):
    """Width a one-row source entry exceeds, or 0 when it fits.

    A source entry drawn on a single row gives no evidence of how tall its
    window is: it may be a two-row message box or a one-row ability slot.
    Adding a row could draw outside the window, so these are reported for
    shortening instead of being re-wrapped.
    """
    if entry.get("category") not in ENTRY_SCOPED_PIXEL_CATEGORIES:
        return 0
    if len(rendered_rows(original)) != 1 or len(rendered_rows(text)) != 1:
        return 0
    budgets = getattr(args, "source_pixel_budgets", None) or {}
    budget = budgets.get(entry.get("category")) or DEFAULT_DIALOGUE_PIXELS
    if budget < SENTENCE_WINDOW_MIN_PIXELS:
        # The category only ever held short labels, so its widest English row
        # is a word length rather than the width of the window drawing it.
        return 0
    if "\\btn" in text:
        # Button glyphs are drawn from a different atlas and are not measured
        # by the text width table.
        return 0
    rows = measurable_lines(text)
    width = max((text_pixel_width(row, cmap) for row in rows), default=0)
    return width if width > budget else 0


def entry_layout_overflows(text, entry, original, args, cmap=None):
    """Whether laid-out text already exceeds the window the source proved."""
    max_pixels = entry_pixel_budget(entry, original, args, text, cmap)
    if max_pixels <= 0:
        return False
    if any(
        text_pixel_width(line, cmap) > max_pixels for line in measurable_lines(text)
    ):
        return True
    max_lines = entry_max_lines(entry, original, args)
    return bool(max_lines) and source_page_rows(text) > max_lines


def use_pixel_layout(args):
    # Callers that build a bare argument namespace (tests, other tooling) get
    # the historical character-budget behaviour unless they opt in.
    mode = getattr(args, "layout_mode", "auto")
    if mode == "pixels":
        return True
    if mode != "auto":
        return False
    return (
        getattr(args, "target_lang", "") in PIXEL_LAYOUT_LANGS
        and getattr(args, "source_pixel_budgets", None) is not None
    )


def pack_lines_by_pixels(text, max_pixels, max_lines, cmap=None):
    """Balance words across at most ``max_lines`` rows of ``max_pixels``."""
    words = text.split()
    if not words or max_lines <= 0:
        return []
    if len(words) <= max_lines:
        return words

    total = sum(text_pixel_width(word, cmap) for word in words)
    space = text_pixel_width(" ", cmap)
    target = max(1, (total + space * (len(words) - 1) + max_lines - 1) // max_lines)
    target = max(target, min(max_pixels, target))

    lines = []
    current = []
    remaining_lines = max_lines
    for index, word in enumerate(words):
        candidate = " ".join(current + [word])
        must_break_later = (len(words) - index) > remaining_lines
        if (
            current
            and text_pixel_width(candidate, cmap) > target
            and len(lines) + 1 < max_lines
            and must_break_later
        ):
            lines.append(" ".join(current))
            remaining_lines -= 1
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    while len(lines) > max_lines:
        tail = lines.pop()
        lines[-1] = lines[-1] + " " + tail
    return lines


def compact_middle_by_pixels(text, max_total_pixels, cmap=None):
    """Drop the least text possible from the middle to reach a pixel budget."""
    words = text.split()
    if not words or text_pixel_width(" ".join(words), cmap) <= max_total_pixels:
        return " ".join(words)

    # Never invent a visible omission marker. If the fixed window is too small,
    # the compactor removes the least important middle words instead; a literal
    # ``...`` is indistinguishable from a missing translation in-game.
    marker = ""
    best = None
    for prefix_count in range(1, len(words)):
        for suffix_count in range(1, len(words) - prefix_count):
            candidate = " ".join(
                words[:prefix_count] + words[len(words) - suffix_count :]
            )
            width = text_pixel_width(candidate, cmap)
            if width > max_total_pixels:
                continue
            kept = prefix_count + suffix_count
            balance = abs(prefix_count - suffix_count)
            key = (-kept, balance, -width)
            if best is None or key < best[0]:
                best = (key, candidate)
    return best[1] if best else marker


def force_two_lines_by_pixels(text, max_pixels, cmap=None):
    """Split a short settings description even when one row would fit.

    The Russian settings screen reserves two rows for descriptions. Keeping a
    short sentence on one row leaves the next description/value visually
    crowded and makes the list look inconsistent. Choose the most balanced
    word boundary that still fits both rows; token words such as ``\\btn02``
    remain atomic.
    """
    words = text.split()
    if len(words) < 2:
        return [text] if text else [], 0
    lines = wrap_words_by_pixels(text, max_pixels, cmap)
    long_words = sum(
        1 for word in words if text_pixel_width(word, cmap) > max_pixels
    )
    if len(lines) != 1:
        return lines, long_words

    candidates = []
    for split in range(1, len(words)):
        left = " ".join(words[:split])
        right = " ".join(words[split:])
        left_width = text_pixel_width(left, cmap)
        right_width = text_pixel_width(right, cmap)
        if left_width > max_pixels or right_width > max_pixels:
            continue
        candidates.append((max(left_width, right_width), abs(left_width - right_width), split, left, right))
    if not candidates:
        return lines, long_words
    _max_width, _balance, _split, left, right = min(candidates)
    return [left, right], long_words


def fit_lines_by_pixels(text, max_pixels, max_lines, cmap=None):
    """Wrap to ``max_pixels`` and, when required, into at most ``max_lines``."""
    lines = wrap_words_by_pixels(text, max_pixels, cmap)
    long_words = sum(
        1 for word in text.split() if text_pixel_width(word, cmap) > max_pixels
    )
    if max_lines <= 0 or len(lines) <= max_lines:
        return lines, long_words

    packed = pack_lines_by_pixels(text, max_pixels, max_lines, cmap)
    if packed and max(text_pixel_width(line, cmap) for line in packed) <= max_pixels:
        return packed, long_words

    # The wording genuinely does not fit the window. Shrink it in the middle
    # rather than letting the renderer draw a row outside its own window.
    budget = max_pixels * max_lines
    while budget > 0:
        compacted = compact_middle_by_pixels(text, budget, cmap)
        candidate = wrap_words_by_pixels(compacted, max_pixels, cmap)
        if len(candidate) <= max_lines:
            return candidate, long_words
        budget -= max_pixels // 4 or 1
    return [text.split()[0] if text.split() else ""], long_words


def non_layout_tokens(text):
    return [
        token
        for token in TOKEN_RE.findall(text)
        if token not in LAYOUT_TOKENS
    ]


def fit_mission_description_lines(text, max_pixels, max_lines, cmap=None):
    """Fit a non-scrolling mission description without losing runtime tokens."""
    original = " ".join(text.split())
    lines = wrap_words_by_pixels(original, max_pixels, cmap)
    if len(lines) <= max_lines:
        return lines, 0

    words = original.split()
    required_tokens = non_layout_tokens(original)
    candidates = []
    for prefix_count in range(1, len(words)):
        for suffix_count in range(1, len(words) - prefix_count):
            candidate = " ".join(
                words[:prefix_count] + words[len(words) - suffix_count:]
            )
            if non_layout_tokens(candidate) != required_tokens:
                continue
            candidate_lines = wrap_words_by_pixels(candidate, max_pixels, cmap)
            if len(candidate_lines) <= max_lines:
                kept = prefix_count + suffix_count
                candidates.append((-kept, -len(candidate), candidate_lines))
    if not candidates:
        return [text.split()[0] if text.split() else ""], 0
    return min(candidates)[-1], 0


def pack_words_into_max_lines(text, max_lines):
    words = text.split()
    if not words or max_lines <= 0:
        return []
    if len(words) <= max_lines:
        return words

    total_width = sum(visible_width(word) for word in words) + len(words) - 1
    target_width = max(1, (total_width + max_lines - 1) // max_lines)
    lines = []
    current = []
    current_width = 0
    remaining_lines = max_lines

    for index, word in enumerate(words):
        word_width = visible_width(word)
        remaining_words = len(words) - index
        must_break_later = remaining_words > remaining_lines
        added_width = word_width if not current else current_width + 1 + word_width
        if (
            current
            and added_width > target_width
            and len(lines) + 1 < max_lines
            and must_break_later
        ):
            lines.append(" ".join(current))
            remaining_lines -= 1
            current = [word]
            current_width = word_width
        else:
            current.append(word)
            current_width = added_width

    if current:
        lines.append(" ".join(current))
    while len(lines) > max_lines:
        tail = lines.pop()
        lines[-1] = lines[-1] + " " + tail
    return lines


def compact_words_in_middle(text, max_total):
    words = text.split()
    if not words or visible_width(" ".join(words)) <= max_total:
        return " ".join(words)

    # Never invent a visible omission marker. If the fixed window is too small,
    # the compactor removes the least important middle words instead; a literal
    # ``...`` is indistinguishable from a missing translation in-game.
    marker = ""
    candidates = []
    for prefix_count in range(1, len(words)):
        for suffix_count in range(1, len(words) - prefix_count):
            candidate = " ".join(
                words[:prefix_count] + words[len(words) - suffix_count:]
            )
            width = visible_width(candidate)
            if width <= max_total:
                kept = prefix_count + suffix_count
                balance = abs(prefix_count - suffix_count)
                candidates.append((-kept, balance, -width, candidate))
    if not candidates:
        return marker
    return min(candidates)[-1]


def fit_pokedex_description_lines(text, width, max_lines, max_total):
    original = " ".join(text.split())
    for total_budget in range(max_total, 0, -1):
        compacted = compact_words_in_middle(original, total_budget)
        lines, long_words = wrap_words(compacted, width)
        if max_lines > 0 and len(lines) > max_lines:
            lines = pack_words_into_max_lines(compacted, max_lines)
            long_words = sum(1 for line in lines if visible_width(line) > width)
        if (
                (max_lines <= 0 or len(lines) <= max_lines)
                and max((visible_width(line) for line in lines), default=0) <= width
        ):
            return lines, long_words
    return [text.split()[0] if text.split() else ""], 0


def wrap_words_for_entry_by_pixels(text, entry, args, cmap=None, original=""):
    """Lay an entry out against the pixel budget its renderer actually has."""
    category = entry.get("category")
    max_pixels = entry_pixel_budget(entry, original, args, text, cmap)
    if max_pixels <= 0:
        return None

    if is_menu_settings_description(entry):
        return force_two_lines_by_pixels(
            text,
            MENU_SETTINGS_DESCRIPTION_MAX_PIXELS,
            cmap,
        )
    if category == "mission_descriptions":
        return fit_mission_description_lines(
            text, min(max_pixels, args.mission_description_max_pixels),
            args.mission_description_max_lines, cmap,
        )
    if category == "ability_descriptions":
        max_pixels = min(max_pixels, args.ability_description_max_pixels)
    elif category == "move_descriptions":
        max_pixels = min(max_pixels, args.move_description_max_pixels)
    elif category == "plain_scripts":
        source_budget = original_line_pixel_budget(
            original or entry.get("original", ""), SOURCE_METRIC_CMAP
        )
        max_pixels = min(max_pixels, args.plain_script_max_pixels)
        if source_budget:
            max_pixels = min(max_pixels, source_budget)

    return fit_lines_by_pixels(
        text, max_pixels, entry_max_lines(entry, original, args), cmap
    )


def wrap_words_for_entry(text, entry, args, cmap=None, original=""):
    if use_pixel_layout(args):
        fitted = wrap_words_for_entry_by_pixels(text, entry, args, cmap, original)
        if fitted is not None:
            return fitted
    if entry.get("category") == "pokedex_descriptions":
        return fit_pokedex_description_lines(
            text,
            args.pokedex_description_wrap_width,
            args.pokedex_description_max_lines,
            args.pokedex_description_max_total,
        )
    if entry.get("category") == "mission_descriptions":
        return fit_mission_description_lines(
            text,
            args.mission_description_max_pixels,
            args.mission_description_max_lines,
            cmap,
        )
    if entry.get("category") == "mission_objectives":
        return fit_pokedex_description_lines(
            text,
            args.mission_objective_wrap_width,
            args.mission_objective_max_lines,
            args.mission_objective_max_total,
        )
    if entry.get("category") == "plain_scripts" and getattr(args, "plain_script_max_pixels", 0) > 0:
        source_budget = original_line_pixel_budget(original or entry.get("original", ""), cmap)
        max_pixels = min(args.plain_script_max_pixels, source_budget) if source_budget else args.plain_script_max_pixels
        lines = wrap_words_by_pixels(text, max_pixels, cmap)
        long_words = sum(
            text_pixel_width(word, cmap) > max_pixels
            for word in text.split()
        )
        return lines, long_words
    if entry.get("category") == "move_descriptions":
        lines = wrap_words_by_pixels(text, args.move_description_max_pixels, cmap)
        long_words = sum(
            text_pixel_width(word, cmap) > args.move_description_max_pixels
            for word in text.split()
        )
        return lines, long_words
    if entry.get("category") == "ability_descriptions":
        lines = wrap_words_by_pixels(text, args.ability_description_max_pixels, cmap)
        if (
            args.ability_description_max_lines > 0
            and len(lines) > args.ability_description_max_lines
        ):
            raise ValueError(
                f"Ability description {entry.get('id', '<unknown>')} needs "
                f"{len(lines)} rows; compact it to at most "
                f"{args.ability_description_max_lines} rows of "
                f"{args.ability_description_max_pixels} pixels"
            )
        if max((visible_width(line) for line in lines), default=0) > args.ability_description_max_chars:
            raise ValueError(
                f"Ability description {entry.get('id', '<unknown>')} exceeds "
                f"the original-ROM limit of {args.ability_description_max_chars} "
                "visible characters"
            )
        long_words = sum(
            text_pixel_width(word, cmap) > args.ability_description_max_pixels
            for word in text.split()
        )
        return lines, long_words
    width = wrap_width_for_entry(entry, args)
    lines, long_words = wrap_words(text, width)
    if (
        entry.get("category") == "item_descriptions"
        and args.item_description_max_lines > 0
        and len(lines) > args.item_description_max_lines
    ):
        lines = pack_words_into_max_lines(text, args.item_description_max_lines)
        long_words = sum(1 for line in lines if visible_width(line) > width)
    return lines, long_words


def join_script_lines(lines):
    pages = []
    for start in range(0, len(lines), 3):
        page = lines[start : start + 3]
        if not page:
            continue
        pages.append(format_script_page(page))
    return "\n\n".join(pages)


def format_script_page(page):
    """Render one message-box page: two rows, then scroll for each extra row."""
    text = page[0]
    if len(page) >= 2:
        text += "\n" + page[1]
    for row in page[2:]:
        text += "\\l" + row
    return text


SENTENCE_END_RE = re.compile(r"[.!?…](?:[\"'»\)\]])?$")


def source_page_row_counts(original):
    """Rows per page in the source, in order."""
    source = strip_hma_quotes(original)
    counts = []
    for page in re.split(r"\\p|\\pn|\n\s*\n", source):
        rows = len([row for row in RENDERED_BREAK_RE.split(page) if row.strip()])
        if rows:
            counts.append(rows)
    return counts


def join_script_lines_like_source(lines, original):
    """Page the translation the way the source paged it.

    ``join_script_lines`` reflows everything into uniform three-row pages, which
    discards the source's paragraph breaks. Each of those breaks is a place the
    engine waits for a button press, so dropping them makes long dialogue scroll
    past on its own -- the reported "screens go by too fast". The wrapped rows
    are therefore dealt out over the same number of pages the source used, in
    the same proportions, preferring to end a page on a finished sentence.
    """
    counts = source_page_row_counts(original)
    if len(counts) < 2 or not lines:
        return join_script_lines(lines)

    total_source_rows = sum(counts)
    pages = []
    start = 0
    for index, rows in enumerate(counts):
        if start >= len(lines):
            break
        remaining_pages = len(counts) - index - 1
        # Every page that still has to follow needs at least one row left.
        latest_end = len(lines) - remaining_pages
        if latest_end <= start:
            # The translation has fewer rows than the source had pages; the
            # rest of the text goes on this page.
            end = len(lines)
        else:
            share = round(len(lines) * rows / total_source_rows)
            end = min(max(start + max(1, share), start + 1), latest_end)
            # A page reads better when it stops at the end of a sentence.
            for candidate in (end, end - 1, end + 1):
                if (
                    start < candidate <= latest_end
                    and SENTENCE_END_RE.search(lines[candidate - 1].rstrip())
                ):
                    end = candidate
                    break
        pages.append(format_script_page(lines[start:end]))
        start = end
    if start < len(lines):
        pages.append(format_script_page(lines[start:]))
    return "\n\n".join(pages)


def join_plain_script_lines(lines, original):
    original_text = strip_hma_quotes(original)
    original_pages = [page for page in re.split(r"\n{2,}|\\p", original_text) if page.strip()]
    max_lines = max(
        [len([line for line in page.splitlines() if line.strip()]) for page in original_pages] or [2]
    )
    max_lines = max(1, max_lines)

    pages = []
    for start in range(0, len(lines), max_lines):
        page = lines[start : start + max_lines]
        if page:
            pages.append("\n".join(page))
    return "\n\n".join(pages)


def join_wrapped_lines(lines, entry, original, args=None):
    if entry.get("category") in PLAIN_LINE_WRAP_CATEGORIES:
        return "\n".join(lines)
    if entry.get("category") == "plain_scripts":
        return join_plain_script_lines(lines, original)
    if args is not None and use_pixel_layout(args) and entry.get("category") in (
        "scripts",
        "pointer_texts",
    ):
        if entry.get("category") == "pointer_texts" and "\\l" not in strip_hma_quotes(
            original
        ):
            return join_plain_script_lines(lines, original)
        return join_script_lines_like_source(lines, original)
    if entry.get("category") == "pointer_texts":
        # Heuristic pointer text is displayed by several different renderers.
        # A source entry that scrolls is a message box and pages like a script;
        # anything else draws into a window of fixed height and must keep the
        # original number of rows per page.
        if "\\l" in strip_hma_quotes(original):
            return join_script_lines(lines)
        return join_plain_script_lines(lines, original)
    return join_script_lines(lines)



def restore_battle_prompt_layout(text, _original, entry):
    if entry.get("id") not in BATTLE_PROMPT_NAME_SECOND_LINE_IDS:
        return text, False

    match = re.search(r"\\\\12\??", text)
    if not match:
        return text, False

    prompt = text[: match.start()].strip()
    while prompt.endswith(("\\n", "\\l", "\n")):
        if prompt.endswith(("\\n", "\\l")):
            prompt = prompt[:-2].rstrip()
        else:
            prompt = prompt[:-1].rstrip()
    pokemon = match.group(0)
    trailing = text[match.end() :].strip()
    if trailing and set(trailing) <= set("?!."):
        pokemon += trailing
    if not prompt:
        return text, False

    fixed = f"{prompt}\n{pokemon}"
    return fixed, fixed != text


def drop_duplicated_leading_token(text, entry):
    """Remove a leading runtime buffer that the sentence already carries.

    An earlier compaction pass kept the source's leading token *and* the copy
    the Russian word order had moved into the sentence, so the name was drawn
    twice and the injector refused the entry for changing protected tokens.
    The full translation is the authority on how many copies belong here.
    """
    match = BUFFER_TOKEN_RE.match(text)
    if not match:
        return text
    token = match.group(0)
    if text.count(token) < 2:
        return text
    full = strip_hma_quotes(entry.get("translated", ""))
    if full.count(token) >= text.count(token):
        return text
    return text[match.end() :].lstrip()


def fixed_translation_is_redundant(entry, full, cmap=None):
    """Whether the compact fixed-slot value is no longer needed.

    ``translated_fixed`` exists only to fit wording into a slot the injector
    cannot grow. Once the full translation fits that slot, the override can
    only drift away from it -- which is how a stale compact form kept its
    deleted spaces after the wording it replaced had already been shortened.
    """
    fixed = entry.get("translated_fixed")
    full = strip_hma_quotes(full or "")
    slot = entry.get("byte_length")
    if not isinstance(fixed, str) or not fixed.strip() or not full:
        return False
    if not isinstance(slot, int) or cmap is None:
        return False
    return cmap.byte_length(full) + 1 <= slot


def repair_fixed_translation(entry, original, args, wrap_categories, cmap=None):
    """Bring ``translated_fixed`` up to the same standard as ``translated``.

    A fixed-slot value is compact wording chosen to fit the original byte slot,
    but the injector writes it *instead of* the full translation, so it needs
    the same treatment:

    * the same real control tokens -- the injector refuses a fixed value whose
      protected tokens differ from the full translation's, and the control
      repair above rewrites placeholders like ``[buffer1]`` into the source's
      own ``\\\\13``;
    * the same layout -- without it the value renders as one long row and is
      clipped. Breaking on a space swaps a space byte for a line-feed byte, so
      the slot length never grows.
    """
    text = entry.get("translated_fixed")
    if not isinstance(text, str) or not text.strip():
        return None
    text = canonical_ru_fixed(entry.get("id"), text, args.target_lang)
    before = text

    text = normalize_outer_quotes(text)
    text = normalize_actual_layout_breaks(text)
    text = normalize_braced_controls(text)
    text = repair_split_controls(text)
    text, _changed = repair_control_sequences(text, original)
    text, _encodable = normalize_unencodable_text(text, cmap)
    text = drop_duplicated_leading_token(text, entry)
    text, _spaced = restore_edge_spacing(text, original, entry, cmap)
    text, _buffered = restore_buffer_spacing(text, original)

    if (
        not args.no_wrap
        and entry.get("category") in wrap_categories
        and use_pixel_layout(args)
        and entry_layout_overflows(text, entry, original, args, cmap)
    ):
        plain_text, _removed_layout = remove_layout_tokens(text)
        if plain_text:
            lines, _long_words = wrap_words_for_entry(
                plain_text, entry, args, cmap, original
            )
            wrapped = join_wrapped_lines(lines, entry, original, args)
            if cmap is None or cmap.byte_length(wrapped) <= cmap.byte_length(text):
                text = wrapped

    return text if text != before else None


def wrap_translation(text, entry, original, args, wrap_categories, cmap=None):
    if args.no_wrap or entry.get("category") not in wrap_categories:
        return text, False, 0, False
    if (
        entry.get("category") == "ability_descriptions"
        and entry.get("translated_fixed")
    ):
        return text, False, 0, False
    if should_skip_wrap(text) and not (use_pixel_layout(args) and is_prose(text)):
        # Token-dense text is normally left alone, but a page of dialogue full
        # of runtime buffers still has to fit its window. Wrapping preserves
        # every token, so prose is safe to lay out however many it carries.
        return text, False, 0, True
    if entry.get("category") == "battle_messages" and (
        "\n" in text or any(token in text for token in LAYOUT_TOKENS)
    ):
        return text, False, 0, False
    if entry.get("category") == "pointer_texts" and not is_prose_pointer_text(
        text, original
    ):
        return text, False, 0, False
    if entry.get("category") in MENU_LINE_BREAK_CATEGORIES and (
        "\n" in text or any(token in text for token in LAYOUT_TOKENS)
    ):
        # The menu restorers above already reproduced the source layout; only
        # re-lay it out when that layout does not actually fit the window.
        if not (
            use_pixel_layout(args)
            and entry_layout_overflows(text, entry, original, args, cmap)
        ):
            return text, False, 0, False

    plain_text, _removed_layout = remove_layout_tokens(text)
    if not plain_text:
        return text, False, 0, False

    lines, long_words = wrap_words_for_entry(plain_text, entry, args, cmap, original)
    wrapped = join_wrapped_lines(lines, entry, original, args)
    return wrapped, wrapped != text, long_words, False


def mission_name_reference_width(entries):
    widths = []
    for entry in entries:
        if entry.get("category") != "mission_names":
            continue
        text = strip_hma_quotes(entry.get("original", ""))
        plain_text, _removed_layout = remove_layout_tokens(text)
        if plain_text:
            widths.append(visible_width(plain_text))
    return max(widths or [0])


def trim_to_width(text, max_width):
    if max_width <= 0 or visible_width(remove_layout_tokens(text)[0]) <= max_width:
        return text, False
    plain_text, _removed_layout = remove_layout_tokens(text)
    words = plain_text.split()
    if not words:
        return text, False
    kept = []
    for word in words:
        candidate = " ".join(kept + [word])
        if visible_width(candidate) > max_width:
            break
        kept.append(word)
    trimmed = " ".join(kept) if kept else plain_text[:max_width]
    return trimmed, trimmed != text


def trim_to_pixel_width(text, max_pixels, cmap=None):
    plain_text, _removed_layout = remove_layout_tokens(text)
    if max_pixels <= 0 or text_pixel_width(plain_text, cmap) <= max_pixels:
        return text, False
    words = plain_text.split()
    if not words:
        return text, False
    kept = []
    for word in words:
        candidate = " ".join(kept + [word])
        if text_pixel_width(candidate, cmap) > max_pixels:
            break
        kept.append(word)
    if kept:
        trimmed = " ".join(kept)
    else:
        trimmed = ""
        for char in plain_text:
            if text_pixel_width(trimmed + char, cmap) > max_pixels:
                break
            trimmed += char
    return trimmed, trimmed != text


def trim_mission_name(text, max_width):
    return trim_to_width(text, max_width)


def compact_start_menu_label(text, entry, _original, max_width):
    if entry.get("category") != "start_menu_labels":
        return text, False
    return trim_to_width(text, max_width)


def main():
    parser = argparse.ArgumentParser(
        description="Repair translated JSON control codes and apostrophes."
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="unbound-texts-it-untrimmed.json",
        help="Translated JSON to fix.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="unbound-texts-it-untrimmed-controlfix.json",
        help="Fixed output JSON.",
    )
    parser.add_argument(
        "--source",
        default="unbound-texts.json",
        help="Optional untranslated JSON used as original-control reference.",
    )
    parser.add_argument(
        "--target-lang",
        default="it",
        help="Target language code used for the charmap and font widths (e.g. it, ru).",
    )
    parser.add_argument(
        "--report",
        help="Optional JSON report listing entries whose critical controls still differ.",
    )
    parser.add_argument(
        "--no-wrap",
        action="store_true",
        help="Disable post-translation text wrapping/layout recomputation.",
    )
    parser.add_argument(
        "--layout-mode",
        choices=("auto", "chars", "pixels"),
        default="auto",
        help=(
            "How line budgets are measured. 'pixels' measures every renderer "
            "from the English source text and is required for languages whose "
            "glyph widths differ from the Latin font. 'auto' selects it for "
            f"{', '.join(sorted(PIXEL_LAYOUT_LANGS))}. Default: auto."
        ),
    )
    parser.add_argument(
        "--wrap-width",
        type=int,
        default=35,
        help="Visible character width for dialogue wrapping. Default: 35.",
    )
    parser.add_argument(
        "--description-wrap-width",
        type=int,
        default=24,
        help="Visible character width for ability descriptions. Default: 24.",
    )
    parser.add_argument(
        "--plain-script-max-pixels",
        type=int,
        default=180,
        help=(
            "Safety ceiling for full-screen plain-script lines. The original "
            "entry's widest English line is used when it is narrower. Default: 180."
        ),
    )
    parser.add_argument(
        "--move-description-max-pixels",
        type=int,
        default=122,
        help=(
            "Maximum pixel width for move-description lines, measured from the "
            "ordinary entries in the working French ROM. Default: 122."
        ),
    )
    parser.add_argument(
        "--ability-description-max-pixels",
        type=int,
        default=191,
        help=(
            "Maximum pixel width for ability-description lines, measured from "
            "the original English ROM. Default: 191."
        ),
    )
    parser.add_argument(
        "--ability-description-max-lines",
        type=int,
        default=1,
        help=(
            "Maximum ability-description rows observed in the original English "
            "ROM. Default: 1."
        ),
    )
    parser.add_argument(
        "--ability-description-max-chars",
        type=int,
        default=34,
        help=(
            "Maximum visible characters in an ability description, observed "
            "in the original English ROM. Default: 34."
        ),
    )
    parser.add_argument(
        "--mission-description-max-pixels",
        type=int,
        default=172,
        help="Pixel width for non-scrolling Mission Log descriptions. Default: 172.",
    )
    parser.add_argument(
        "--mission-description-max-lines",
        type=int,
        default=3,
        help="Maximum lines for Mission Log descriptions. Default: 3.",
    )
    parser.add_argument(
        "--mission-objective-wrap-width",
        type=int,
        default=35,
        help="Visible character width for pause-menu mission objectives. Default: 35.",
    )
    parser.add_argument(
        "--mission-objective-max-lines",
        type=int,
        default=2,
        help="Maximum explicit lines for pause-menu mission objectives. Default: 2.",
    )
    parser.add_argument(
        "--mission-objective-max-total",
        type=int,
        default=65,
        help="Maximum total visible mission-objective length. Default: 65.",
    )
    parser.add_argument(
        "--pokedex-description-wrap-width",
        type=int,
        default=43,
        help="Visible character width for Pokédex descriptions. Default: 43.",
    )
    parser.add_argument(
        "--pokedex-description-max-lines",
        type=int,
        default=3,
        help="Maximum wrapped lines for Pokédex descriptions. Default: 3.",
    )
    parser.add_argument(
        "--pokedex-description-max-total",
        type=int,
        default=124,
        help="Maximum total visible Pokédex description length. Default: 124.",
    )
    parser.add_argument(
        "--item-description-wrap-width",
        type=int,
        default=34,
        help="Visible character width for item descriptions. Default: 34.",
    )
    parser.add_argument(
        "--item-description-max-lines",
        type=int,
        default=3,
        help="Maximum wrapped lines for item descriptions. Default: 3.",
    )
    parser.add_argument(
        "--wrap-categories",
        default=DEFAULT_WRAP_CATEGORIES,
        help=(
            "Comma-separated categories to wrap. "
            f"Default: {DEFAULT_WRAP_CATEGORIES}."
        ),
    )
    parser.add_argument(
        "--mission-name-max-width",
        type=int,
        default=0,
        help="Maximum visible width for mission names. Use 0 to auto-use the longest English mission name.",
    )
    parser.add_argument(
        "--start-menu-label-max-width",
        type=int,
        default=13,
        help="Maximum visible width for Super Cube/Start menu labels. Default: 13.",
    )
    parser.add_argument(
        "--setting-name-max-width",
        type=int,
        default=93,
        help="Maximum pixel width for game setting names. Default: 93.",
    )
    args = parser.parse_args()

    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    entries = list(iter_entries(data))
    originals = source_originals(args.source)
    cmap = Charmap(target_lang=args.target_lang)
    wrap_categories = {category.strip() for category in args.wrap_categories.split(",") if category.strip()}
    mission_max_width = args.mission_name_max_width or mission_name_reference_width(entries)

    args.source_pixel_budgets, args.category_max_lines = build_source_layout(
        entries, originals
    )
    if use_pixel_layout(args):
        # Pixel budgets make the previously unlaid-out heuristic pointer texts
        # safe to relayout: each one keeps its own source window width.
        wrap_categories = wrap_categories | PIXEL_LAYOUT_EXTRA_CATEGORIES

    stats = {
        "entries": 0,
        "translated": 0,
        "changed": 0,
        "braced_controls": 0,
        "split_controls": 0,
        "sequence_repairs": 0,
        "excess_name_token_repairs": 0,
        "pokedex_category_repairs": 0,
        "battle_fragment_spacing_repairs": 0,
        "edge_spacing_repairs": 0,
        "buffer_spacing_repairs": 0,
        "unencodable_repairs": 0,
        "unencodable_characters": 0,
        "unencodable_reverted": 0,
        "deduped_controls": 0,
        "cc_hex_escapes": 0,
        "apostrophe_repairs": 0,
        "menu_line_break_repairs": 0,
        "menu_description_line_break_repairs": 0,
        "battle_prompt_layout_repairs": 0,
        "mission_name_trims": 0,
        "mission_name_max_width": mission_max_width,
        "start_menu_label_trims": 0,
        "start_menu_label_max_width": args.start_menu_label_max_width,
        "setting_name_trims": 0,
        "setting_name_max_width": args.setting_name_max_width,
        "actual_newline_repairs": 0,
        "wrapped": 0,
        "wrap_long_words": 0,
        "wrap_skipped_technical": 0,
        "fixed_slot_layout_repairs": 0,
        "fixed_slot_overrides_dropped": 0,
        "layout_mode": "pixels" if use_pixel_layout(args) else "chars",
        "window_overflows": 0,
        "single_row_overflows": 0,
        "remaining_control_mismatches": 0,
    }
    remaining = []
    overflows = []
    single_row = []
    unencodable = []

    for entry in entries:
        stats["entries"] += 1
        translated = entry.get("translated")
        if not translated:
            continue
        stats["translated"] += 1

        original = strip_hma_quotes(originals.get(entry.get("id"), entry.get("original", "")))
        before = translated

        text = translated

        text = normalize_outer_quotes(text)

        next_text, literal_word_repaired = replace_russian_literal_special_words(
            text, entry, args.target_lang
        )
        text = next_text

        next_text = normalize_actual_layout_breaks(text)
        stats["actual_newline_repairs"] += int(next_text != text)
        text = next_text

        next_text = normalize_braced_controls(text)
        stats["braced_controls"] += int(next_text != text)
        text = next_text

        # Runs before any width is measured: the quote tokens this introduces
        # are drawn on screen and have to be part of the layout.
        next_text, unencodable_repaired = normalize_unencodable_text(text, cmap)
        stats["unencodable_repairs"] += int(unencodable_repaired)
        text = next_text

        next_text = repair_split_controls(text)
        stats["split_controls"] += int(next_text != text)
        text = next_text

        next_text, sequence_changed = repair_control_sequences(text, original)
        stats["sequence_repairs"] += int(sequence_changed)
        text = next_text

        next_text, excess_names_repaired = remove_excess_name_tokens(text, original)
        stats["excess_name_token_repairs"] += int(excess_names_repaired)
        text = next_text

        if entry.get("category") == "pokedex_species":
            next_text, category_repaired = normalize_pokedex_category(text)
            stats["pokedex_category_repairs"] += int(category_repaired)
            text = next_text

        next_text, deduped = collapse_duplicate_state_controls(text)
        stats["deduped_controls"] += int(deduped)
        text = next_text

        next_text, cc_escaped = escape_hex_text_after_cc(text, original, cmap)
        stats["cc_hex_escapes"] += int(cc_escaped)
        text = next_text

        next_text = fix_apostrophes(text)
        stats["apostrophe_repairs"] += int(next_text != text)
        text = next_text

        next_text, menu_breaks_restored = restore_compact_menu_line_breaks(text, original, entry)
        stats["menu_line_break_repairs"] += int(menu_breaks_restored)
        text = next_text

        next_text, menu_description_breaks_restored = restore_menu_description_line_breaks(
            text, original, entry, args, cmap
        )
        stats["menu_description_line_break_repairs"] += int(menu_description_breaks_restored)
        text = next_text

        if entry.get("category") == "mission_names":
            next_text, trimmed = trim_mission_name(text, mission_max_width)
            stats["mission_name_trims"] += int(trimmed)
            text = next_text

        next_text, start_menu_trimmed = compact_start_menu_label(
            text, entry, original, args.start_menu_label_max_width
        )
        stats["start_menu_label_trims"] += int(start_menu_trimmed)
        text = next_text

        if entry.get("category") == "setting_names":
            next_text, setting_trimmed = trim_to_pixel_width(
                text, args.setting_name_max_width, cmap
            )
            stats["setting_name_trims"] += int(setting_trimmed)
            text = next_text

        next_text, wrapped, long_words, skipped_wrap = wrap_translation(
            text, entry, original, args, wrap_categories, cmap
        )
        stats["wrapped"] += int(wrapped)
        stats["wrap_long_words"] += long_words
        stats["wrap_skipped_technical"] += int(skipped_wrap)
        text = next_text

        # Wrapping token-rich dialogue can move a colour marker or a runtime
        # buffer across a word boundary. Repair the protected sequence again
        # after wrapping; doing it only before wrapping leaves screens such as
        # the trade prompt with duplicated red markers and the battle tutorial
        # with a visible ``[raw-escape-1]`` placeholder.
        next_text, post_wrap_sequence_changed = repair_control_sequences(
            text, original
        )
        stats["sequence_repairs"] += int(post_wrap_sequence_changed)
        text = next_text

        next_text, battle_prompt_layout_restored = restore_battle_prompt_layout(
            text, original, entry
        )
        stats["battle_prompt_layout_repairs"] += int(battle_prompt_layout_restored)
        text = next_text

        next_text, fragment_spacing_repaired = restore_short_battle_fragment_spacing(
            text, original, entry, args.target_lang
        )
        stats["battle_fragment_spacing_repairs"] += int(fragment_spacing_repaired)
        text = next_text

        next_text, edge_spacing_repaired = restore_edge_spacing(
            text, original, entry, cmap
        )
        stats["edge_spacing_repairs"] += int(edge_spacing_repaired)
        text = next_text

        next_text, buffer_spacing_repaired = restore_buffer_spacing(text, original)
        stats["buffer_spacing_repairs"] += int(buffer_spacing_repaired)
        text = next_text


        if args.target_lang == "ru" and entry.get("id") in RUSSIAN_PLAIN_SCRIPT_LAYOUTS:
            text = RUSSIAN_PLAIN_SCRIPT_LAYOUTS[entry["id"]]

        # Several "entries" are raw data the extractor could not prove is text.
        # Their machine translation mangles the bytes, and the encoder drops
        # whatever it cannot represent, so the injector would write corrupted
        # data over a region the game reads as something else. Keeping the
        # source bytes is the only safe outcome.
        if unencodable_characters(text, cmap) and not is_target_prose(text, cmap):
            text = original
            stats["unencodable_reverted"] += 1

        canonical_fixed = canonical_ru_fixed(
            entry.get("id"), entry.get("translated_fixed"), args.target_lang
        )
        if canonical_fixed != entry.get("translated_fixed"):
            entry["translated_fixed"] = canonical_fixed

        if (
            canonical_fixed == entry.get("translated_fixed")
            and entry.get("id") not in {
                "tbl_menu_pokemon_00021_417242",
            }
            and fixed_translation_is_redundant(entry, text, cmap)
        ):
            del entry["translated_fixed"]
            stats["fixed_slot_overrides_dropped"] += 1

        fixed_text = repair_fixed_translation(entry, original, args, wrap_categories, cmap)
        if fixed_text is not None:
            entry["translated_fixed"] = fixed_text
            stats["fixed_slot_layout_repairs"] += 1

        if text != before:
            entry["translated"] = text
            stats["changed"] += 1

        if use_pixel_layout(args) and entry.get("category") in wrap_categories:
            # A fixed-slot value replaces the full translation on screen, so
            # only the value the injector actually writes is measured.
            field = (
                "translated_fixed"
                if isinstance(entry.get("translated_fixed"), str)
                and entry["translated_fixed"].strip()
                else "translated"
            )
            value = entry.get(field)
            if isinstance(value, str) and value.strip() and entry_layout_overflows(
                value, entry, original, args, cmap
            ):
                stats["window_overflows"] += 1
                if len(overflows) < 400:
                    overflows.append(
                        {
                            "id": entry.get("id"),
                            "category": entry.get("category"),
                            "field": field,
                            "max_pixels": entry_pixel_budget(
                                entry, original, args, value, cmap
                            ),
                            "max_lines": entry_max_lines(entry, original, args),
                            "value": value,
                        }
                    )
            if isinstance(value, str) and value.strip():
                width = single_row_overflow(value, entry, original, args, cmap)
                if width:
                    stats["single_row_overflows"] += 1
                    if len(single_row) < 400:
                        single_row.append(
                            {
                                "id": entry.get("id"),
                                "category": entry.get("category"),
                                "width": width,
                                "original": original,
                                "value": value,
                            }
                        )

        # Anything the charset cannot draw disappears without a trace, so every
        # value the injector will write is checked, not just the wrapped ones.
        for check_field in ("translated", "translated_fixed"):
            check_value = entry.get(check_field)
            if not isinstance(check_value, str) or not check_value.strip():
                continue
            missing = unencodable_characters(check_value, cmap)
            # Some extracted script/pointer entries are deliberately reverted
            # to raw ROM bytes when they are not target-language prose. Their
            # byte selectors are not ordinary PCS text and would otherwise
            # flood the report with false positives (the injector validates
            # those entries separately and reports zero encode errors). Count
            # only actual Russian prose here, where a missing glyph would be
            # visible to the player.
            if missing and is_target_prose(check_value, cmap):
                stats["unencodable_characters"] += len(missing)
                if len(unencodable) < 200:
                    unencodable.append(
                        {
                            "id": entry.get("id"),
                            "category": entry.get("category"),
                            "field": check_field,
                            "characters": sorted(set(missing)),
                            "value": check_value[:160],
                        }
                    )

        if not controls_match(text, original):
            stats["remaining_control_mismatches"] += 1
            if len(remaining) < 200:
                remaining.append(
                    {
                        "id": entry.get("id"),
                        "category": entry.get("category"),
                        "original_controls": control_sequence(original),
                        "translated_controls": control_sequence(text),
                    }
                )

    Path(args.output).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if args.report:
        Path(args.report).write_text(
            json.dumps(
                {
                    "stats": stats,
                    "source_pixel_budgets": args.source_pixel_budgets,
                    "remaining": remaining,
                    "window_overflows": overflows,
                    "single_row_overflows": single_row,
                    "unencodable": unencodable,
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    for key, value in stats.items():
        print(f"{key}: {value}")
    print(f"output: {args.output}")


if __name__ == "__main__":
    main()
