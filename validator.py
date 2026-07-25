"""
validator.py – Validate a catalogue entry list before export.

Checks performed (from the spec):
  1. No duplicate IDs.
  2. No duplicate display names (catalogue-wide).
  2b. Display names have no leading/trailing whitespace, no double
      spaces, no empty parentheses, and at most one background suffix.
  2c. Display names are deterministic – re-running naming.build_display_name()
      on an entry's final attributes reproduces its stored displayName.
  3. Every required field is present and non-null.
  4. Optional fields use null (None), not missing keys.
  5. No inventory data.
  6. Shadow variants excluded.
  7. Mega / temporary forms excluded.
  8. IDs contain only lowercase letters, numbers, and underscores.

`validate_no_internal_leakage()` is a separate, second-pass check run by
exporter.py AFTER internal fields (e.g. `_isMega`) are stripped, to
guarantee none of them leaked into the final pokemon.json.
"""

from __future__ import annotations

import re
from typing import Any

import naming

REQUIRED_FIELDS = {
    "id",
    "displayName",
    "family",
    "species",
    "pokedexNumber",
    "status",
    "shinyAvailable",
    "spriteUrl",
    "backgroundUrl",
    "tags",
}

OPTIONAL_NULLABLE_FIELDS = {
    "form",
    "regionalForm",
    "costume",
    "battleForm",
    "background",
}

FORBIDDEN_FIELDS = {"quantity", "count", "stock", "inventory"}

VALID_ID_RE = re.compile(r"^[a-z0-9_]+$")


def validate_registry(id_registry: dict[str, str]) -> list[str]:
    """Validate immutable source-key to permanent-ID mappings."""
    errors: list[str] = []
    seen_ids: dict[str, str] = {}
    for source_key, entry_id in id_registry.items():
        if not isinstance(source_key, str) or not source_key:
            errors.append("Registry contains an empty or non-string source key.")
        if not isinstance(entry_id, str) or not VALID_ID_RE.match(entry_id):
            errors.append(
                f"Registry mapping '{source_key}' has invalid permanent ID "
                f"'{entry_id}'. Existing mappings are immutable; use an explicit "
                "ID migration instead of automatic cleaning."
            )
            continue
        if entry_id in seen_ids and seen_ids[entry_id] != source_key:
            errors.append(
                f"Registry ID '{entry_id}' is assigned to both "
                f"'{seen_ids[entry_id]}' and '{source_key}'."
            )
        else:
            seen_ids[entry_id] = source_key
    return errors


