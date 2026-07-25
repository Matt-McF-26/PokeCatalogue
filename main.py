#!/usr/bin/env python3
"""
main.py – CLI entry point for the Pokémon GO catalogue generator.

Usage
-----
  # Generate all three pilot families
  python main.py --pilot

  # Generate a single species/family
  python main.py --family pikachu
  python main.py --family bulbasaur
  python main.py --family cubone

  # Generate all Generation I species
  python main.py --generation 1

  # Generate all Pokémon GO Pokédex slugs from DittoBase sitemap
  python main.py --all

  # Force re-download (bypass cache)
  python main.py --pilot --no-cache

  # Force re-download for a single family
  python main.py --family pikachu --no-cache

The tool stops and explains the failure if any page cannot be parsed
reliably. It will NOT write pokemon.json if validation fails.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import downloader
import exporter
import normaliser
import ditto_parser as pg_parser
import validator
import reconciler

PILOT_FAMILIES = ["bulbasaur", "cubone", "pikachu"]

GEN1_SPECIES = [
    "bulbasaur", "ivysaur", "venusaur",
    "charmander", "charmeleon", "charizard",
    "squirtle", "wartortle", "blastoise",
    "caterpie", "metapod", "butterfree",
    "weedle", "kakuna", "beedrill",
    "pidgey", "pidgeotto", "pidgeot",
    "rattata", "raticate",
    "spearow", "fearow",
    "ekans", "arbok",
    "pikachu", "raichu",
    "sandshrew", "sandslash",
    "nidoran-f", "nidorina", "nidoqueen",
    "nidoran-m", "nidorino", "nidoking",
    "clefairy", "clefable",
    "vulpix", "ninetales",
    "jigglypuff", "wigglytuff",
    "zubat", "golbat",
    "oddish", "gloom", "vileplume",
    "paras", "parasect",
    "venonat", "venomoth",
    "diglett", "dugtrio",
    "meowth", "persian",
    "psyduck", "golduck",
    "mankey", "primeape",
    "growlithe", "arcanine",
    "poliwag", "poliwhirl", "poliwrath",
    "abra", "kadabra", "alakazam",
    "machop", "machoke", "machamp",
    "bellsprout", "weepinbell", "victreebel",
    "tentacool", "tentacruel",
    "geodude", "graveler", "golem",
    "ponyta", "rapidash",
    "slowpoke", "slowbro",
    "magnemite", "magneton",
    "farfetchd",
    "doduo", "dodrio",
    "seel", "dewgong",
    "grimer", "muk",
    "shellder", "cloyster",
    "gastly", "haunter", "gengar",
    "onix",
    "drowzee", "hypno",
    "krabby", "kingler",
    "voltorb", "electrode",
    "exeggcute", "exeggutor",
    "cubone", "marowak",
    "hitmonlee", "hitmonchan",
    "lickitung",
    "koffing", "weezing",
    "rhyhorn", "rhydon",
    "chansey",
    "tangela",
    "kangaskhan",
    "horsea", "seadra",
    "goldeen", "seaking",
    "staryu", "starmie",
    "mr-mime",
    "scyther",
    "jynx",
    "electabuzz",
    "magmar",
    "pinsir",
    "tauros",
    "magikarp", "gyarados",
    "lapras",
    "ditto",
    "eevee", "vaporeon", "jolteon", "flareon",
    "porygon",
    "omanyte", "omastar",
    "kabuto", "kabutops",
    "aerodactyl",
    "snorlax",
    "articuno", "zapdos", "moltres",
    "dratini", "dragonair", "dragonite",
    "mewtwo",
    "mew",
]


ID_REGISTRY_PATH = Path(__file__).parent / "output" / "idRegistry.json"
MANUAL_ENTRIES_PATH = Path(__file__).parent / "manualEntries.json"


def load_id_registry(path: Path = ID_REGISTRY_PATH) -> dict[str, str]:
    """Load the existing ID registry, or return an empty dict."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _print_change_summary(summary: reconciler.ChangeSummary) -> None:
    print("\nReconciliation summary:")
    for label, value in (
        ("Previous catalogue entries", summary.previous_catalogue_entries),
        ("Scraped entries", summary.scraped_entries),
        ("Manual entries", summary.manual_entries),
        ("Added", len(summary.added)),
        ("Updated", len(summary.updated)),
        ("Unchanged", len(summary.unchanged)),
        ("Retained missing", len(summary.retained_missing)),
        ("Scoped preserved", len(summary.scoped_preserved)),
        ("Duplicate conflicts", len(summary.duplicate_conflicts)),
        ("Validation failures", summary.validation_failures),
        ("Final catalogue size", summary.final_catalogue_size),
    ):
        print(f"  {label}: {value}")
    for label, values in (
        ("Added", summary.added),
        ("Updated", summary.updated),
        ("Retained missing", summary.retained_missing),
    ):
        if values:
            print(f"  {label} entries: {', '.join(values)}")


