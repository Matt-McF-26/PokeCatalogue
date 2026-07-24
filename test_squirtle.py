#!/usr/bin/env python3
"""
test_squirtle.py – Ad-hoc generalisation test for the Squirtle family.

TEMPORARY test script. Writes to output/_squirtle_test/ so it never
touches the pilot output (output/pokemon.json, idRegistry.json,
validation-report.md for Bulbasaur/Cubone/Pikachu).

Uses a fresh, empty ID registry (not the pilot's idRegistry.json) since
this is an isolated generalisation test, not part of the pilot dataset.
"""

from __future__ import annotations

from pathlib import Path

import downloader
import exporter
import normaliser
import ditto_parser as pg_parser
import validator

TEST_OUTPUT_DIR = Path(__file__).parent / "output" / "_squirtle_test"


def main() -> None:
    family = "squirtle"
    id_registry: dict[str, str] = {}  # fresh registry, isolated from pilot
    generator_warnings: list[str] = []

    print(f"Fetching slug list for family: {family}")
    slugs = downloader.get_family_slugs(family, force=False)
    print(f"Found {len(slugs)} slug(s): {slugs}\n")

    all_entries: list[dict] = []

    for slug in slugs:
        print(f"Processing: {slug}")
        html = downloader.fetch_page(slug, force=False)

        try:
            parsed = pg_parser.parse_page(html, slug)
        except pg_parser.ParseError as exc:
            print(f"  PARSE ERROR: {exc}")
            generator_warnings.append(f"[{slug}] PARSE ERROR: {exc}")
            continue

        if parsed["isShadow"]:
            generator_warnings.append(f"[{slug}] Shadow variant detected – skipping.")
            print("  -> Skipping shadow variant.")
            continue

        if parsed["isMega"]:
            generator_warnings.append(f"[{slug}] Mega form detected – skipping.")
            print("  -> Skipping mega form.")
            continue

        entries = normaliser.normalise_page(parsed, id_registry, generator_warnings)
        bg_count = len(parsed["backgrounds"])
        print(
            f"  displayName: {parsed['displayName']!r}"
            f"  shiny={parsed['isShinyReleased']}"
            f"  backgrounds={bg_count}"
            f"  -> {len(entries)} entry/entries"
        )
        all_entries.extend(entries)

    print(f"\nSquirtle total: {len(all_entries)} entries")

    print("\nValidating...")
    is_valid, errors, val_warnings = validator.validate_entries(all_entries)

    if errors:
        print("Validation FAILED:")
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
            families=[family],
            output_dir=TEST_OUTPUT_DIR,
        )
    except RuntimeError as exc:
        print(f"\n{exc}")


if __name__ == "__main__":
    main()
