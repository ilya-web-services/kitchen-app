"""Pure deterministic menu recommendation and shopping list engine."""

from __future__ import annotations

from collections.abc import Sequence

from kitchen.models import (
    CatalogItem,
    GearItem,
    InventoryItem,
    Recipe,
    RecipeIngredient,
    RecipeRecommendation,
    ShoppingLine,
    StapleItem,
)


def _match_price(
    ingredient: RecipeIngredient,
    catalog: Sequence[CatalogItem],
    staples_by_key: dict[str, StapleItem],
) -> tuple[float | None, str, str | None]:
    """Resolve an ingredient's estimated RSD price from catalog or staples.

    Searches active Lidl catalog items first, then falls back to manual staples.
    """
    candidates = (ingredient.item_key, *ingredient.substitutes)
    for key in candidates:
        tokens = [tok for tok in key.split("_") if len(tok) >= 3]
        if not tokens:
            continue
        for item in catalog:
            if item.price_rsd is None:
                continue
            if all(tok in item.canonical_key for tok in tokens):
                return item.price_rsd, "lidl", item.title

    for key in candidates:
        staple = staples_by_key.get(key)
        if staple is not None:
            return staple.price_rsd, "staple", staple.title

    return None, "unknown", None


def _is_in_inventory(
    ingredient: RecipeIngredient,
    inventory_keys: set[str],
) -> bool:
    """Return True if the ingredient or any substitute is present in inventory."""
    if ingredient.item_key in inventory_keys:
        return True
    return any(sub in inventory_keys for sub in ingredient.substitutes)


def recommend_recipes(
    recipes: Sequence[Recipe],
    gear: Sequence[GearItem],
    inventory: Sequence[InventoryItem],
    catalog: Sequence[CatalogItem],
    staples: Sequence[StapleItem],
) -> dict[int, list[RecipeRecommendation]]:
    """Filter, score, and group recipes by difficulty tier (1 to 3).

    Args:
        recipes: Candidate recipe catalog.
        gear: Household kitchen equipment entries.
        inventory: Current home stock entries.
        catalog: Active Lidl catalog products.
        staples: Manual fallback staple prices.

    Returns:
        Dictionary mapping difficulty score (1, 2, 3) to ranked recommendations.
    """
    available_gear = {item.id for item in gear if item.available}
    inventory_keys = {item.item_key for item in inventory if item.qty > 0}
    staples_by_key = {item.item_key: item for item in staples}

    grouped: dict[int, list[RecipeRecommendation]] = {1: [], 2: [], 3: []}

    for recipe in recipes:
        if any(req not in available_gear for req in recipe.required_gear):
            continue

        required = [ing for ing in recipe.ingredients if not ing.optional]
        matched_count = 0
        missing_lines: list[ShoppingLine] = []
        total_cost = 0.0

        for ingredient in required:
            if _is_in_inventory(ingredient, inventory_keys):
                matched_count += 1
                continue
            price, source, matched_title = _match_price(
                ingredient,
                catalog,
                staples_by_key,
            )
            if price is not None:
                total_cost += price
            missing_lines.append(
                ShoppingLine(
                    item_key=ingredient.item_key,
                    label=ingredient.label,
                    qty=ingredient.qty,
                    unit=ingredient.unit,
                    estimated_price_rsd=price,
                    price_source=source,
                    matched_title=matched_title,
                )
            )

        required_count = len(required)
        coverage = matched_count / required_count if required_count > 0 else 1.0
        tier = min(max(recipe.difficulty_score, 1), 3)
        grouped[tier].append(
            RecipeRecommendation(
                recipe=recipe,
                matched_count=matched_count,
                required_count=required_count,
                coverage_ratio=coverage,
                missing=tuple(missing_lines),
                estimated_cost_rsd=round(total_cost, 2),
            )
        )

    for tier in grouped:
        grouped[tier].sort(
            key=lambda rec: (
                -rec.coverage_ratio,
                rec.estimated_cost_rsd,
                rec.recipe.title.casefold(),
            )
        )

    return grouped


def build_shopping_list(
    recommendations: Sequence[RecipeRecommendation],
) -> tuple[list[ShoppingLine], float]:
    """Consolidate missing ingredients across selected recipe recommendations.

    Args:
        recommendations: Selected evaluated recipes.

    Returns:
        Tuple of ``(deduplicated_lines, total_estimated_rsd)``.
    """
    seen_keys: set[str] = set()
    lines: list[ShoppingLine] = []
    total = 0.0
    for rec in recommendations:
        for line in rec.missing:
            if line.item_key in seen_keys:
                continue
            seen_keys.add(line.item_key)
            lines.append(line)
            if line.estimated_price_rsd is not None:
                total += line.estimated_price_rsd
    lines.sort(key=lambda item: item.label.casefold())
    return lines, round(total, 2)
