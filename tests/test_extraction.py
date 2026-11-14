import importlib.util
import sys
import unittest
from pathlib import Path

from lib.pcs_text import Charmap, decode_pcs

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "001_extract_unbound_text.py"
SPEC = importlib.util.spec_from_file_location("extract_unbound_text", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
EXTRACTOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = EXTRACTOR
SPEC.loader.exec_module(EXTRACTOR)


def decode(text: str):
    encoded = Charmap().encode(text)
    return decode_pcs(encoded, 0, len(encoded))


class AlignedPointerTextTests(unittest.TestCase):
    def test_nature_names_have_both_summary_pointer_tables(self):
        nature_tables = [
            table
            for table in EXTRACTOR.POINTER_TABLES
            if table.category == "nature_names"
        ]
        self.assertEqual(
            [(table.start, table.count) for table in nature_tables],
            [(0x463E60, 25), (0x1FE65F4, 25)],
        )

    def test_trainer_names_read_every_gtrainers_name_slot(self):
        table = next(t for t in EXTRACTOR.FIXED_TABLES if t.category == "trainer_names")
        # 743 FireRed struct Trainer records of 40 bytes; trainerName[12] at +4.
        self.assertEqual(
            (table.start, table.count, table.slot_size, table.stride),
            (0x23EAC8 + 4, 743, 12, 40),
        )

    def test_pokedex_cry_control_has_explicit_owner(self):
        table_name, addresses = EXTRACTOR.MANUAL_TEXT_TABLES["menu_pokedex"]
        self.assertEqual(table_name, "data.menus.text.pokedex.controls")
        self.assertEqual(addresses, [0x415FAD])

    def test_opening_difficulty_selector_has_all_unaligned_labels(self):
        table_name, addresses = EXTRACTOR.MANUAL_TEXT_TABLES["menu_game_settings"]

        self.assertEqual(table_name, "data.menus.text.gameSettings")
        self.assertEqual(addresses[-2:], [0x75CE9A, 0x75CEA6])
        self.assertEqual(EXTRACTOR.MANUAL_TEXT_POINTER_SOURCES[0x75CE9A], [0x75CD61])
        self.assertEqual(EXTRACTOR.MANUAL_TEXT_POINTER_SOURCES[0x75CEA6], [0x75CDAF])

    def test_gendered_dialogue_fragments_have_explicit_owners(self):
        table_name, addresses = EXTRACTOR.MANUAL_TEXT_TABLES[
            "gendered_dialogue_fragments"
        ]

        self.assertEqual(table_name, "data.dialogue.text.genderedFragments")
        self.assertEqual(len(addresses), 54)
        self.assertIn(0x789224, addresses)  # him
        self.assertIn(0x78922E, addresses)  # her
        self.assertIn(0x793FCB, addresses)  # boy
        self.assertIn(0x793FCF, addresses)  # girl
        self.assertIn(0x1EF97B3, addresses)  # dudette
        self.assertEqual(
            EXTRACTOR.MANUAL_TEXT_POINTER_SOURCES[0x1F8DD33],
            [0x1E709FB, 0x1E9EE30, 0x1EA34E9, 0x1EA5258, 0x1EA57C1, 0x1EAB91D],
        )

    def test_pokedex_unknown_fallback_label_cannot_relocate(self):
        result = decode("Unknown")
        entry = EXTRACTOR.make_entry(
            "scr_1A357CC",
            "pointer_texts",
            0x1A357CC,
            result,
            result.byte_length,
            True,
            [0x88E34, 0x165BC34],
        )

        self.assertTrue(entry["no_relocation"])

    def test_accepts_sentence_and_short_label(self):
        self.assertTrue(
            EXTRACTOR.looks_like_aligned_pointer_text(
                decode("The Wireless Adapter is not connected.")
            )
        )
        self.assertTrue(EXTRACTOR.looks_like_aligned_pointer_text(decode("Bug Gem")))

    def test_rejects_control_only_and_repetitive_data(self):
        self.assertFalse(EXTRACTOR.looks_like_aligned_pointer_text(decode("\\CCF7î")))
        self.assertFalse(
            EXTRACTOR.looks_like_aligned_pointer_text(decode("zzzzizzjiiii"))
        )
        self.assertFalse(EXTRACTOR.looks_like_aligned_pointer_text(decode("AAAA")))

    def test_rejects_mid_string_fragment(self):
        self.assertFalse(
            EXTRACTOR.looks_like_aligned_pointer_text(
                decode("you gave me. It is so intriguing!")
            )
        )

    def test_rejects_trainer_struct_and_adjacent_binary_targets(self):
        self.assertTrue(EXTRACTOR.is_aligned_pointer_target_excluded(0x24019A))
        self.assertTrue(EXTRACTOR.is_aligned_pointer_target_excluded(0x246AE0))
        self.assertFalse(EXTRACTOR.is_aligned_pointer_target_excluded(0x24F1A7))

    def test_address_merge_prefers_specific_entry_and_unions_sources(self):
        script = {
            "id": "scr_123456",
            "category": "scripts",
            "address": "0x123456",
            "byte_length": 8,
            "pointer_sources": ["0x100"],
            "is_pointer_based": True,
        }
        table = {
            "id": "tbl_menu_00000_123456",
            "category": "menu",
            "address": "0x123456",
            "byte_length": 8,
            "pointer_sources": ["0x200"],
            "is_pointer_based": True,
            "table_name": "data.menu",
        }
        merged = EXTRACTOR.merge_entries_by_address([script, table])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["category"], "menu")
        self.assertEqual(merged[0]["pointer_sources"], ["0x100", "0x200"])

    def test_pointer_alias_overlapping_structured_slot_is_rejected(self):
        rom = bytearray(128)
        source = 4
        target = 40
        encoded = Charmap().encode("    Dawn Stone")
        rom[source: source + 4] = (0x08000000 + target).to_bytes(4, "little")
        rom[target: target + len(encoded)] = encoded

        entries, stats = EXTRACTOR.scan_pointer_texts(
            bytes(rom),
            known_targets={44},
            known_pointer_sources=set(),
            min_target=1,
            max_length=64,
            start_index=0,
            occupied_ranges=[(44, 57)],
        )

        self.assertEqual(entries, [])
        self.assertEqual(stats["overlap_targets"], 1)

    @staticmethod
    def _glued_rom(prefix: bytes, text: str, size: int = 256, target: int = 100):
        """A ROM whose text at ``target`` starts with ``prefix`` bytes."""
        rom = bytearray(size)
        encoded = Charmap().encode(text)
        rom[target: target + len(prefix)] = prefix
        rom[target + len(prefix): target + len(prefix) + len(encoded)] = encoded
        # A stray aligned pointer to the region start, as applymovement
        # operands and data pointers are in the ROM.
        rom[8:12] = (0x08000000 + target).to_bytes(4, "little")
        return rom

    @staticmethod
    def _scan(rom: bytearray):
        return EXTRACTOR.scan_pointer_texts(
            bytes(rom),
            known_targets=set(),
            known_pointer_sources=set(),
            min_target=1,
            max_length=200,
            start_index=0,
        )

    def test_movement_data_glued_to_dialogue_is_not_a_text_owner(self):
        # applymovement script "04 FE", then the dialogue a loadword loads.
        rom = self._glued_rom(b"\x04\xFE", "Oh. You are the one who beat my brother, right?")
        rom[38:40] = b"\x0F\x00"
        rom[40:44] = (0x08000000 + 102).to_bytes(4, "little")
        rom[44:46] = b"\x09\x06"

        entries, stats = self._scan(rom)

        self.assertEqual([entry["address"] for entry in entries], ["0x66"])
        self.assertEqual(entries[0]["id"], "scr_000066")
        self.assertEqual(entries[0]["category"], "scripts")
        self.assertEqual(entries[0]["pointer_sources"], ["0x28"])
        self.assertEqual(stats["glued_data_targets"], 1)

    def test_trainerbattle_dialogue_inherits_its_glued_region(self):
        # Pointer top byte + "callstd 6; end", then a trainer's intro text
        # that only a trainerbattle operand loads.
        rom = self._glued_rom(b"\x08\x09\x06\x02", "My school told me it was too dangerous to come here.")
        rom[60:66] = b"\x5C\x00\x1B\x00\x00\x00"
        rom[66:70] = (0x08000000 + 104).to_bytes(4, "little")
        rom[70:74] = (0x08000000 + 200).to_bytes(4, "little")

        entries, stats = self._scan(rom)

        self.assertEqual([entry["address"] for entry in entries], ["0x68"])
        self.assertEqual(entries[0]["category"], "scripts")
        self.assertEqual(entries[0]["pointer_sources"], ["0x42"])
        self.assertEqual(stats["glued_data_targets"], 1)

    def test_text_entered_part_way_keeps_its_owner(self):
        rom = self._glued_rom(b"", "Let us watch them set up hazards when you are around!")
        rom[38:40] = b"\x0F\x00"
        rom[40:44] = (0x08000000 + 107).to_bytes(4, "little")
        rom[44:46] = b"\x09\x06"

        entries, stats = self._scan(rom)

        self.assertEqual([entry["address"] for entry in entries], ["0x64"])
        self.assertEqual(stats["glued_data_targets"], 0)

    def test_text_control_prefix_is_not_glued_data(self):
        # " \CC0300  " is a text control code, not movement or script data.
        rom = self._glued_rom(b"\x00\xFC\x03\x00\x00\x00", "Get started with the battle then!")
        rom[38:40] = b"\x0F\x00"
        rom[40:44] = (0x08000000 + 106).to_bytes(4, "little")
        rom[44:46] = b"\x09\x06"

        entries, stats = self._scan(rom)

        self.assertEqual(stats["glued_data_targets"], 0)
        self.assertIn("0x64", [entry["address"] for entry in entries])

    def test_trainer_and_buffered_texts_are_script_sources_in_the_high_bank_only(self):
        # Unbound's own scripts live in bank 0x1E; the same commands in older
        # banks belong to dead Unbound 1.x and FireRed trainers.
        rom = bytearray(0x1E00040)
        pointer = (0x08000100).to_bytes(4, "little")
        for base in (0x100000, 0x1E00000):
            rom[base:base + 2] = b"\x5C\x0D"  # trainerbattle 13: intro, defeat
            rom[base + 6:base + 10] = pointer
            rom[base + 10:base + 14] = pointer
            rom[base + 20:base + 22] = b"\x85\x00"  # bufferstring 0
            rom[base + 22:base + 26] = pointer

        for operand in (6, 10, 22):
            self.assertTrue(EXTRACTOR.is_script_text_pointer_source(rom, 0x1E00000 + operand))
            self.assertFalse(EXTRACTOR.is_script_text_pointer_source(rom, 0x100000 + operand))

    def test_mid_string_manual_menu_owner_is_excluded(self):
        self.assertIn(0x41736B, EXTRACTOR.MANUAL_TEXT_EXCLUDED_ADDRESSES)

    @staticmethod
    def _loader(rom: bytearray, offset: int, target: int):
        """setword BATTLE_STRING_LOADER, target; printstring 0x184."""
        rom[offset:offset + 5] = EXTRACTOR.BATTLE_STRING_LOADER_SETWORD
        rom[offset + 5:offset + 9] = (0x08000000 + target).to_bytes(4, "little")
        rom[offset + 9:offset + 12] = b"\x10\x84\x01"
        return offset + 5

    def test_battle_string_loader_operand_is_a_text_source(self):
        rom = bytearray(256)
        encoded = Charmap().encode("\\\\13 transformed!")
        rom[100:100 + len(encoded)] = encoded
        operand = self._loader(rom, 10, 100)  # unaligned, as in CFRU scripts

        entries, _stats = self._scan(rom)

        self.assertEqual(operand % 4, 3)
        self.assertEqual([entry["address"] for entry in entries], ["0x64"])
        self.assertEqual(entries[0]["category"], "pointer_texts")
        self.assertEqual(entries[0]["pointer_sources"], [f"0x{operand:X}"])

    def test_battle_string_sharing_a_tail_gets_its_own_entry(self):
        rom = bytearray(256)
        encoded = Charmap().encode("But \\\\0F can’t use\nthe move!")
        rom[100:100 + len(encoded)] = encoded
        rom[8:12] = (0x08000000 + 100).to_bytes(4, "little")
        operand = self._loader(rom, 30, 104)

        entries, stats = self._scan(rom)

        self.assertEqual([entry["address"] for entry in entries], ["0x64", "0x68"])
        tail = entries[1]
        self.assertEqual(tail["shared_tail_of"], entries[0]["id"])
        self.assertEqual(tail["pointer_sources"], [f"0x{operand:X}"])
        self.assertEqual(tail["byte_length"], entries[0]["byte_length"] - 4)
        self.assertEqual(stats["shared_tail_targets"], 1)

    def test_loaded_battle_format_string_needs_a_word(self):
        self.assertTrue(EXTRACTOR.looks_like_battle_format_text(decode("\\\\13’s \\\\00\n\\\\01")))
        self.assertFalse(EXTRACTOR.looks_like_battle_format_text(decode("\\\\30")))
        self.assertFalse(EXTRACTOR.looks_like_battle_format_text(decode("")))

    def test_bounty_descriptions_use_non_scrolling_category(self):
        self.assertEqual(len(EXTRACTOR.MISSION_DESCRIPTION_TEXT_ADDRESSES), 82)
        for address in EXTRACTOR.MISSION_DESCRIPTION_TEXT_ADDRESSES:
            self.assertEqual(
                EXTRACTOR.pointer_text_category(b"", address, []),
                "mission_descriptions",
            )

    def test_mission_registration_title_source(self):
        rom = bytearray(32)
        source = 4
        rom[source - 2: source] = b"\x0F\x00"
        rom[source: source + 4] = (0x08123456).to_bytes(4, "little")
        rom[source + 4] = 0x04
        rom[source + 5: source + 9] = (
                0x08000000 + EXTRACTOR.MISSION_HANDLER_ROM_OFFSET
        ).to_bytes(4, "little")
        self.assertTrue(
            EXTRACTOR.is_mission_registration_title_pointer_source(rom, source)
        )
        rom[source + 4] = 0x05
        self.assertFalse(
            EXTRACTOR.is_mission_registration_title_pointer_source(rom, source)
        )

    def test_mission_registration_title_addresses_are_unique(self):
        rom = bytearray(64)
        source = 4
        title = 40
        rom[source - 2: source] = b"\x0F\x00"
        rom[source: source + 4] = (0x08000000 + title).to_bytes(4, "little")
        rom[source + 4] = 0x04
        rom[source + 5: source + 9] = (
                0x08000000 + EXTRACTOR.MISSION_HANDLER_ROM_OFFSET
        ).to_bytes(4, "little")
        self.assertEqual(
            EXTRACTOR.mission_registration_title_addresses(rom), {title}
        )


if __name__ == "__main__":
    unittest.main()
