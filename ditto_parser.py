"""
parser.py – Extract structured Pokémon data from a DittoBase HTML page.

DittoBase uses Next.js App Router with React Server Components (RSC).
All page data is embedded inside script tags as:

    self.__next_f.push([1,"<JSON-encoded RSC stream>"])

We decode each chunk with json.JSONDecoder (handles \\u escapes and
literal UTF-8 correctly) then concatenate the raw RSC text. Individual
fields are then extracted with targeted regex patterns – we deliberately
avoid trying to parse the whole RSC stream as JSON (it isn't).

Asset URL conventions (confirmed by inspection):
  Sprites:     https://assets.dittobase.com/go/pokemon/<dex>-<slug>.png
  Backgrounds: https://assets.dittobase.com/go/backgrounds/<slug>.<ext>
               where the RSC imageUrl is "/<slug>.<ext>" (leading slash)
"""

from __future__ import annotations

import json
import re
from typing import Any

SPRITE_BASE = "https://assets.dittobase.com/go/pokemon"
BACKGROUND_BASE = "https://assets.dittobase.com/go/backgrounds"


# ---------------------------------------------------------------------------
# RSC extraction
# ---------------------------------------------------------------------------

def extract_rsc_payload(html: str) -> str:
    """
    Decode all self.__next_f.push([1,"..."]) chunks and concatenate them
    into one long RSC stream string.

    Each chunk's content is a JSON-encoded string, so json.JSONDecoder
    handles \\uXXXX escapes and produces correct Unicode output.
    """
    decoder = json.JSONDecoder()
    chunks: list[str] = []

    for m in re.finditer(r'self\.__next_f\.push\(\[1,', html):
        start = m.end()
        try:
            value, _ = decoder.raw_decode(html, start)
            if isinstance(value, str):
                chunks.append(value)
        except (json.JSONDecodeError, ValueError):
            pass

    return "".join(chunks)


# ---------------------------------------------------------------------------
# Field extractors
# ---------------------------------------------------------------------------

def _first(pattern: str, text: str, flags: int = 0) -> re.Match | None:
    return re.search(pattern, text, flags)


def _extract_string_or_null(key: str, text: str) -> str | None:
    """
    Extract a JSON string or null value for a top-level key.
    Returns the Python string, or None if the value is null.
    """
    pattern = rf'"{re.escape(key)}":((?:"(?:[^"\\]|\\.)*")|null)'
    m = _first(pattern, text)
    if not m:
        return None
    raw = m.group(1)
    if raw == "null":
        return None
    return json.loads(raw)


def _extract_bool_or_null(key: str, text: str) -> bool | None:
    """Extract a JSON boolean or null value for a top-level key."""
    pattern = rf'"{re.escape(key)}":(true|false|null)'
    m = _first(pattern, text)
    if not m:
        return None
    val = m.group(1)
    if val == "null":
        return None
    return val == "true"


def _extract_int(key: str, text: str) -> int | None:
    """Extract a JSON integer value for a top-level key."""
    pattern = rf'"{re.escape(key)}":(\d+)'
    m = _first(pattern, text)
    return int(m.group(1)) if m else None


def _extract_sprite_url(rsc: str) -> str | None:
    """
    Find the canonical (non-shiny, no gender) sprite URL from PokemonImage.

    Priority:
      1. isShiny:false, gender:null
      2. isShiny:false, gender:"male"
      3. Any isShiny:false entry
    """
    # Parse all PokemonImage entries
    image_section = re.search(
        r'"PokemonImage":\[(.+?)\](?=,"PokemonSpecies")',
        rsc,
        re.DOTALL,
    )
    if not image_section:
        return None

    section_text = image_section.group(1)
    entries: list[dict[str, Any]] = []

    for em in re.finditer(
        r'\{[^}]*"imageUrl":"([^"]+)","isShiny":(true|false),"gender":(null|"[^"]*")[^}]*\}',
        section_text,
    ):
        url = em.group(1)
        is_shiny = em.group(2) == "true"
        raw_gender = em.group(3)
        gender = None if raw_gender == "null" else json.loads(raw_gender)
        entries.append({"url": url, "isShiny": is_shiny, "gender": gender})

    if not entries:
        return None

    # Priority selection
    for want_gender in [None, "male", "female"]:
        for e in entries:
            if not e["isShiny"] and e["gender"] == want_gender:
                return e["url"]

    # Fallback: first non-shiny
    for e in entries:
        if not e["isShiny"]:
            return e["url"]

    return None


def _extract_backgrounds(rsc: str) -> list[dict[str, str]]:
    """
    Extract the backgrounds array from the RSC stream.

    Each entry in the source looks like:
      {"slug":"lc-foo","title":"Foo Background","imageUrl":"/lc-foo.png",...}

    Returns a list of dicts with keys: slug, title, imageUrl (fully qualified).
    """
    # The backgrounds array is terminated by ] followed by ,"candy"
    bg_section = re.search(r'"backgrounds":\[([^\]]*)\]', rsc, re.DOTALL)
    if not bg_section or not bg_section.group(1).strip():
        return []

    section_text = bg_section.group(1)
    results: list[dict[str, str]] = []

    for bm in re.finditer(
        r'"slug":"([^"]+)","title":"([^"]+)","imageUrl":"([^"]+)"',
        section_text,
    ):
        slug = bm.group(1)
        title = bm.group(2)
        img_path = bm.group(3)  # e.g. "/lc-foo.png" or "/lc-foo.webp"
        full_url = f"{BACKGROUND_BASE}{img_path}"  # img_path has leading /
        results.append({"slug": slug, "title": title, "imageUrl": full_url})

    return results


