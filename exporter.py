"""
exporter.py – Write pokemon.json, idRegistry.json, and validation-report.md.

If validation failed this module raises RuntimeError and writes NO output
files, as required by the spec: "Do not produce a successful pokemon.json
if validation fails."
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import validator

OUTPUT_DIR = Path(__file__).parent / "output"

DATABASE_VERSION = "pilot-0.1"
GENERATOR_VERSION = "0.1"
SOURCE = "DittoBase"

# Internal fields used during processing; must not appear in the output.
_INTERNAL_FIELDS = {
    "_source_slug",
    "_source_key",
    "_source_type",
    "_isMega",
    "_correctionApplied",
}


def _strip_internal(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k not in _INTERNAL_FIELDS}


def export(
    entries: list[dict[str, Any]],
    id_registry: dict[str, str],
    validation_errors: list[str],
    validation_warnings: list[str],
    generator_warnings: list[str],
    families: list[str],
    output_dir: Path | None = None,
    write_catalogue: bool = True,
    change_summary: Any | None = None,
) -> None:
    """
    Write all output files.

    Raises RuntimeError if validation_errors is non-empty (blocks export).
    """
    if validation_errors:
        raise RuntimeError(
            "Validation failed – output files NOT written.\n\n"
            + "\n".join(f"  {e}" for e in validation_errors)
        )

    out = output_dir or OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    if write_catalogue:
        _write_pokemon_json(entries, families, out)
        _write_id_registry(id_registry, out)
    _write_validation_report(
        entries,
        families,
        validation_errors,
        validation_warnings,
        generator_warnings,
        out,
        change_summary,
    )

    print(f"\nOutput written to: {out.resolve()}")
    if write_catalogue:
        print(f"  pokemon.json       ({len(entries)} entries)")
        print(f"  idRegistry.json    ({len(id_registry)} IDs)")
    else:
        print("  No catalogue changes detected.")
    print(f"  validation-report.md")


def _write_pokemon_json(
    entries: list[dict[str, Any]],
    families: list[str],
    out: Path,
) -> None:
    stripped = [_strip_internal(e) for e in entries]

    # Defensive second-pass check: confirm no internal helper field leaked
    # through, even if a future internal field is added to the normaliser
    # but forgotten in _INTERNAL_FIELDS above.
    leak_errors = validator.validate_no_internal_leakage(stripped)
    if leak_errors:
        raise RuntimeError(
            "Internal field leakage detected – output files NOT written.\n\n"
            + "\n".join(f"  {e}" for e in leak_errors)
        )

    payload = {
        "metadata": {
            "databaseVersion": DATABASE_VERSION,
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "source": SOURCE,
            "generatorVersion": GENERATOR_VERSION,
            "families": sorted(families),
        },
        "pokemon": stripped,
    }
    _atomic_write_json(out / "pokemon.json", payload)


def _write_id_registry(id_registry: dict[str, str], out: Path) -> None:
    """
    idRegistry.json maps stable source keys to permanent catalogue IDs.
    """
    _atomic_write_json(out / "idRegistry.json", id_registry, sort_keys=True)


def _atomic_write_json(path: Path, payload: Any, sort_keys: bool = False) -> None:
    text = json.dumps(
        payload, indent=2, ensure_ascii=False, sort_keys=sort_keys
    )
    _atomic_write_text(path, text)


def _atomic_write_text(path: Path, text: str) -> None:
    """Stage a file beside its destination and atomically replace that file."""
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _write_validation_report(
    entries: list[dict[str, Any]],
    families: list[str],
    validation_errors: list[str],
    validation_warnings: list[str],
    generator_warnings: list[str],
    out: Path,
    change_summary: Any | None = None,
) -> None:
    lines: list[str] = [
        "# Catalogue Validation Report",
        f"\nGenerated: {datetime.now(timezone.utc).isoformat()}",
        f"Families: {', '.join(sorted(families))}",
        f"Total entries: {len(entries)}",
        "",
    ]

    if change_summary is not None:
        lines += [
            "## Reconciliation Summary",
            "",
            f"- Previous catalogue entries: {change_summary.previous_catalogue_entries}",
            f"- Scraped entries: {change_summary.scraped_entries}",
            f"- Manual entries: {change_summary.manual_entries}",
            f"- Added: {len(change_summary.added)}",
            f"- Updated: {len(change_summary.updated)}",
            f"- Unchanged: {len(change_summary.unchanged)}",
            f"- Retained missing: {len(change_summary.retained_missing)}",
            f"- Scoped preserved: {len(change_summary.scoped_preserved)}",
            f"- Duplicate conflicts: {len(change_summary.duplicate_conflicts)}",
            f"- Validation failures: {change_summary.validation_failures}",
            f"- Final catalogue size: {change_summary.final_catalogue_size}",
            "",
        ]
        for heading, values in (
            ("Added entries", change_summary.added),
            ("Updated entries", change_summary.updated),
            ("Retained-missing entries", change_summary.retained_missing),
        ):
            if values:
                lines += [f"### {heading}", ""]
                lines.extend(f"- `{value}`" for value in values)
                lines.append("")

    # ------------------------------------------------------------------
    # Per-family counts and entry lists
    # ------------------------------------------------------------------
    for family in sorted(families):
        family_entries = [e for e in entries if e.get("family", {}).get("id") == family]
        family_name = family_entries[0]["family"]["name"] if family_entries else family.capitalize()
        lines += [
            f"---",
            f"## {family_name} ({len(family_entries)} entries)",
            "",
        ]
        for e in family_entries:
            lines.append(f"- `{e['id']}` — {e['displayName']}")
        lines.append("")

    # ------------------------------------------------------------------
    # Shiny availability breakdown
    # ------------------------------------------------------------------
    lines += ["---", "## Shiny Availability", ""]

    shiny_false = [e for e in entries if e.get("shinyAvailable") is False]
    shiny_null = [e for e in entries if e.get("shinyAvailable") is None]
    shiny_true = [e for e in entries if e.get("shinyAvailable") is True]

    lines += [
        f"- shinyAvailable=true: {len(shiny_true)} entries",
        f"- shinyAvailable=false: {len(shiny_false)} entries",
        f"- shinyAvailable=null: {len(shiny_null)} entries",
        "",
    ]

    if shiny_false:
        lines.append("### Entries where shinyAvailable = false")
        lines.append("")
        for e in shiny_false:
            lines.append(f"- `{e['id']}` — {e['displayName']}")
        lines.append("")

    if shiny_null:
        lines.append("### Entries where shinyAvailable = null (unknown)")
        lines.append("")
        for e in shiny_null:
            lines.append(f"- `{e['id']}` — {e['displayName']}")
        lines.append("")

    # ------------------------------------------------------------------
    # Background breakdown
    # ------------------------------------------------------------------
    lines += ["---", "## Background Entries", ""]
    bg_entries = [e for e in entries if e.get("background") is not None]
    lines.append(f"Total entries with backgrounds: {len(bg_entries)}")
    lines.append("")

    if bg_entries:
        for e in bg_entries:
            lines.append(
                f"- `{e['id']}` — {e['displayName']}"
            )
        lines.append("")

    # ------------------------------------------------------------------
    # Costume + background combinations
    # ------------------------------------------------------------------
    costume_bg = [
        e for e in entries
        if e.get("costume") is not None and e.get("background") is not None
    ]
    lines += ["---", "## Costume + Background Combinations", ""]
    lines.append(f"Total: {len(costume_bg)}")
    lines.append("")
    for e in costume_bg:
        lines.append(f"- `{e['id']}` — {e['displayName']}")
    lines.append("")

    # ------------------------------------------------------------------
    # Battle forms
    # ------------------------------------------------------------------
    dynamax_entries = [e for e in entries if e.get("battleForm") == "Dynamax"]
    gigantamax_entries = [e for e in entries if e.get("battleForm") == "Gigantamax"]

    lines += ["---", "## Battle Forms", ""]
    lines.append(f"### Dynamax entries ({len(dynamax_entries)})")
    lines.append("")
    for e in dynamax_entries:
        lines.append(f"- `{e['id']}` — {e['displayName']}")
    lines.append("")

    lines.append(f"### Gigantamax entries ({len(gigantamax_entries)})")
    lines.append("")
    for e in gigantamax_entries:
        lines.append(f"- `{e['id']}` — {e['displayName']}")
    lines.append("")

    # ------------------------------------------------------------------
    # Specific data quality checks
    # ------------------------------------------------------------------
    lines += ["---", "## Data Quality Checks", ""]

    # Cubone: should have standard + Cempasúchil Crown
    cubone_names = {e["displayName"] for e in entries if e.get("family", {}).get("id") == "cubone"}
    cubone_base = any("Cempasúchil" in n or "Cempasuchil" in n for n in cubone_names)
    lines.append(f"- Cubone Cempasúchil Crown present: {'✓' if cubone_base else '✗ MISSING'}")

    # Baseball Shirt Pikachu NPB backgrounds
    npb_backgrounds = [
        e for e in entries
        if "Baseball Shirt" in e.get("displayName", "") and e.get("background")
    ]
    npb_titles = {e["background"] for e in npb_backgrounds}
    expected_npb = {
        "NPB Saitama Seibu Lions 2026",
        "NPB Softbank Hawks 2026",
        "NPB Hiroshima Carp 2026",
        "NPB Hanshin Tigers 2026",
        "NPB Rakuten Eagles 2026",
        "NPB Yomiuri Giants 2026",
        "NPB Chunichi Dragons 2026",
        "NPB Hokkaido Nippon Ham Fighters 2026",
        "NPB Yokohama DeNA BayStars 2026",
        "NPB Chiba Lotte Marines 2026",
        "NPB ORIX Buffaloes 2026",
    }
    missing_npb = expected_npb - npb_titles
    lines.append(
        f"- Baseball Shirt Pikachu NPB backgrounds: "
        f"{len(npb_titles)}/11 found"
    )
    if missing_npb:
        for m in sorted(missing_npb):
            lines.append(f"  - MISSING: {m}")

    # Poké Lid backgrounds on standard Pikachu
    pikachu_std_bgs = {
        e["background"]
        for e in entries
        if e.get("_source_slug") == "pikachu" and e.get("background")
    }
    expected_pokelid = {
        "Poké Lid Tokushima",
        "Poké Lid Ehime",
        "Poké Lid Kagawa",
        "Poké Lid Kochi",
        "Poké Lid Okayama",
        "Poké Lid Shimane",
    }
    # Normalise for accent variations
    pikachu_bgs_lower = {b.lower() for b in pikachu_std_bgs}
    for lid in sorted(expected_pokelid):
        found = lid.lower() in pikachu_bgs_lower
        lines.append(f"- Standard Pikachu {lid}: {'✓' if found else '✗ NOT FOUND'}")

    lines.append("")

    # ------------------------------------------------------------------
    # Display Name Validation
    # ------------------------------------------------------------------
    dup_display_count = sum(
        1 for e in validation_errors if "Duplicate displayName" in e
    )
    dup_id_count = sum(1 for e in validation_errors if "Duplicate ID" in e)
    corrected_entries = [e for e in entries if e.get("_correctionApplied")]
    parsing_warnings = [
        w for w in generator_warnings if "PARSE" in w.upper()
    ]

    lines += ["---", "## Display Name Validation", ""]
    lines.append(f"- Duplicate display names found: {dup_display_count}")
    lines.append(f"- Duplicate IDs found: {dup_id_count}")
    lines.append(
        f"- Entries corrected by manual correction rules: {len(corrected_entries)}"
    )
    if corrected_entries:
        for e in corrected_entries:
            lines.append(
                f"  - `{e['id']}` — {e['displayName']} ({e['_correctionApplied']})"
            )
    lines.append(
        f"- Entries whose display name changed because of correction rules: "
        f"{len(corrected_entries)}"
    )
    if corrected_entries:
        lines.append(
            "  (same list as above — the only correction rule so far, GO Fest "
            "2025 Dark Skies, changes battleForm, which changes the generated "
            "display name)"
        )
    lines.append(f"- Parsing warnings: {len(parsing_warnings)}")
    if parsing_warnings:
        for w in parsing_warnings:
            lines.append(f"  - {w}")
    lines.append("- Assumptions made:")
    lines.append(
        "  - Display name word order: the naming spec's numbered list "
        "(\"1. Battle Form, 2. Regional Form, 3. Species, 4. Costume, 5. "
        "Background\") would place Species before Costume if read as a "
        "literal concatenation order, which contradicts its own worked "
        "examples (e.g. \"Santa Hat Pikachu\", not \"Pikachu Santa Hat\"). "
        "This generator follows the worked examples: all modifiers (battle "
        "form, regional form, costume) are prefixed before the species "
        "name, and background is always a trailing \"(X Background)\" "
        "suffix. See naming.py for details."
    )
    lines.append("")

    # ------------------------------------------------------------------
    # Warnings
    # ------------------------------------------------------------------
    all_warnings = list(generator_warnings) + list(validation_warnings)
    lines += ["---", "## Warnings and Assumptions", ""]
    if all_warnings:
        for w in all_warnings:
            lines.append(f"- {w}")
    else:
        lines.append("None.")
    lines.append("")

    _atomic_write_text(out / "validation-report.md", "\n".join(lines))
