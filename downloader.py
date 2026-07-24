"""
downloader.py – Fetch and cache DittoBase Pokémon GO pages.

Every downloaded page is saved to cache/<slug>.html so repeat runs
do not re-hit the website. Use --no-cache / force=True to bypass.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

BASE_URL = "https://www.dittobase.com"
SITEMAP_URL = f"{BASE_URL}/sitemaps/pokemon-go.xml"
POKEDEX_PREFIX = f"{BASE_URL}/pokemon-go/pokedex/"

CACHE_DIR = Path(__file__).parent / "cache"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# Pause between live fetches to be polite to the server
FETCH_DELAY_SECONDS = 1.2


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _cache_path(slug: str) -> Path:
    """Return the cache file path for a given slug."""
    safe = slug.replace("/", "__")
    return CACHE_DIR / f"{safe}.html"


def _sitemap_cache_path() -> Path:
    return CACHE_DIR / "_sitemap_pokemon-go.xml"


def _fetch_url(url: str) -> str:
    """Fetch a URL and return the text. Raises on HTTP error."""
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.text


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

EXCLUDED_SUFFIXES = {"-shadow"}
EXCLUDED_SUB_PATHS = {"/counters", "/cp-iv-chart"}


def get_all_pokedex_slugs(force: bool = False) -> list[str]:
    """
    Return every DittoBase Pokémon GO Pokédex slug from the sitemap.

    Filters out sub-pages and shadow variants.
    """
    xml_text = _fetch_sitemap(force=force)
    root = ET.fromstring(xml_text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    slugs: list[str] = []
    for url_el in root.findall("sm:url", ns):
        loc = url_el.findtext("sm:loc", default="", namespaces=ns)
        if not loc.startswith(POKEDEX_PREFIX):
            continue

        slug = loc[len(POKEDEX_PREFIX):]
        if "/" in slug:
            continue
        if any(slug.endswith(s) for s in EXCLUDED_SUFFIXES):
            continue

        slugs.append(slug)

    if not slugs:
        raise RuntimeError(
            "No Pokédex slugs found in sitemap. "
            "The sitemap may have changed – check POKEDEX_PREFIX."
        )

    return sorted(set(slugs))


def get_family_slugs(family: str, force: bool = False) -> list[str]:
    """
    Return all DittoBase variant slugs for the requested species/family.

    The family argument should be the DittoBase base slug, e.g.:
    - pikachu
    - mr-mime
    - farfetchd
    - nidoran-f

    Filters out:
    - Shadow variants  (e.g. pikachu-shadow)
    - Sub-pages        (e.g. pikachu/counters, pikachu/cp-iv-chart)

    This function no longer uses a hard-coded allow-list, so generation modes
    can pass any valid DittoBase species slug.
    """
    prefix = family.strip().lower()
    if not prefix:
        raise ValueError("Family/species slug cannot be empty.")
    xml_text = _fetch_sitemap(force=force)

    root = ET.fromstring(xml_text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    slugs: list[str] = []
    for url_el in root.findall("sm:url", ns):
        loc = url_el.findtext("sm:loc", default="", namespaces=ns)
        if not loc.startswith(POKEDEX_PREFIX):
            continue
        slug = loc[len(POKEDEX_PREFIX):]

        # Must start with the family prefix
        if not (slug == prefix or slug.startswith(prefix + "-")):
            continue

        # Exclude sub-pages (contain a slash)
        if "/" in slug:
            continue

        # Exclude shadow variants
        if any(slug.endswith(s) for s in EXCLUDED_SUFFIXES):
            continue

        slugs.append(slug)

    if not slugs:
        raise RuntimeError(
            f"No slugs found for family '{family}'. "
            "The sitemap may have changed – check POKEDEX_PREFIX."
        )

    return sorted(slugs)


def fetch_page(slug: str, force: bool = False) -> str:
    """
    Return the HTML for a DittoBase variant page.

    Downloads from the live site only when:
    - force=True, OR
    - the page is not already cached.

    Saves the result to cache/<slug>.html.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = _cache_path(slug)

    if not force and path.exists():
        return path.read_text(encoding="utf-8")

    url = f"{POKEDEX_PREFIX}{slug}"
    print(f"  [fetch] {url}", flush=True)
    html = _fetch_url(url)

    path.write_text(html, encoding="utf-8")
    time.sleep(FETCH_DELAY_SECONDS)
    return html


def _fetch_sitemap(force: bool = False) -> str:
    """Fetch and cache the Pokémon GO sitemap XML."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = _sitemap_cache_path()

    if not force and path.exists():
        return path.read_text(encoding="utf-8")

    print(f"  [fetch] {SITEMAP_URL}", flush=True)
    xml_text = _fetch_url(SITEMAP_URL)
    path.write_text(xml_text, encoding="utf-8")
    return xml_text