def validate_entries(
    entries: list[dict[str, Any]],
) -> tuple[bool, list[str], list[str]]:
    """
    Validate all catalogue entries.

    Returns
    -------
    (is_valid, errors, warnings)
      is_valid  – False if any error was found; warnings do not block export.
      errors    – List of blocking error messages.
      warnings  – List of non-blocking advisory messages.
    """
    errors: list[str] = []
    warnings: list[str] = []

    seen_ids: set[str] = set()
    seen_display_names: set[str] = set()

    for entry in entries:
        entry_id = entry.get("id", "<missing>")
        family_id = (entry.get("family") or {}).get("id", "unknown")
        label = f"[{entry_id}]"

        # -----------------------------------------------------------------
        # 1. Duplicate IDs
        # -----------------------------------------------------------------
        if entry_id in seen_ids:
            errors.append(f"{label} Duplicate ID.")
        else:
            seen_ids.add(entry_id)

        # -----------------------------------------------------------------
        # 2. Duplicate display names (catalogue-wide, not just per family)
        # -----------------------------------------------------------------
        display = entry.get("displayName", "")
        if display in seen_display_names:
            errors.append(f"{label} Duplicate displayName '{display}'.")
        else:
            seen_display_names.add(display)

        # -----------------------------------------------------------------
        # 2b. Display name formatting checks
        # -----------------------------------------------------------------
        if display != display.strip():
            errors.append(
                f"{label} displayName '{display}' has leading/trailing whitespace."
            )
        if "  " in display:
            errors.append(
                f"{label} displayName '{display}' contains a double space."
            )
        if "()" in display:
            errors.append(
                f"{label} displayName '{display}' contains empty parentheses."
            )
        if display.count("Background)") > 1:
            errors.append(
                f"{label} displayName '{display}' contains more than one "
                "background suffix."
            )

        # -----------------------------------------------------------------
        # 2c. Display name determinism – re-deriving the name from this
        # entry's final attributes via naming.build_display_name() must
        # reproduce the exact stored displayName. This also guarantees
        # buildDisplayName() is the only place display names come from.
        # -----------------------------------------------------------------
        try:
            recomputed = naming.build_display_name(entry)
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(
                f"{label} Could not recompute displayName for determinism "
                f"check: {exc}"
            )
        else:
            if recomputed != display:
                errors.append(
                    f"{label} displayName '{display}' is not deterministic: "
                    f"naming.build_display_name() produced '{recomputed}' "
                    "from this entry's final attributes."
                )

        # -----------------------------------------------------------------
        # 3. Required fields present and non-null
        # -----------------------------------------------------------------
        for field in REQUIRED_FIELDS:
            if field not in entry:
                errors.append(f"{label} Missing required field '{field}'.")
            elif entry[field] is None and field not in {"backgroundUrl", "shinyAvailable"}:
                # backgroundUrl and shinyAvailable may legitimately be None
                errors.append(
                    f"{label} Required field '{field}' is null "
                    "(should not be null)."
                )

        # -----------------------------------------------------------------
        # 4. Optional fields exist as keys (even if None)
        # -----------------------------------------------------------------
        for field in OPTIONAL_NULLABLE_FIELDS:
            if field not in entry:
                errors.append(
                    f"{label} Optional field '{field}' is missing entirely "
                    "(should be present as null if not applicable)."
                )

        # -----------------------------------------------------------------
        # 5. No inventory data
        # -----------------------------------------------------------------
        for bad in FORBIDDEN_FIELDS:
            if bad in entry:
                errors.append(
                    f"{label} Contains forbidden inventory field '{bad}'."
                )

        # -----------------------------------------------------------------
        # 6. Shadow variants excluded
        # -----------------------------------------------------------------
        # Shadow variants are excluded using DittoBase's explicit isShadow flag.
        # Do not warn merely because a legitimate Pokémon/form contains the word
        # "shadow" (e.g. Marshadow, Calyrex Shadow Rider).
        if entry.get("_isShadow"):
            warnings.append(
                f"{label} isShadow=True – verify this shadow variant should be excluded."
            )

        # -----------------------------------------------------------------
        # 7. Mega / temporary forms excluded
        # Use the _isMega internal flag (set by normaliser from DittoBase's
        # isMega field) so that location names like "Pokémon Center Mega Tokyo"
        # do not produce false positives.
        # -----------------------------------------------------------------
        if entry.get("_isMega"):
            errors.append(
                f"{label} isMega=True – Mega forms should be excluded per the spec."
            )

        # -----------------------------------------------------------------
        # 8. ID format
        # -----------------------------------------------------------------
        if entry_id != "<missing>" and not VALID_ID_RE.match(entry_id):
            errors.append(
                f"{label} ID '{entry_id}' contains invalid characters "
                "(only a-z, 0-9, _ allowed)."
            )

        # -----------------------------------------------------------------
        # Advisory: shinyAvailable = null
        # -----------------------------------------------------------------
        if entry.get("shinyAvailable") is None:
            warnings.append(
                f"{label} shinyAvailable is null (unknown). "
                "Verify against DittoBase before finalising."
            )

    is_valid = len(errors) == 0
    return is_valid, errors, warnings


def validate_no_internal_leakage(
    stripped_entries: list[dict[str, Any]],
) -> list[str]:
    """
    Second-pass check: given the entries as they will actually be written
    to pokemon.json (i.e. AFTER internal fields have been stripped),
    confirm no internal helper field (any key starting with "_") leaked
    through. This is a defensive check that fails closed if a future
    internal field is added to the normaliser but forgotten in the
    exporter's strip list.
    """
    errors: list[str] = []
    for entry in stripped_entries:
        leaked = sorted(k for k in entry if k.startswith("_"))
        if leaked:
            entry_id = entry.get("id", "<missing>")
            errors.append(
                f"[{entry_id}] Internal field(s) leaked into export: {leaked}."
            )
    return errors
