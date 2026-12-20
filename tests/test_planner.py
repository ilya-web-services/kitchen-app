from kitchen.models import CatalogItem, GearItem, InventoryItem, StapleItem
from kitchen.planner import build_shopping_list, recommend_recipes
from kitchen.seed import DEFAULT_RECIPES


def test_planner_filters_missing_gear_and_groups_tiers() -> None:
    gear = [
        GearItem("stove", "Stove", "stove", "", available=True),
        GearItem("pan", "Pan", "pan", "", available=True),
        GearItem("pot", "Pot", "pot", "", available=True),
        GearItem("oven", "Oven", "oven", "", available=False),
        GearItem("baking_tray", "Tray", "oven", "", available=False),
    ]
    inventory = [
        InventoryItem("eggs", "Eggs", 6, "pcs", None, ""),
        InventoryItem("olive_oil", "Olive oil", 500, "ml", None, ""),
        InventoryItem("bread", "Bread", 1, "pack", None, ""),
    ]
    staples = [
        StapleItem("hard_cheese", "Cheese", 300.0, "250 g", ""),
        StapleItem("feta", "Feta", 250.0, "250 g", ""),
        StapleItem("pasta", "Pasta", 120.0, "500 g", ""),
    ]
    catalog = [
        CatalogItem(
            url="https://www.lidl.rs/p/pasta/p1",
            canonical_key="pasta_spaghetti",
            title="Pasta Spaghetti",
            full_title="Pasta Spaghetti",
            price_rsd=99.99,
            old_price_rsd=None,
            currency="RSD",
            packaging="500 g",
            source="lidl",
            updated_at="",
        )
    ]

    grouped = recommend_recipes(DEFAULT_RECIPES, gear, inventory, catalog, staples)

    tier_1_ids = {rec.recipe.id for rec in grouped[1]}
    tier_3_ids = {rec.recipe.id for rec in grouped[3]}

    assert "scrambled_eggs_toast" in tier_1_ids
    assert "baked_chicken_potatoes" not in tier_3_ids

    scrambled = next(
        rec for rec in grouped[1] if rec.recipe.id == "scrambled_eggs_toast"
    )
    assert scrambled.coverage_ratio == 1.0
    assert scrambled.estimated_cost_rsd == 0.0

    tuna_pasta = next(
        rec for rec in grouped[1] if rec.recipe.id == "tuna_pasta_express"
    )
    pasta_line = next(line for line in tuna_pasta.missing if line.item_key == "pasta")
    assert pasta_line.price_source == "lidl"
    assert pasta_line.estimated_price_rsd == 99.99

    lines, total = build_shopping_list([tuna_pasta])
    assert total >= 99.99
    assert len(lines) == len(tuna_pasta.missing)
