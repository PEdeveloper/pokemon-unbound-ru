"""Proof that rewritten pointer sources are text references (scripts/ru_sources.py)."""
from __future__ import annotations

import json
import sys

from lib.pcs_text import Charmap
from tests.helpers import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import ru_sources  # noqa: E402
import ru_texts  # noqa: E402

CMAP = Charmap("ru")
BASE = 0x08000000


def rom_with_texts(size=0x400):
    rom = bytearray(b"\x00" * size)
    for offset, text in ((0x200, "Да"), (0x240, "Нет"), (0x280, "Ладно"), (0x2C0, "Пока")):
        encoded = CMAP.encode(text)
        rom[offset:offset + len(encoded)] = encoded
    return rom


def put_word(rom, offset, value):
    rom[offset:offset + 4] = value.to_bytes(4, "little")


def test_script_operands_prove_a_source():
    rom = rom_with_texts()
    rom[0x10:0x12] = b"\x0f\x00"
    put_word(rom, 0x12, BASE + 0x200)
    assert ru_sources.proof(rom, "scr_200", 0x12) == "loadpointer"
    rom[0x30] = 0x67
    put_word(rom, 0x31, BASE + 0x240)
    assert ru_sources.proof(rom, "scr_240", 0x31) == "message"


def test_thumb_literal_pool_proves_a_source():
    rom = rom_with_texts()
    code = [0xB510, 0x1C04, 0x2000, 0x6800, 0x1C20, 0x4800, 0xF000, 0xF800, 0x2001, 0xBC10, 0xBC02, 0x4708]
    for index, value in enumerate(code):
        rom[0x100 + 2 * index:0x102 + 2 * index] = value.to_bytes(2, "little")
    literal = 0x120
    ldr = 0x100 + 2 * 5
    imm = (literal - ((ldr + 4) & ~3)) // 4
    rom[ldr:ldr + 2] = (0x4800 | imm).to_bytes(2, "little")
    put_word(rom, literal, BASE + 0x280)
    assert ru_sources.proof(rom, "scr_280", literal) == "thumb literal pool"


def test_text_table_proves_a_source_and_data_does_not():
    rom = rom_with_texts()
    for index, target in enumerate((0x200, 0x240, 0x280)):
        put_word(rom, 0x180 + 8 * index, BASE + target)
    assert ru_sources.proof(rom, "scr_240", 0x188) == "text table"
    put_word(rom, 0x1F0, BASE + 0x2C0)  # a lone word in data
    assert ru_sources.proof(rom, "scr_2C0", 0x1F0) is None


def test_unproven_rewrites_skip_untouched_proven_and_verified_sources():
    rom = rom_with_texts()
    put_word(rom, 0x1F0, BASE + 0x2C0)
    built = bytearray(rom)
    put_word(built, 0x1F0, BASE + 0x380)
    report = {"relocations": [{"id": "scr_2C0", "pointer_sources": ["0x1F0"]}]}
    problems = ru_sources.unproven_rewrites(bytes(rom), bytes(built), report, {})
    assert len(problems) == 1 and problems[0].startswith("scr_2C0: pointer source 0x1F0")
    verified = {("scr_2C0", "0x1F0"): "checked by hand"}
    assert ru_sources.unproven_rewrites(bytes(rom), bytes(built), report, verified) == []
    assert ru_sources.unproven_rewrites(bytes(rom), bytes(rom), report, {}) == []


def test_verified_sources_name_real_entries_and_sources():
    path = ru_texts.TRANSLATION_DIR / ru_sources.VERIFIED_NAME
    items = json.loads(path.read_text(encoding="utf-8"))
    records = ru_texts.Translation().records
    assert items
    for item in items:
        assert set(item) == {"entry", "source", "why"}, item
        assert item["why"].strip(), item
        assert item["source"] in records[item["entry"]]["pointer_sources"], item
