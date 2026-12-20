"""Pure extractor for Lidl Serbia ``__NUXT_DATA__`` ERP product payloads."""

from __future__ import annotations

import json
import re
from typing import Any

from kitchen.models import ProductRecord

_NUXT_SCRIPT_RE = re.compile(
    r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>',
    re.DOTALL,
)
_LIDL_SUFFIX_RE = re.compile(r"\s*\|\s*LIDL\s*$", re.IGNORECASE)


def _resolve_node(raw: list[Any], value: Any, depth: int = 0) -> Any:
    """Recursively dereference indexed entries inside a Nuxt data array."""
    if depth > 12:
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and 0 <= value < len(raw):
        return _resolve_node(raw, raw[value], depth + 1)
    if isinstance(value, list):
        return [_resolve_node(raw, item, depth + 1) for item in value]
    if isinstance(value, dict):
        return {k: _resolve_node(raw, v, depth + 1) for k, v in value.items()}
    return value


def _clean_title(value: Any) -> str | None:
    """Normalize a candidate product title and strip trailing ``| Lidl`` text."""
    if not isinstance(value, str):
        return None
    cleaned = _LIDL_SUFFIX_RE.sub("", value).strip()
    return cleaned if cleaned else None


def _extract_price_dict(
    price_obj: Any,
) -> tuple[float | None, float | None, str | None, str | None]:
    """Extract ``(price, old_price, currency, packaging)`` from a price dict."""
    if not isinstance(price_obj, dict):
        return None, None, None, None

    raw_current = price_obj.get("price")
    price = (
        float(raw_current)
        if isinstance(raw_current, int | float) and not isinstance(raw_current, bool)
        else None
    )

    raw_old = price_obj.get("oldPrice")
    if not isinstance(raw_old, int | float) or isinstance(raw_old, bool):
        discount = price_obj.get("discount")
        if isinstance(discount, dict):
            raw_old = discount.get("deletedPrice")
    old_price = (
        float(raw_old)
        if isinstance(raw_old, int | float)
        and not isinstance(raw_old, bool)
        and (price is None or float(raw_old) > price)
        else None
    )

    raw_currency = price_obj.get("currencyCode") or price_obj.get("currencySymbol")
    currency = (
        raw_currency.strip()
        if isinstance(raw_currency, str) and raw_currency.strip()
        else None
    )

    packaging: str | None = None
    pkg = price_obj.get("packaging")
    if isinstance(pkg, dict) and isinstance(pkg.get("text"), str):
        packaging = pkg["text"].strip() or None

    return price, old_price, currency, packaging


def _find_erp_product(raw: list[Any]) -> dict[str, Any] | None:
    """Locate the primary ERP product dictionary inside a Nuxt payload."""
    if len(raw) > 3 and isinstance(raw[3], dict):
        for key, value in raw[3].items():
            if isinstance(key, str) and key.startswith("&erp"):
                resolved = _resolve_node(raw, value)
                if isinstance(resolved, dict):
                    return resolved
    return None


def _extract_category(product: dict[str, Any]) -> str:
    """Return the official Lidl category label for a product ERP object."""
    category = product.get("category")
    if isinstance(category, str) and category.strip():
        return category.strip()
    crumbs = product.get("wonCategoryBreadcrumbs")
    if isinstance(crumbs, list):
        for path in crumbs:
            if isinstance(path, list):
                for node in path:
                    if (
                        isinstance(node, dict)
                        and isinstance(node.get("name"), str)
                        and "hrana" in node["name"].casefold()
                    ):
                        return "Food"
    return "Unknown"


def _extract_category_path(product: dict[str, Any]) -> str:
    """Extract the subcategory breadcrumb path excluding root ``Hrana i piće``."""
    crumbs = product.get("wonCategoryBreadcrumbs")
    if not isinstance(crumbs, list) or not crumbs:
        return ""
    first_path = crumbs[0]
    if not isinstance(first_path, list):
        return ""
    names: list[str] = []
    for node in first_path:
        if not isinstance(node, dict):
            continue
        raw_name = node.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            continue
        name = raw_name.strip()
        if "hrana i pi" in name.casefold():
            continue
        names.append(name)
    return " › ".join(names)


def _extract_image_url(product: dict[str, Any]) -> str:
    """Extract a medium or small product thumbnail URL from Lidl media metadata."""
    media = product.get("media")
    if not isinstance(media, dict):
        return ""
    image_map = media.get("imageMap")
    if not isinstance(image_map, dict) or not image_map:
        return ""

    ordered_ids: list[str] = []
    gallery = media.get("gallery")
    if isinstance(gallery, dict) and isinstance(gallery.get("images"), list):
        for img_id in gallery["images"]:
            ordered_ids.append(str(img_id))
    ordered_ids.extend(str(key) for key in image_map)

    for img_id in ordered_ids:
        entry = image_map.get(img_id)
        if not isinstance(entry, dict):
            continue
        for size_key in ("mediumUrl", "smallUrl", "thumbUrl", "largeUrl"):
            candidate = entry.get(size_key)
            if isinstance(candidate, str) and candidate.startswith("https://"):
                return candidate
    return ""


_FOOD_CATEGORIES = {"food", "f+v", "fresh", "bakery", "meat", "dairy"}


