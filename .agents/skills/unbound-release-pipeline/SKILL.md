---
name: unbound-release-pipeline
description: Maintain or diagnose the GitHub Actions workflows of the Russian Pokemon Unbound translation. Use for the release workflow (ROM secret, MD5 check, build_ru.py in CI, BPS asset, tags) or the test workflow; do not use for local ROM builds or translation wording.
---

# Unbound Release Pipeline

`.github/workflows/release.yml` is the implementation; `README.md` documents how players use the patch. Keep changes
narrow and never expose ROM data.

## Contract

- Triggers: a pushed `v*` tag or a manual dispatch with a tag input.
- Input: `translation/ru/` from the commit and the secret `UNBOUND_ENGLISH_ROM_URL` (a private direct ROM link).
- Verify the ROM MD5 `9cad8e771940e7f7094d13911552cef0`, then run `python scripts/build_ru.py` unchanged: it is the
  release gate (zero injector counters, readback).
- Publish only `out/ru/unbound-ru.bps`; delete the built and source ROMs before publishing.
- A missing secret fails the run with a clear error; no partial release.

`.github/workflows/test.yml` compiles the sources, runs `scripts/ru_check.py`, smoke-tests every CLI `--help` and
runs `pytest` on Windows, macOS and Linux for the oldest and newest supported Python.

## Stop Conditions

Abort a design that could upload a ROM, bypass the MD5 check, skip `build_ru.py`'s checks, publish a lossy build,
or print the secret.

## Verification

- `git diff --check`; parse the YAML with an available parser.
- Confirm the asset list is the single BPS and that no step echoes `UNBOUND_ENGLISH_ROM_URL`.
- Hosted behavior (tags, secrets, release creation) can only be verified on GitHub; say so in the report.
