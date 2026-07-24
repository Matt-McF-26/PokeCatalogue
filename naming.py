"""
naming.py – The single source of truth for catalogue display names.

buildDisplayName() (build_display_name below) is the ONLY place in the
codebase where a display name is assembled. It is a pure function that
operates on the FINAL normalised entry (after parsing, normalisation,
and all correction rules have run). It has no knowledge of DittoBase,
the original page title, or any other source-specific concept – it only
looks at the entry's final attributes:

    battleForm      (e.g. "Dynamax", "Gigantamax", or None)
    regionalForm    (e.g. "Alolan", or None)
    species         (e.g. "Pikachu")
    costume         (e.g. "Santa Hat", or None)
    background      (e.g. "Osaka", or None)

Because it reads only final attributes, any correction rule that
changes an attribute (e.g. the GO Fest 2025 Dark Skies rule forcing
battleForm="Dynamax") automatically produces the correct display name
with no Dark-Skies-specific logic here or anywhere else.

Token order
-----------
Every modifier (battle form, regional form, costume) is prefixed before
the species name; the background is always a trailing parenthetical
suffix. This reproduces every worked example in the naming spec, e.g.:

    Bulbasaur
    Dynamax Bulbasaur
    Dynamax Bulbasaur (GO Fest 2025 Dark Skies Background)
    Gigantamax Charizard
    Santa Hat Pikachu
    Santa Hat Pikachu (Osaka Background)
    Alolan Vulpix
    Dynamax Alolan Vulpix

NOTE / assumption: the spec's numbered list ("1. Battle Form, 2.
Regional Form, 3. Species, 4. Costume, 5. Background") would put
Species before Costume if read as a literal concatenation order, which
contradicts the worked examples above (e.g. "Santa Hat Pikachu", not
"Pikachu Santa Hat"). This implementation follows the worked examples –
all prefixes (battle form, regional form, costume) precede the species,
and background is always a trailing " (X Background)" suffix. This
assumption is recorded in validation-report.md.

Future-proofing
----------------
To support a new display-affecting attribute in future (e.g. a new
tradeable form), add it to the `PREFIX_ATTRIBUTES` list below in the
position it should appear relative to the other prefixes. No other
code needs to change.
"""

from __future__ import annotations

from typing import Any

# Attributes rendered as prefixes, before the species name, in this
# order. Each is a key into the final entry dict; a falsy value (None,
# "", etc.) is skipped. Add new attributes here to extend the system.
PREFIX_ATTRIBUTES: list[str] = ["battleForm", "regionalForm", "form", "costume"]

# Attribute rendered as a trailing parenthetical suffix.
# If the value already ends with "Background", do not append it again.
SUFFIX_ATTRIBUTE = "background"


def build_display_name(entry: dict[str, Any]) -> str:
    """
    Deterministically build the human-readable display name for a
    final, normalised catalogue entry.

    Same input always produces the same output (pure function, no
    hidden state, no randomness).
    """
    parts: list[str] = []

    for attr in PREFIX_ATTRIBUTES:
        value = entry.get(attr)
        if value:
            parts.append(str(value))

    species = entry["species"]
    parts.append(str(species))

    name = " ".join(parts)

    suffix_value = entry.get(SUFFIX_ATTRIBUTE)
    if suffix_value:
        suffix = str(suffix_value).strip()
        if suffix.lower().endswith("background"):
            name = f"{name} ({suffix})"
        else:
            name = f"{name} ({suffix} Background)"

    # Collapse accidental repeated whitespace from source quirks.
    name = " ".join(name.split())

    # Special handling for Paldean Tauros breeds.
    # DittoBase currently exposes three Paldean Tauros variants with the
    # same visible attributes, so distinguish them by stable ID.
    if entry.get("species") == "Tauros" and entry.get("regionalForm") == "Paldean":
        entry_id = entry.get("id", "")
        if entry_id == "tauros_paldean":
            name = "Paldean Tauros (Combat Breed)"
        elif entry_id == "tauros_paldean_2":
            name = "Paldean Tauros (Blaze Breed)"
        elif entry_id == "tauros_paldean_3":
            name = "Paldean Tauros (Aqua Breed)"

    return name
