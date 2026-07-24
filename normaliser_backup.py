"""
normaliser.py – Map parsed DittoBase data to the pokemon.json schema.

Responsibilities
----------------
1. Clean and generate stable, human-readable IDs.
2. Resolve ID collisions using idRegistry.json (existing IDs win).
3. Apply post-parse corrections (e.g. GO Fest 2025 Dark Skies rule).
4. Expand each parsed page into one or more catalogue entries:
   - The base variant itself (always one entry).
   - One additional entry per background listed on the page.

ID format
---------
  <species>_<costume?>_<battleForm?>_<background?>_background?
  Everything lowercase, underscores only, no apostrophes or accents.

Examples from the spec:
  Pikachu                              → pikachu
  Santa Hat Pikachu                    → pikachu_santa_hat
  Santa Hat Pikachu (Osaka Background) → pikachu_santa_hat_osaka_background
  Dynamax Pikachu                      → pikachu_dynamax
  Gigantamax Pikachu                   → pikachu_gigantamax
  Cempasúchil Crown Cubone             → cubone_cempasuchil_crown
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import naming


# ---------------------------------------------------------------------------
# Correction rules
# ---------------------------------------------------------------------------

DARK_SKIES_MARKER = "dark skies"  # case-insensitive match


def _is_dark_skies(background_title: str) -> bool:
    return DARK_SKIES_MARKER in background_title.lower()


# ---------------------------------------------------------------------------
# ID generation helpers
# ---------------------------------------------------------------------------

def clean_id_token(text: str) -> str:
    """
    Convert a free-form string to a safe ID fragment.

    Steps:
      1. NFKD-decompose to split base letters from combining accents.
      2. Drop non-ASCII characters (accents, etc.).
      3. Lowercase.
      4. Replace any run of non-alphanumeric chars with a single underscore.
      5. Strip leading/trailing underscores.
    """
    # Strip accents via NFKD decomposition
    normalised = unicodedata.normalize("NFKD", text)
    ascii_only = normalised.encode("ascii", errors="ignore").decode("ascii")
    lowered = ascii_only.lower()
    # Replace runs of non-alphanumeric with underscore
    slugged = re.sub(r"[^a-z0-9]+", "_", lowered)
    return slugged.strip("_")


def _extract_costume_title(display_name: str, species_name: str) -> str | None:
    """
    Derive the human-readable costume title by removing the species name
    from the ORIGINAL DittoBase display name (page title).

    This is a source-extraction step (turning raw page data into the
    "costume" attribute), not display-name assembly. The resulting
    title is shared by both:
      - ID generation, via `_costume_id_fragment()` below.
      - The `costume` attribute consumed by naming.build_display_name().

    E.g. "Santa Hat Pikachu" + "Pikachu" → "Santa Hat"
         "Cempasúchil Crown Cubone" + "Cubone" → "Cempasúchil Crown"
    """
    cleaned = re.sub(
        re.escape(species_name), "", display_name, flags=re.IGNORECASE
    ).strip()
    return cleaned or None


def _costume_id_fragment(costume_title: str | None) -> str | None:
    """Convert a costume title (e.g. "Santa Hat") to its ID fragment ("santa_hat")."""
    if not costume_title:
        return None
    return clean_id_token(costume_title) or None


def _display_token(text: str | None) -> str | None:
    """
    Convert source tokens like "paldean" or "combat-breed" into display text.
    """
    if not text:
        return None
    cleaned = re.sub(r"[-_]+", " ", str(text)).strip()
    return cleaned.title() if cleaned else None


def _regional_id_fragment(regional_form: str | None) -> str | None:
    """Convert regional form text to a safe ID fragment."""
    if not regional_form:
        return None
    return clean_id_token(regional_form) or None


# DittoBase currently distinguishes Paldean Tauros breeds using numeric slugs.
# The displayed title for all three can be "Paldean Tauros", so we map the
# source slug to a form/breed to keep display names unique and useful.
SPECIAL_FORM_BY_SLUG: dict[str, str] = {
    "tauros-paldean": "Combat Breed",
    "tauros-paldean-2": "Blaze Breed",
    "tauros-paldean-3": "Aqua Breed",
}


def _extract_form_title(parsed: dict[str, Any]) -> str | None:
    """
    Extract a display-affecting form where DittoBase encodes it in the slug.

    This is intentionally conservative. It currently handles known cases where
    DittoBase uses the same display name for distinct tradeable variants.
    """
    slug = parsed["slug"]
    if slug in SPECIAL_FORM_BY_SLUG:
        return SPECIAL_FORM_BY_SLUG[slug]
    return None


def _build_base_id(parsed: dict[str, Any]) -> str:
    """
    Build the ID for the base variant (no background).

    Logic:
      - Start with the species slug (already lowercase ASCII).
      - If isDynamax → append "dynamax".
      - If isGigantamax → append "gigantamax".
      - If isCostume → append the costume fragment.
      - Combine with underscores.
    """
    species = clean_id_token(parsed["speciesSlug"])  # e.g. "mr-mime" -> "mr_mime"
    parts = [species]

    if parsed["isGigantamax"]:
        parts.append("gigantamax")
    elif parsed["isDynamax"]:
        parts.append("dynamax")
    elif parsed["isCostume"]:
        costume_title = _extract_costume_title(
            parsed["displayName"], parsed["speciesName"]
        )
        fragment = _costume_id_fragment(costume_title)
        if fragment:
            parts.append(fragment)
    elif parsed["regionalForm"]:
        regional_fragment = _regional_id_fragment(parsed["regionalForm"])
        if regional_fragment:
            parts.append(regional_fragment)

    form_title = _extract_form_title(parsed)
    form_fragment = clean_id_token(form_title) if form_title else None
    if form_fragment and form_fragment not in parts:
        parts.append(form_fragment)

    return "_".join(parts)


def _build_background_id(base_id: str, background_title: str) -> str:
    """
    Build the ID for a background variant.

    E.g. base_id="pikachu_santa_hat", background_title="Osaka" →
         "pikachu_santa_hat_osaka_background"
    """
    bg_fragment = clean_id_token(background_title)
    return f"{base_id}_{bg_fragment}_background"


def assign_id(
    source_key: str,
    candidate: str,
    id_registry: dict[str, str],
) -> str:
    """
    Assign a stable ID for the given source_key → candidate pair.

    source_key is a fingerprint derived from immutable attributes
    (DittoBase slug + optional background slug). It never changes even
    if a display name is later corrected.

    Registry layout: {source_key: allocated_id}

    Lookup rules:
    1. If source_key already in registry → return the stored ID (stable).
    2. Otherwise allocate candidate, disambiguating with _2, _3 … if
       another source_key already holds that ID.
    3. Persist the source_key → allocated_id mapping.
    """
    candidate = clean_id_token(candidate)

    # Existing stable ID for this source key.
    # If an early registry stored a now-invalid ID containing hyphens, migrate it
    # to the cleaned candidate so validation can pass. This only affects IDs that
    # were never valid under the schema.
    if source_key in id_registry:
        existing = id_registry[source_key]
        cleaned_existing = clean_id_token(existing)
        if existing != cleaned_existing:
            id_registry[source_key] = candidate
            return candidate
        return existing

    # Check if candidate ID is already allocated to a *different* source key
    allocated_ids = {clean_id_token(v) for v in id_registry.values()}
    base = candidate
    n = 2
    while candidate in allocated_ids:
        candidate = f"{base}_{n}"
        n += 1

    id_registry[source_key] = candidate
    return candidate


# ---------------------------------------------------------------------------
# Tag derivation
# ---------------------------------------------------------------------------

def _derive_tags(
    is_costume: bool,
    battle_form: str | None,
    has_background: bool,
    is_regional: bool,
) -> list[str]:
    tags: list[str] = []
    if is_costume:
        tags.append("Costume")
    if battle_form == "Dynamax":
        tags.append("Dynamax")
    elif battle_form == "Gigantamax":
        tags.append("Gigantamax")
    if has_background:
        tags.append("Background")
    if is_regional:
        tags.append("Regional")
    return tags


# ---------------------------------------------------------------------------
# Core normalisation
# ---------------------------------------------------------------------------

def normalise_page(
    parsed: dict[str, Any],
    id_registry: dict[str, str],
    warnings: list[str],
) -> list[dict[str, Any]]:
    """
    Convert one parsed DittoBase page into one or more catalogue entries.

    Returns a list – at least one entry for the base variant, plus one
    entry per background. Each entry conforms to the pokemon.json schema.
    """
    entries: list[dict[str, Any]] = []
    slug = parsed["slug"]

    # ------------------------------------------------------------------
    # Determine battleForm for the base variant
    # ------------------------------------------------------------------
    if parsed["isGigantamax"]:
        battle_form: str | None = "Gigantamax"
    elif parsed["isDynamax"]:
        battle_form = "Dynamax"
    else:
        battle_form = None

    # ------------------------------------------------------------------
    # Determine costume title for the base variant (a final attribute;
    # display-name assembly itself happens later, via naming.build_display_name).
    # ------------------------------------------------------------------
    if parsed["isCostume"]:
        costume: str | None = _extract_costume_title(
            parsed["displayName"], parsed["speciesName"]
        )
    else:
        costume = None

    # ------------------------------------------------------------------
    # Determine status
    # ------------------------------------------------------------------
    status = "Released" if parsed["isReleased"] else "Unreleased"

    # ------------------------------------------------------------------
    # Build the base entry ID
    # source_key for the base variant is the DittoBase slug – immutable.
    # ------------------------------------------------------------------
    base_id_candidate = _build_base_id(parsed)
    base_source_key = slug  # stable even if display name changes later
    base_id = assign_id(base_source_key, base_id_candidate, id_registry)

    if base_id != base_id_candidate:
        warnings.append(
            f"[{slug}] ID collision: '{base_id_candidate}' already taken, "
            f"assigned '{base_id}' instead."
        )

    # ------------------------------------------------------------------
    # Base entry (no background)
    # ------------------------------------------------------------------
    base_entry: dict[str, Any] = {
        "id": base_id,
        "displayName": None,  # set below by naming.build_display_name()
        "family": {
            "id": clean_id_token(parsed["speciesSlug"]),
            "name": parsed["speciesName"],
        },
        "species": parsed["speciesName"],
        "pokedexNumber": parsed["pokedexNumber"],
        "form": _extract_form_title(parsed),
        "regionalForm": _display_token(parsed["regionalForm"]),
        "costume": costume,
        "battleForm": battle_form,
        "background": None,
        "status": status,
        "shinyAvailable": parsed["isShinyReleased"],
        "spriteUrl": parsed["spriteUrl"],
        "backgroundUrl": None,
        "tags": _derive_tags(
            is_costume=parsed["isCostume"],
            battle_form=battle_form,
            has_background=False,
            is_regional=bool(parsed["regionalForm"]),
        ),
        "_source_slug": slug,   # internal – stripped before export
        "_isMega": parsed["isMega"],  # internal – for accurate validation
        "_correctionApplied": None,  # internal – stripped before export
    }
    # displayName is generated ONLY by naming.build_display_name(), from
    # this entry's own final attributes (battleForm/regionalForm/species/
    # costume/background) – never from the original DittoBase page title.
    base_entry["displayName"] = naming.build_display_name(base_entry)
    entries.append(base_entry)

    # ------------------------------------------------------------------
    # Background entries
    # ------------------------------------------------------------------
    for bg in parsed["backgrounds"]:
        bg_title = bg["title"]
        bg_url = bg["imageUrl"]

        # Apply GO Fest 2025 Dark Skies correction. This only ever touches
        # the `battleForm` attribute – the display name is never special-
        # cased here; it naturally reflects the corrected battleForm once
        # naming.build_display_name() runs below.
        bg_battle_form = battle_form
        correction_applied: str | None = None
        if _is_dark_skies(bg_title):
            if parsed["isGigantamax"]:
                bg_battle_form = "Gigantamax"  # keep as-is, no correction needed
            else:
                bg_battle_form = "Dynamax"  # correction
                correction_applied = (
                    "Dark Skies correction: battleForm set to 'Dynamax'"
                )
                warnings.append(
                    f"[{slug}] Applied Dark Skies correction: "
                    f"set battleForm='Dynamax' for background '{bg_title}'."
                )

        # source_key for a background entry = slug:bg_slug – stable even if
        # the background's display title is later corrected on DittoBase.
        bg_source_key = f"{slug}:{bg['slug']}"
        bg_id_candidate = _build_background_id(base_id, bg_title)
        bg_id = assign_id(bg_source_key, bg_id_candidate, id_registry)

        if bg_id != bg_id_candidate:
            warnings.append(
                f"[{slug}] ID collision on background entry: "
                f"'{bg_id_candidate}' → '{bg_id}'."
            )

        bg_entry: dict[str, Any] = {
            "id": bg_id,
            "displayName": None,  # set below by naming.build_display_name()
            "family": base_entry["family"],
            "species": parsed["speciesName"],
            "pokedexNumber": parsed["pokedexNumber"],
            "form": _extract_form_title(parsed),
            "regionalForm": _display_token(parsed["regionalForm"]),
            "costume": costume,
            "battleForm": bg_battle_form,
            "background": bg_title,
            "status": status,
            "shinyAvailable": parsed["isShinyReleased"],
            "spriteUrl": parsed["spriteUrl"],
            "backgroundUrl": bg_url,
            "tags": _derive_tags(
                is_costume=parsed["isCostume"],
                battle_form=bg_battle_form,
                has_background=True,
                is_regional=bool(parsed["regionalForm"]),
            ),
            "_source_slug": slug,
            "_isMega": parsed["isMega"],
            "_correctionApplied": correction_applied,
        }
        bg_entry["displayName"] = naming.build_display_name(bg_entry)
        entries.append(bg_entry)

    return entries