def _reconcile_validate_export(
    scraped_entries: list[dict],
    id_registry: dict[str, str],
    registry_before: dict[str, str],
    scope: reconciler.RunScope,
    families: list[str],
    generator_warnings: list[str],
    output_dir: Path,
    manual_entries_path: Path,
) -> None:
    previous, load_errors = reconciler.load_previous_catalogue(
        output_dir / "pokemon.json",
        require_existing=not scope.full,
    )
    previous_identity_errors = reconciler.validate_previous_registry_mappings(
        previous, id_registry
    )
    manual_entries, manual_errors = reconciler.load_manual_entries(
        manual_entries_path, id_registry
    )
    result = reconciler.reconcile(
        scraped_entries, previous, manual_entries, id_registry, scope
    )
    _, validation_errors, validation_warnings = validator.validate_entries(
        result.entries
    )
    errors = list(
        dict.fromkeys(
            load_errors
            + previous_identity_errors
            + manual_errors
            + result.errors
            + validator.validate_registry(id_registry)
            + validation_errors
        )
    )
    result.summary.validation_failures = len(errors)
    _print_change_summary(result.summary)

    if errors:
        print("\nValidation FAILED:")
        for error in errors:
            print(f"  ERROR: {error}")
    else:
        print(f"\nValidation passed. {len(result.entries)} entries OK.")
    if validation_warnings:
        print(f"\n{len(validation_warnings)} validation warning(s):")
        for warning in validation_warnings:
            print(f"  WARNING: {warning}")

    changed = (
        reconciler.meaningful_catalogue_changed(previous, result.entries)
        or registry_before != id_registry
    )
    catalogue_families = sorted(
        {
            entry.get("family", {}).get("id")
            for entry in result.entries
            if isinstance(entry.get("family"), dict)
            and isinstance(entry.get("family", {}).get("id"), str)
        }
    )
    try:
        exporter.export(
            entries=result.entries,
            id_registry=id_registry,
            validation_errors=errors,
            validation_warnings=validation_warnings,
            generator_warnings=generator_warnings,
            families=catalogue_families,
            output_dir=output_dir,
            write_catalogue=changed,
            change_summary=result.summary,
        )
    except RuntimeError as exc:
        print(f"\n{exc}", file=sys.stderr)
        raise SystemExit(1) from exc



def generate_slugs(
    slugs: list[str],
    force: bool,
    label: str = "all",
    output_dir: Path | None = None,
    manual_entries_path: Path = MANUAL_ENTRIES_PATH,
) -> None:
    """Run the full pipeline for a direct list of DittoBase slugs."""
    out = output_dir or exporter.OUTPUT_DIR
    id_registry = load_id_registry(out / "idRegistry.json")
    registry_before = dict(id_registry)
    all_entries: list[dict] = []
    generator_warnings: list[str] = []

    print(f"\n{'='*60}")
    print(f"Processing direct slug list: {label.upper()}")
    print(f"{'='*60}")
    print(f"Found {len(slugs)} slug(s).")

    for slug in slugs:
        print(f"\n  Processing: {slug}")
        html = downloader.fetch_page(slug, force=force)

        try:
            parsed = pg_parser.parse_page(html, slug)
        except pg_parser.ParseError as exc:
            print(f"\n  ERROR: {exc}", file=sys.stderr)
            print(
                "\n  Stopping. Fix the parse failure before continuing.\n"
                "  If the DittoBase page structure has changed, update ditto_parser.py.",
                file=sys.stderr,
            )
            sys.exit(1)

        if parsed["isShadow"]:
            generator_warnings.append(f"[{slug}] Shadow variant detected – skipping.")
            print("    → Skipping shadow variant.")
            continue

        if parsed["isMega"]:
            generator_warnings.append(f"[{slug}] Mega form detected – skipping.")
            print("    → Skipping mega form.")
            continue

        entries = normaliser.normalise_page(parsed, id_registry, generator_warnings)
        bg_count = len(parsed["backgrounds"])
        print(
            f"    displayName: {parsed['displayName']!r}"
            f"  shiny={parsed['isShinyReleased']}"
            f"  backgrounds={bg_count}"
            f"  → {len(entries)} entry/entries"
        )
        all_entries.extend(entries)

    print(f"\n  → Direct slug total: {len(all_entries)} entries")

    _reconcile_validate_export(
        all_entries,
        id_registry,
        registry_before,
        reconciler.RunScope(full=(label == "all"), roots=tuple(slugs)),
        [label],
        generator_warnings,
        out,
        manual_entries_path,
    )