def _extract_flags(rsc: str, slug: str) -> dict[str, Any]:
    """
    Extract the boolean variant flags and regionalForm from the main
    GoPokemon data block.

    The block looks like:
      {"slug":"pikachu-dynamax","order":25,"speciesId":25,...,
       "isCostume":false,"isMega":false,"isShadow":false,
       "isDynamax":true,"isGigantamax":false,"regionalForm":null,...}

    Raises ParseError if the block cannot be confidently located.
    """
    flags_pattern = (
        r'"isCostume":(true|false),'
        r'"isMega":(true|false),'
        r'"isShadow":(true|false),'
        r'"isDynamax":(true|false),'
        r'"isGigantamax":(true|false),'
        r'"regionalForm":(null|"[^"]*")'
    )
    m = _first(flags_pattern, rsc)
    if not m:
        raise ParseError(
            f"[{slug}] Could not extract variant flags "
            "(isCostume/isMega/isShadow/isDynamax/isGigantamax/regionalForm). "
            "The DittoBase page structure may have changed."
        )

    return {
        "isCostume": m.group(1) == "true",
        "isMega": m.group(2) == "true",
        "isShadow": m.group(3) == "true",
        "isDynamax": m.group(4) == "true",
        "isGigantamax": m.group(5) == "true",
        "regionalForm": (
            None if m.group(6) == "null" else json.loads(m.group(6))
        ),
    }


def _extract_manual_data(rsc: str, slug: str) -> dict[str, Any]:
    """
    Extract GoPokemonManualData: isReleased, isShinyReleased, nameOverride.

    Raises ParseError if the block cannot be confidently located, because
    silent defaults here would corrupt shiny availability and release status.
    """
    m = re.search(
        r'"GoPokemonManualData":\{'
        r'"isReleased":(true|false),'
        r'"isShinyReleased":(true|false|null),'
        r'"nameOverride":(null|"(?:[^"\\]|\\.)*")',
        rsc,
    )
    if not m:
        raise ParseError(
            f"[{slug}] Could not extract GoPokemonManualData "
            "(isReleased/isShinyReleased/nameOverride). "
            "The DittoBase page structure may have changed."
        )

    is_shiny_raw = m.group(2)
    name_override_raw = m.group(3)

    return {
        "isReleased": m.group(1) == "true",
        "isShinyReleased": (
            None if is_shiny_raw == "null" else is_shiny_raw == "true"
        ),
        "nameOverride": (
            None if name_override_raw == "null" else json.loads(name_override_raw)
        ),
    }


def _extract_name(rsc: str) -> str | None:
    """Extract GoPokemonName[0].name."""
    m = _first(r'"GoPokemonName":\[{"name":"([^"]+)"', rsc)
    return m.group(1) if m else None


def _extract_species(rsc: str) -> dict[str, Any]:
    """Extract PokemonSpecies: id (Pokédex number), slug, English name."""
    dex_no = None
    species_slug = None
    species_name = None

    m = _first(r'"PokemonSpecies":\{"id":(\d+),"slug":"([^"]+)"', rsc)
    if m:
        dex_no = int(m.group(1))
        species_slug = m.group(2)

    # English name comes from pokemonSpeciesNames where localLanguageId=9
    nm = _first(
        r'"pokemonSpeciesNames":\[{"localLanguageId":9,"name":"([^"]+)"', rsc
    )
    if nm:
        species_name = nm.group(1)

    return {"id": dex_no, "slug": species_slug, "name": species_name}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class ParseError(Exception):
    """Raised when a page cannot be parsed reliably."""


def parse_page(html: str, slug: str) -> dict[str, Any]:
    """
    Parse a DittoBase variant page and return a structured dict.

    Raises ParseError if critical fields cannot be extracted.
    """
    rsc = extract_rsc_payload(html)
    if not rsc:
        raise ParseError(
            f"[{slug}] No RSC payload found. "
            "The page structure may have changed."
        )

    manual = _extract_manual_data(rsc, slug)
    species = _extract_species(rsc)
    flags = _extract_flags(rsc, slug)
    raw_name = _extract_name(rsc)
    sprite_url = _extract_sprite_url(rsc)
    backgrounds = _extract_backgrounds(rsc)

    # Validate critical fields
    missing: list[str] = []
    if species["id"] is None:
        missing.append("pokedexNumber (PokemonSpecies.id)")
    if species["slug"] is None:
        missing.append("speciesSlug (PokemonSpecies.slug)")
    if raw_name is None:
        missing.append("name (GoPokemonName)")
    if sprite_url is None:
        missing.append("spriteUrl (PokemonImage non-shiny)")

    if missing:
        raise ParseError(
            f"[{slug}] Could not extract required fields: {missing}. "
            "The page structure may have changed."
        )

    # Determine display name: nameOverride takes precedence
    display_name: str = manual["nameOverride"] or raw_name  # type: ignore[assignment]

    return {
        "slug": slug,
        "displayName": display_name,
        "rawName": raw_name,
        "speciesSlug": species["slug"],
        "speciesName": species["name"] or species["slug"].capitalize(),
        "pokedexNumber": species["id"],
        "isReleased": manual["isReleased"],
        "isShinyReleased": manual["isShinyReleased"],
        "isCostume": flags["isCostume"],
        "isMega": flags["isMega"],
        "isShadow": flags["isShadow"],
        "isDynamax": flags["isDynamax"],
        "isGigantamax": flags["isGigantamax"],
        "regionalForm": flags["regionalForm"],
        "spriteUrl": sprite_url,
        "backgrounds": backgrounds,
    }
