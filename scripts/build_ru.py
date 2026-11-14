# -*- coding: utf-8 -*-
"""Build the Russian ROM and its BPS patch from the English Pokémon Unbound ROM.

    python scripts/build_ru.py [--rom rom/unbound.gba] [--out out/ru]

1. Check that the source ROM is the supported English revision (MD5).
2. Check the translation (scripts/ru_check.py) and assemble translation/ru/
   into the controlfixed JSON the injector reads (scripts/ru_texts.py).
3. 005_hybrid_injector.py: the texts plus the runtime patches in patches/ru/
   (Cyrillic fonts, redrawn UI graphics, credits page...).
4. scripts/apply_ru_splash.py: the "P.E. presents" startup splash.
5. Read every translated string back from the finished ROM the way the game
   does (through its pointers, or at its address) and compare it with the
   translation: a write that clobbered another string fails the build.
6. Prove every pointer the injector rewrote (scripts/ru_sources.py): a
   "pointer" inside graphics or script code would be corrupted silently.
7. scripts/create_bps.py: the shareable patch.

The build stops when the injector reports any loss or pointer problem.
Results in ``--out``: unbound-ru.gba (keep it private), unbound-ru.bps (share
this), hybrid-map-ru.json (injection report), unbound-texts-ru.json.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from ru_check import check
from ru_sources import load_verified, unproven_rewrites
from ru_texts import ROOT, TRANSLATION_DIR, Translation

from lib.pcs_text import Charmap

SOURCE_MD5 = "9cad8e771940e7f7094d13911552cef0"
ZERO_STATS = (
    "skipped_pointer_mismatch", "skipped_implausible_pointer", "skipped_pointer_overlap",
    "skipped_no_space", "encode_errors", "fixed_truncated", "no_relocation_truncated",
    "ability_descriptions_compacted",
)
ROM_BASE = 0x08000000


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def run(*args):
    print("+ python", " ".join(str(arg) for arg in args), flush=True)
    subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def load_injector():
    spec = importlib.util.spec_from_file_location("hybrid_injector", ROOT / "005_hybrid_injector.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def readback_problems(document, rom, report):
    """Translated strings that do not read back intact from the built ROM."""
    injector = load_injector()
    cmap = Charmap("ru")
    relocated = {item["id"] for item in report["relocations"]}
    patched = set(report.get("runtime_patch_entry_ids", []))
    problems = []
    for entry in document["entries"]:
        text = injector.strip_hma_quotes(entry.get("translated", ""))
        if not text or entry["id"] in patched or text == injector.strip_hma_quotes(entry.get("original", "")):
            continue
        expected = injector.encode_text(
            cmap, injector.translation_for_injection(entry), plain_script=entry["category"] == "plain_scripts"
        )
        if entry["id"] in relocated:
            offsets = {
                int.from_bytes(rom[source:source + 4], "little") - ROM_BASE
                for source in (int(value, 16) for value in entry["pointer_sources"])
            }
        else:
            offsets = {int(entry["address"], 16)}
        for offset in sorted(offsets):
            if rom[offset:offset + len(expected)] != expected:
                problems.append(f"{entry['id']}: the ROM at 0x{offset:X} does not hold its translation")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rom", default="rom/unbound.gba", help="English Pokémon Unbound ROM")
    parser.add_argument("--out", default="out/ru", help="output directory")
    parser.add_argument("--translation", default=str(TRANSLATION_DIR), help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    rom = (ROOT / args.rom).resolve()
    out = (ROOT / args.out).resolve()
    if not rom.exists():
        raise SystemExit(f"no source ROM at {rom}: put the English Pokémon Unbound ROM there")
    if md5(rom) != SOURCE_MD5:
        raise SystemExit(f"{rom} has MD5 {md5(rom)}, expected {SOURCE_MD5} (English Pokémon Unbound)")
    out.mkdir(parents=True, exist_ok=True)

    translation = Translation(args.translation)
    errors, warnings = check(translation)
    if errors:
        print("\n".join(errors))
        raise SystemExit(f"{len(errors)} translation error(s); run scripts/ru_check.py")
    print(f"translation: {len(translation.entries)} entries, {len(warnings)} warning(s)")
    document = translation.document()
    texts = out / "unbound-texts-ru.json"
    texts.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")

    built = out / "unbound-ru.gba"
    report_path = out / "hybrid-map-ru.json"
    patch = out / "unbound-ru.bps"
    run("005_hybrid_injector.py", rom, texts, "-o", built, "--target-lang", "ru", "--map-output", report_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    problems = {name: report["stats"][name] for name in ZERO_STATS if report["stats"].get(name)}
    if problems or report["missing_relocations"] or report["missing_fixed_slots"]:
        raise SystemExit(f"injection is not release-safe: {problems}")
    run("scripts/apply_ru_splash.py", built)
    built_bytes = built.read_bytes()
    clobbered = readback_problems(document, built_bytes, report)
    if clobbered:
        print("\n".join(clobbered))
        raise SystemExit(f"{len(clobbered)} translated string(s) were overwritten in the ROM")
    print("readback: every translated string is intact in the ROM")
    unproven = unproven_rewrites(rom.read_bytes(), built_bytes, report, load_verified(args.translation))
    if unproven:
        print("\n".join(unproven))
        raise SystemExit(
            f"{len(unproven)} rewritten pointer(s) are not proven text references: remove a false source from"
            " entries.json, or check it by hand and list it in translation/ru/verified_sources.json"
        )
    print("pointers: every rewritten pointer is a proven text reference")
    run("scripts/create_bps.py", rom, built, "-o", patch)
    print(f"ROM:   {built.relative_to(ROOT)}  (MD5 {md5(built)}; private, do not share)")
    print(f"Patch: {patch.relative_to(ROOT)}  (MD5 {md5(patch)})")
    print(f"Map:   {report_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