def _is_food_product(product: dict[str, Any], category: str) -> bool:
    """Return True when a Lidl ERP product belongs to food or fresh produce."""
    crumbs = product.get("wonCategoryBreadcrumbs")
    if isinstance(crumbs, list):
        for path in crumbs:
            if not isinstance(path, list):
                continue
            for node in path:
                if not isinstance(node, dict):
                    continue
                raw_name = node.get("name")
                if isinstance(raw_name, str) and "cve" in raw_name.casefold():
                    return False
    if category.casefold() in _FOOD_CATEGORIES:
        return True
    if isinstance(crumbs, list):
        for path in crumbs:
            if not isinstance(path, list):
                continue
            for node in path:
                if not isinstance(node, dict):
                    continue
                node_id = str(node.get("id", ""))
                raw_name = node.get("name")
                if node_id == "10068374":
                    return True
                if isinstance(raw_name, str) and "hrana i pi" in raw_name.casefold():
                    return True
    return False


def _parse_erp_product(product: dict[str, Any], url: str) -> ProductRecord:
    """Extract normalized product fields from a resolved Lidl ERP object."""
    category = _extract_category(product)
    is_food = _is_food_product(product, category)
    category_path = _extract_category_path(product)
    image_url = _extract_image_url(product)
    raw_info = product.get("info")
    raw_meta = product.get("meta")
    info: dict[str, Any] = raw_info if isinstance(raw_info, dict) else {}
    meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}

    title = (
        _clean_title(info.get("title"))
        or _clean_title(meta.get("title"))
        or _clean_title(info.get("fullTitle"))
    )
    full_title = (
        _clean_title(info.get("fullTitle"))
        or _clean_title(meta.get("description"))
        or title
    )

    price_candidates: list[Any] = [product.get("price")]
    lidl_plus = product.get("lidlPlus")
    if isinstance(lidl_plus, list):
        for entry in lidl_plus:
            if isinstance(entry, dict):
                price_candidates.append(entry.get("price"))
    regions_prices = product.get("regionsPrices")
    if isinstance(regions_prices, dict):
        for region in regions_prices.values():
            if not isinstance(region, dict):
                continue
            for key in ("currentPrice", "currentLidlPlusPrice"):
                bucket = region.get(key)
                if isinstance(bucket, dict):
                    nested = bucket.get("price")
                    price_candidates.append(
                        nested if isinstance(nested, dict) else bucket
                    )

    price: float | None = None
    old_price: float | None = None
    currency: str | None = None
    packaging: str | None = None

    for candidate in price_candidates:
        c_price, c_old, c_currency, c_pkg = _extract_price_dict(candidate)
        if currency is None and c_currency is not None:
            currency = c_currency
        if packaging is None and c_pkg is not None:
            packaging = c_pkg
        if price is None and c_price is not None:
            price = c_price
            old_price = c_old
        elif old_price is None and c_old is not None:
            old_price = c_old

    if not is_food:
        return ProductRecord(
            url=url,
            status="non_food",
            title=title,
            full_title=full_title,
            price_rsd=price,
            old_price_rsd=old_price,
            currency=currency or "RSD",
            packaging=packaging,
            category=category,
        )

    return ProductRecord(
        url=url,
        status="ok" if title else "no_title",
        title=title,
        full_title=full_title,
        price_rsd=price,
        old_price_rsd=old_price,
        currency=currency or "RSD",
        packaging=packaging,
        category=category,
        image_url=image_url,
        category_path=category_path,
    )


def parse_nuxt_product(html: str, url: str) -> ProductRecord:
    """Parse product title, category, prices, and packaging from raw HTML.

    Uses Lidl's primary ``&erp`` Nuxt object first (capturing official
    ``Food`` classification and Lidl Plus prices) and falls back to generic
    node scanning for minimal fixture payloads.

    Args:
        html: Decoded HTML string of a Lidl product page.
        url: Source URL associated with the HTML document.

    Returns:
        A populated ``ProductRecord`` with an explicit parse status.
    """
    match = _NUXT_SCRIPT_RE.search(html)
    if not match:
        return ProductRecord(url=url, status="no_nuxt")
    try:
        raw = json.loads(match.group(1))
    except json.JSONDecodeError:
        return ProductRecord(url=url, status="bad_json")

    if not isinstance(raw, list):
        return ProductRecord(url=url, status="bad_json")

    erp_product = _find_erp_product(raw)
    if erp_product is not None:
        return _parse_erp_product(erp_product, url)

    title: str | None = None
    full_title: str | None = None
    price: float | None = None
    old_price: float | None = None
    packaging: str | None = None
    currency: str | None = None

    for node in raw:
        if not isinstance(node, dict):
            continue
        if "title" not in node:
            continue
        if not any(key in node for key in ("price", "packaging", "canonicalPath")):
            continue

        resolved_title = _clean_title(_resolve_node(raw, node.get("title")))
        resolved_full = _clean_title(_resolve_node(raw, node.get("fullTitle")))
        resolved_price = _resolve_node(raw, node.get("price"))

        if resolved_title and title is None:
            title = resolved_title
        if resolved_full and full_title is None:
            full_title = resolved_full

        c_price, c_old, c_currency, c_pkg = _extract_price_dict(resolved_price)
        if price is None and c_price is not None:
            price = c_price
        if old_price is None and c_old is not None:
            old_price = c_old
        if currency is None and c_currency is not None:
            currency = c_currency
        if packaging is None and c_pkg is not None:
            packaging = c_pkg

        if title and price is not None and packaging:
            break

    return ProductRecord(
        url=url,
        status="ok" if title else "no_title",
        title=title,
        full_title=full_title or title,
        price_rsd=price,
        old_price_rsd=old_price,
        currency=currency or "RSD",
        packaging=packaging,
        category="Food",
    )
