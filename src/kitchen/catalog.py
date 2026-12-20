"""Catalog filtering and canonical key normalization utilities."""

from __future__ import annotations

import re
import unicodedata

NON_FOOD_PATTERNS: tuple[str, ...] = (
    r"omeksivac",
    r"detergent",
    r"fairy",
    r"finish",
    r"domestos",
    r"cillit",
    r"sredstvo",
    r"sapun",
    r"sampon",
    r"gel-za-tusiranje",
    r"krema",
    r"pasta-za-zube",
    r"toalet",
    r"ubrus",
    r"krpa",
    r"sunđer",
    r"sundjer",
    r"metla",
    r"dzoger",
    r"kanta",
    r"sukulenti",
    r"orhideja",
    r"cetinar",
    r"selaginela",
    r"cvece",
    r"biljka",
    r"saksij",
    r"igracka",
    r"plisana",
    r"puzzle",
    r"slagalica",
    r"knjiga",
    r"bojanka",
    r"carape",
    r"pidzama",
    r"majica",
    r"jakna",
    r"cipele",
    r"papuce",
    r"dukserica",
    r"parkside",
    r"silvercrest",
    r"livarno",
    r"crivit",
    r"\balicu\b",
    r"\balat\b",
    r"busilica",
    r"tiganj",
    r"serpa",
    r"lonac",
    r"daska-za-secenje",
    r"nozevi",
    r"posud",
    r"baterij",
    r"sijalica",
    r"produzni",
    r"punjac",
    r"slusalice",
    r"kabl",
    r"hrana-za-pse",
    r"hrana-za-macke",
    r"posip",
    r"pelene",
    r"maramice",
    r"lupilu",
    r"esmara",
    r"lego",
    r"barbie",
    r"disney",
    r"gillette",
    r"maxitrat",
    r"pantalone",
    r"dzemper",
    r"helanke",
    r"rolka",
    r"cizme",
    r"suknja",
    r"igracak",
    r"decij",
    r"bebe",
    r"odrasl",
    r"kreativni",
    r"plastificir",
    r"ukrasn",
    r"pribor",
    r"formula-1",
    r"brijac",
    r"kosu",
    r"bojenje",
    r"magneta",
    r"tabla",
    r"drven",
    r"lutke",
    r"zelezni",
    r"\bautic\b",
    r"daljinsk",
    r"devojc",
    r"muske",
    r"zenske",
    r"somot",
    r"termos",
    r"kuhinjske-krpe",
    r"persil",
    r"ariel",
    r"axel-sgrasso",
    r"bref",
    r"floralys",
    r"salvete",
    r"odmascivac",
    r"osvezivac",
)

NON_FOOD_RE = re.compile("|".join(NON_FOOD_PATTERNS), re.IGNORECASE)
_PRODUCT_URL_RE = re.compile(r"https://www\.lidl\.rs/p/[^\s<>\"]+")
_BRAND_PREFIX_RE = re.compile(r"^(?:[A-ZČĆŽŠĐÉÁÍÓÚÜ0-9&'.-]{2,}\s+)+")
_PAREN_NOISE_RE = re.compile(r"\([^)]*\)")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def is_non_food_url(url: str) -> bool:
    """Return True when a Lidl URL matches known non-food patterns."""
    return bool(NON_FOOD_RE.search(fold_text(url)))


def extract_product_urls(text: str) -> list[str]:
    """Extract unique Lidl Serbia product URLs while preserving order.

    Args:
        text: Raw XML or plain text containing product URLs.

    Returns:
        Deduplicated list of ``https://www.lidl.rs/p/...`` URLs.
    """
    seen: set[str] = set()
    urls: list[str] = []
    for match in _PRODUCT_URL_RE.findall(text):
        if match not in seen:
            seen.add(match)
            urls.append(match)
    return urls


def fold_text(value: str) -> str:
    """Lowercase and strip diacritical marks from a Unicode string."""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return ascii_only.casefold()


def build_canonical_key(title: str) -> str:
    """Normalize a Lidl product title into a compact searchable key.

    Strips leading uppercase store-brand tokens, parenthetical descriptors,
    diacritics, and punctuation.

    Args:
        title: Raw product title from Lidl.

    Returns:
        Lowercase underscore-delimited canonical key.
    """
    cleaned = _PAREN_NOISE_RE.sub(" ", title).strip()
    stripped = _BRAND_PREFIX_RE.sub("", cleaned).strip()
    candidate = stripped if stripped else cleaned
    folded = fold_text(candidate)
    return _NON_ALNUM_RE.sub("_", folded).strip("_")
