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


def load_id_registry() -> dict[str, str]:
    """Load the existing ID registry, or return an empty dict."""
    if ID_REGISTRY_PATH.exists():
        return json.loads(ID_REGISTRY_PATH.read_text(encoding="utf-8"))
    return {}



def generate_slugs(slugs: list[str], force: bool, label: str = "all") -> None:
    """Run the full pipeline for a direct list of DittoBase slugs."""
    id_registry = load_id_registry()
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

    print(f"\n{'='*60}")
    print("Validating catalogue…")
    print(f"{'='*60}")

    is_valid, errors, val_warnings = validator.validate_entries(all_entries)

    if errors:
        print("\nValidation FAILED:")
        for e in errors:
            print(f"  ERROR: {e}")
    else:
        print(f"Validation passed. {len(all_entries)} entries OK.")

    if val_warnings:
        print(f"\n{len(val_warnings)} validation warning(s):")
        for w in val_warnings:
            print(f"  WARNING: {w}")

    try:
        exporter.export(
            entries=all_entries,
            id_registry=id_registry,
            validation_errors=errors,
            validation_warnings=val_warnings,
            generator_warnings=generator_warnings,
            families=[label],
        )
    except RuntimeError as exc:
        print(f"\n{exc}", file=sys.stderr)
        sys.exit(1)


def generate(families: list[str], force: bool) -> None:
    """Run the full pipeline for the given families."""
    id_registry = load_id_registry()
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

    # ------------------------------------------------------------------
    # 4. Validate
    # ------------------------------------------------------------------
    print(f"\n{'='*60}")
    print("Validating catalogue…")
    print(f"{'='*60}")

    is_valid, errors, val_warnings = validator.validate_entries(all_entries)

    if errors:
        print("\nValidation FAILED:")
        for e in errors:
            print(f"  ERROR: {e}")
    else:
        print(f"Validation passed. {len(all_entries)} entries OK.")

    if val_warnings:
        print(f"\n{len(val_warnings)} validation warning(s):")
        for w in val_warnings:
            print(f"  WARNING: {w}")

    # ------------------------------------------------------------------
    # 5. Export (blocked if validation failed)
    # ------------------------------------------------------------------
    try:
        exporter.export(
            entries=all_entries,
            id_registry=id_registry,
            validation_errors=errors,
            validation_warnings=val_warnings,
            generator_warnings=generator_warnings,
            families=families,
        )
    except RuntimeError as exc:
        print(f"\n{exc}", file=sys.stderr)
        sys.exit(1)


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

    args = ap.parse_args()

    force = args.no_cache

    if args.all:
        slugs = downloader.get_all_pokedex_slugs(force=force)
        generate_slugs(slugs, force, label="all")
    else:
        if args.pilot:
            families = PILOT_FAMILIES
        elif args.generation == 1:
            families = GEN1_SPECIES
        elif args.family:
            families = [args.family]
        else:
            ap.error("Please provide --pilot, --family, --generation 1, or --all.")

        generate(families, force)


if __name__ == "__main__":
    main()
