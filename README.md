# Pokémon GO Catalogue Generator

Generates and safely maintains `pokemon.json`, `idRegistry.json`, and
`validation-report.md` from [DittoBase](https://www.dittobase.com/pokemon-go)
for use as reference catalogue data in the PokeStock inventory application.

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

# Run safely against an isolated output directory
mkdir output-test
cp output/pokemon.json output/idRegistry.json output-test/
python main.py --family pikachu --output-dir output-test
```

---

## Output files

All files are written to `output/`:

| File | Description |
|---|---|
| `pokemon.json` | The catalogue. Follows the schema defined in the spec. |
| `idRegistry.json` | Persistent ID registry. Once an ID is assigned, it never changes even if the display name changes later. |
| `validation-report.md` | Per-family counts, shiny breakdown, background/costume lists, and any warnings. |

`manualEntries.json` is a version-controlled input containing complete
standalone catalogue entries that DittoBase does not yet provide.

---

## Caching

Downloaded DittoBase HTML is cached to `cache/`. Subsequent runs use the
cached copy unless `--no-cache` is passed.

The sitemap is also cached as `cache/_sitemap_pokemon-go.xml`.

---

## Complete update workflow

The generator remains a snapshot scraper. A run performs these stages:

1. Discover, download, parse, and normalise the requested DittoBase pages.
2. Load the previously published `pokemon.json`.
3. Load complete entries from `manualEntries.json`.
4. Reconcile all three inputs without implicitly deleting catalogue records.
5. Validate the complete reconciled catalogue.
6. Export only after validation succeeds.

Use `python main.py --all` for a complete DittoBase refresh. Entries that were
published previously but are no longer present in a full scrape are retained
and reported as **retained-missing**. They are never automatically removed.

Scoped commands such as `--family pikachu`, `--pilot`, and `--generation 1`
refresh only the selected source-key scope. All entries outside that scope are
preserved unchanged, so `pokemon.json` remains a complete catalogue.

A scoped run requires its output directory to already contain a complete
`pokemon.json` and matching `idRegistry.json`. For an isolated scoped run,
first copy both published files into the isolated directory. Alternatively,
seed a new output directory by running `--all` against it. The generator
aborts rather than exporting a scoped subset when no catalogue baseline exists.

If neither meaningful catalogue content nor the registry changed,
`pokemon.json` and `idRegistry.json` are left untouched and the command reports
`No catalogue changes detected.` The validation report is still refreshed.

## Manual entries

`manualEntries.json` must contain a JSON array. Each item is a complete
catalogue entry using the normal catalogue schema, plus an authoring-only
`sourceKey`. Manual source keys must begin with `manual:` and remain permanent.
They are removed from the exported record.

Example: adding a missing Dynamax Wailmer:

```json
[
  {
    "sourceKey": "manual:wailmer-dynamax",
    "id": "wailmer_dynamax",
    "displayName": "Dynamax Wailmer",
    "family": {
      "id": "wailmer",
      "name": "Wailmer"
    },
    "species": "Wailmer",
    "pokedexNumber": 320,
    "form": null,
    "regionalForm": null,
    "costume": null,
    "battleForm": "Dynamax",
    "background": null,
    "status": "Released",
    "shinyAvailable": true,
    "spriteUrl": "https://example.invalid/wailmer.png",
    "backgroundUrl": null,
    "tags": [
      "Dynamax"
    ]
  }
]
```

Replace the example sprite URL with the intended permanent asset URL. Run
against an isolated directory first:

```bash
mkdir output-review
cp output/pokemon.json output/idRegistry.json output-review/
python main.py --family wailmer --output-dir output-review
```

Manual records are standalone entries only. Field-level overrides of
DittoBase records are not supported. Manual entries are global catalogue
inputs: every run, including a scoped DittoBase run, reconciles all records in
`manualEntries.json`. The DittoBase scope limits scraped refreshes; it does not
limit manual additions or updates.

## Permanent identity

A **source key** identifies the upstream record. Existing DittoBase keys keep
their historical format: a page slug for a base record and
`page-slug:background-slug` for a background. Manual keys use `manual:...`.

A catalogue **ID** is the permanent application-facing ID stored in each
Pokémon record. `idRegistry.json` maps:

```text
source key -> permanent catalogue ID
```

Existing mappings are immutable and registry records are never pruned. An
invalid historical ID causes validation to fail with an explicit-migration
message; the generator never silently cleans or replaces it.

## Export safety

Validation runs against the complete reconciled catalogue and blocks all
exports on failure. Each output file is staged beside its destination and
atomically replaced. Filesystem APIs do not provide one transaction spanning
all three files, so a machine or disk failure between replacements could still
leave a mixed output set. A future release could publish versioned directories
and atomically switch a manifest pointer.

## Catalogue policy

- `--all` refreshes the complete DittoBase sitemap scope.
- Pilot and family modes are safe scoped refreshes of the complete catalogue.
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
| `ditto_parser.py` | Extract structured data from the Next.js RSC payload in each page. |
| `normaliser.py` | Build IDs, apply corrections, expand background variants. |
| `reconciler.py` | Combine scraped, previous, and manual entries; apply retention and scope policy. |
| `validator.py` | Validate the full entry list before export. |
| `exporter.py` | Write output files; blocks export if validation failed. |
| `main.py` | CLI entry point (argparse). |
