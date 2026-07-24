# Pokémon GO Catalogue Generator

Generates `pokemon.json`, `idRegistry.json`, and `validation-report.md` from
[DittoBase](https://www.dittobase.com/pokemon-go) for use as reference catalogue
data in the PokeStock inventory application.

This tool does **not** generate inventory counts. It generates catalogue
(reference) data only.

---

## Setup

```bash
cd tools/catalogue-generator
pip install -r requirements.txt
```

Requires Python 3.11+.

---

## Usage

```bash
# Generate all three pilot families (bulbasaur, cubone, pikachu)
python main.py --pilot

# Generate a single family
python main.py --family pikachu
python main.py --family bulbasaur
python main.py --family cubone

# Force re-download (bypass local HTML cache)
python main.py --pilot --no-cache
python main.py --family pikachu --no-cache
```

---

## Output files

All files are written to `output/`:

| File | Description |
|---|---|
| `pokemon.json` | The catalogue. Follows the schema defined in the spec. |
| `idRegistry.json` | Persistent ID registry. Once an ID is assigned, it never changes even if the display name changes later. |
| `validation-report.md` | Per-family counts, shiny breakdown, background/costume lists, and any warnings. |

---

## Caching

Downloaded DittoBase HTML is cached to `cache/`. Subsequent runs use the
cached copy unless `--no-cache` is passed.

The sitemap is also cached as `cache/_sitemap_pokemon-go.xml`.

---

## Pilot scope

- Families: **Bulbasaur**, **Cubone**, **Pikachu**
- Excluded: Shadow variants, Mega Evolutions, Primal Reversions, fused forms
- The tool will stop and explain the failure if any page cannot be parsed
  reliably. It will not silently guess missing data.
- `pokemon.json` is not written if validation fails.

---

## Correction rules applied

1. **GO Fest 2025 Dark Skies** – If a background title contains "Dark Skies"
   and the base Pokémon is not Gigantamax, `battleForm` is set to `"Dynamax"`.

2. **Shiny availability** – Determined exclusively from DittoBase's
   `isShinyReleased` field. Shiny sprite existence is never used as proof.

---

## Architecture

| Module | Responsibility |
|---|---|
| `downloader.py` | Fetch pages from DittoBase; manage the local cache. |
| `parser.py` | Extract structured data from the Next.js RSC payload in each page. |
| `normaliser.py` | Build IDs, apply corrections, expand background variants. |
| `validator.py` | Validate the full entry list before export. |
| `exporter.py` | Write output files; blocks export if validation failed. |
| `main.py` | CLI entry point (argparse). |
