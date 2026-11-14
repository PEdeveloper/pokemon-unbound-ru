---
name: unbound-translation-run
description: Prepare, run, resume, or diagnose the LLM translation pipeline (002/003) for Pokemon Unbound. Use for PokeAPI localization, LLM endpoints, authentication, workers/batches/rate limits, filters, glossary enforcement, or translating newly extracted strings in bulk; for edits of the existing Russian text use unbound-ru-editing.
---

# Unbound Translation Run

The Russian translation is finished and lives in `translation/ru/`; it is edited with `unbound-ru-editing`. This
pipeline is for bulk machine translation: new strings, a research pass, or another language.

## Inputs And Output

- Input must be prepared JSON with `translation_source` and protected placeholder metadata. Never translate raw
  extraction output directly.
- Output preserves the input JSON shape and fills `translated`; it is not injection-ready until controlfix runs.
- Targets: `de`, `en`, `es`, `fr`, `id`, `it`, `pt`, `pt-br`, `ru`.

## Workflow

```bash
python 002_prepare_translation_text.py out/unbound-texts.json -o out/unbound-texts-prepared.json
python 003_llm_translate.py out/unbound-texts-prepared.json --target ru --api-base <URL> --api-key <KEY> --model <MODEL> --workers 4 --batch-size 20 -o out/unbound-texts-ru.json
```

- `--resume` continues with the same input/output; `--rate-limit N` caps requests.
- `--endpoints` spreads batches over the NVIDIA and Cloudflare Workers AI endpoints configured in `.env`
  (see `.env.example`, `lib/translation_endpoints.py`). `.env` is private and ignored by Git.
- `--auth chatgpt` works after `codex login` or with `CODEX_ACCESS_TOKEN`.
- Filters: `--include-ids`, `--include-id-ranges`, `--include-categories`, `--include-category-prefixes`,
  `--exclude-categories`, `--priority-order --limit N`.

Strings translated this way enter `translation/ru/` one record at a time (`ru_edit.py` with the controlfixed
value), never by regenerating the store.

## Glossary

`glossaries/<target>.json` loads automatically. Each term has `source`, `target`, `kind`; optional `note`,
`case_sensitive` (default true), `categories` (limits ambiguous terms such as mission titles to `mission_names`).
Rigid limits use `limits` with `categories`, `max_length`, `length_unit` (`visible_characters`, `pixels`,
`pcs_bytes`); compact wording goes in `target`, full wording in `full_target`, with `use_compact_target` on the
failing limit. Matched terms become protected placeholders during LLM calls; a response that loses, duplicates or
invents one is rejected. On resume, translations missing a required target are queued again.

## PokeAPI First

PokeAPI localization precedes the LLM for Pokémon names/species/descriptions, moves, items, abilities, types,
natures and habitats. Responses are cached under `.cache/pokeapi` (ignored by Git). Tune with `--pokeapi-workers`,
`--pokeapi-cache`, `--pokeapi-timeout`, `--pokeapi-base`; `--no-pokeapi` only for diagnosis. Russian Pokémon names
come from `resources/ru_pokemon_names.json` (Bulbapedia, `scripts/build_ru_pokemon_names.py`).

## Localization Rules

For manual wording: PokeAPI, then Bulbapedia and Pokémon Database. Preserve all placeholders and engine tokens.
Do not add language-specific branches to shared Python scripts.

## Verification And Failure Handling

- Confirm output shape/count and filled `translated` values.
- Validate tokens against prepared `semantic_token_placeholders`, not existing target text.
- Retry malformed batches with smaller batches or targeted ids; never accept partial output. Leave a string that
  still fails untranslated and report its id.
- Run `004_controlfix_translations.py --target-lang ru` before injection.