def generate(
    families: list[str],
    force: bool,
    output_dir: Path | None = None,
    manual_entries_path: Path = MANUAL_ENTRIES_PATH,
) -> None:
    """Run the full pipeline for the given families."""
    out = output_dir or exporter.OUTPUT_DIR
    id_registry = load_id_registry(out / "idRegistry.json")
    registry_before = dict(id_registry)
    all_entries: list[dict] = []
    generator_warnings: list[str] = []

    for family in families:
        print(f"\n{'='*60}")
        print(f"Processing family: {family.upper()}")
        print(f"{'='*60}")

        # ------------------------------------------------------------------
        # 1. Discover slugs from sitemap
        # ------------------------------------------------------------------
        print("Fetching slug list from sitemap…")
        slugs = downloader.get_family_slugs(family, force=force)
        print(f"Found {len(slugs)} slug(s): {slugs}")

        # ------------------------------------------------------------------
        # 2. Fetch + parse each page
        # ------------------------------------------------------------------
        family_entries: list[dict] = []

        for slug in slugs:
            print(f"\n  Processing: {slug}")
            html = downloader.fetch_page(slug, force=force)

            try:
                parsed = pg_parser.parse_page(html, slug)
            except pg_parser.ParseError as exc:
                print(f"\n  ERROR: {exc}", file=sys.stderr)
                print(
                    "\n  Stopping. Fix the parse failure before continuing.\n"
                    "  If the DittoBase page structure has changed, update parser.py.",
                    file=sys.stderr,
                )
                sys.exit(1)

            # Advisory: note any pages where key data is unexpected
            if parsed["isShadow"]:
                generator_warnings.append(
                    f"[{slug}] Shadow variant detected – skipping."
                )
                print(f"    → Skipping shadow variant.")
                continue

            if parsed["isMega"]:
                generator_warnings.append(
                    f"[{slug}] Mega form detected – skipping."
                )
                print(f"    → Skipping mega form.")
                continue

            # Note missing saree pikachu (not in DittoBase sitemap)
            if family == "pikachu" and "saree" in slug:
                generator_warnings.append(
                    "[pikachu-saree] Saree Pikachu is not listed in the "
                    "DittoBase sitemap. No entry generated."
                )

            # ------------------------------------------------------------------
            # 3. Normalise into catalogue entries
            # ------------------------------------------------------------------
            entries = normaliser.normalise_page(
                parsed, id_registry, generator_warnings
            )

            bg_count = len(parsed["backgrounds"])
            print(
                f"    displayName: {parsed['displayName']!r}"
                f"  shiny={parsed['isShinyReleased']}"
                f"  backgrounds={bg_count}"
                f"  → {len(entries)} entry/entries"
            )

            family_entries.extend(entries)

        all_entries.extend(family_entries)
        print(f"\n  → {family.capitalize()} total: {len(family_entries)} entries")

    # Check if pikachu-saree is missing
    processed_slugs: set[str] = {e.get("_source_slug", "") for e in all_entries}
    if "pikachu" in families and "pikachu-saree" not in processed_slugs:
        generator_warnings.append(
            "pikachu-saree: 'Saree Pikachu' does not appear in the DittoBase "
            "sitemap – no entry generated. If this Pokémon is added to "
            "DittoBase in future, re-run the generator to pick it up."
        )

    _reconcile_validate_export(
        all_entries,
        id_registry,
        registry_before,
        reconciler.RunScope(full=False, roots=tuple(families)),
        families,
        generator_warnings,
        out,
        manual_entries_path,
    )


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Generate a Pokémon GO catalogue from DittoBase.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--pilot",
        action="store_true",
        help="Generate all three pilot families (bulbasaur, cubone, pikachu).",
    )
    group.add_argument(
        "--family",
        metavar="FAMILY",
        help="Generate a single species/family by DittoBase slug.",
    )
    group.add_argument(
        "--generation",
        type=int,
        choices=[1],
        help="Generate a full generation by number.",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Generate all Pokémon GO Pokédex slugs found in the DittoBase sitemap.",
    )

    ap.add_argument(
        "--no-cache",
        action="store_true",
        help="Force re-download from DittoBase (bypass local cache).",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=exporter.OUTPUT_DIR,
        help="Output directory (useful for isolated test runs).",
    )
    ap.add_argument(
        "--manual-entries",
        type=Path,
        default=MANUAL_ENTRIES_PATH,
        help="Path to the version-controlled manual entries JSON file.",
    )

    args = ap.parse_args()

    force = args.no_cache

    if args.all:
        slugs = downloader.get_all_pokedex_slugs(force=force)
        generate_slugs(
            slugs,
            force,
            label="all",
            output_dir=args.output_dir,
            manual_entries_path=args.manual_entries,
        )
    else:
        if args.pilot:
            families = PILOT_FAMILIES
        elif args.generation == 1:
            families = GEN1_SPECIES
        elif args.family:
            families = [args.family]
        else:
            ap.error("Please provide --pilot, --family, --generation 1, or --all.")

        generate(
            families,
            force,
            output_dir=args.output_dir,
            manual_entries_path=args.manual_entries,
        )


if __name__ == "__main__":
    main()
