"""Domain data models for catalog items, kitchen resources, and meal planning."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProductRecord:
    """Raw parsed result from scraping a single Lidl product page.

    Attributes:
        url: Canonical product page URL.
        status: Parse status such as ``ok``, ``no_title``, ``no_nuxt``, or
            ``fetch_error``.
        title: Short product title when parsed successfully.
        full_title: Full product title when available.
        price_rsd: Current price in RSD, or None if unavailable.
        old_price_rsd: Previous price in RSD for discounted items.
        currency: Currency code, defaulting to ``RSD``.
        packaging: Human-readable packaging text such as ``500 g``.
        category: Official Lidl product category such as ``Food`` or ``Non-Food``.
        image_url: Product thumbnail URL extracted from Lidl media metadata.
        category_path: Subcategory breadcrumb path joined by `` › ``.
    """

    url: str
    status: str
    title: str | None = None
    full_title: str | None = None
    price_rsd: float | None = None
    old_price_rsd: float | None = None
    currency: str = "RSD"
    packaging: str | None = None
    category: str = "Food"
    image_url: str = ""
    category_path: str = ""


@dataclass(frozen=True)
class UrlState:
    """Cached crawl state for incremental catalog synchronization.

    Attributes:
        url: Product page URL.
        last_status: Status returned on the most recent check.
        last_ok_at: ISO-8601 UTC timestamp of the last successful parse.
        fail_count: Consecutive non-ok checks since the last success.
        etag: Optional HTTP ETag header saved for conditional requests.
        last_checked_at: ISO-8601 UTC timestamp of the most recent check.
    """

    url: str
    last_status: str
    last_ok_at: str | None
    fail_count: int
    etag: str | None
    last_checked_at: str


@dataclass(frozen=True)
class CatalogItem:
    """Active normalized product stored in the local catalog.

    Attributes:
        url: Product page URL acting as the primary identifier.
        canonical_key: Lowercase normalized search key without brand noise.
        title: Display title of the product.
        full_title: Extended display title when present.
        title_ru: Russian translation of the product title.
        price_rsd: Current price in RSD, or None if unavailable.
        old_price_rsd: Previous price in RSD when discounted.
        currency: Currency code.
        packaging: Packaging description text.
        source: Source origin (``lidl`` or ``staple``).
        updated_at: ISO-8601 UTC timestamp of last update.
        title_ru: Russian translation of the product title.
        image_url: Product thumbnail URL from Lidl.
        category_path: Translated subcategory path for browsing and filtering.
    """

    url: str
    canonical_key: str
    title: str
    full_title: str
    price_rsd: float | None
    old_price_rsd: float | None
    currency: str
    packaging: str | None
    source: str
    updated_at: str
    title_ru: str = ""
    image_url: str = ""
    category_path: str = ""


@dataclass(frozen=True)
class StapleItem:
    """Manual fallback product entry for Lidl staples missing online.

    Attributes:
        item_key: Normalized ingredient key used by recipes and inventory.
        title: Human-readable product label.
        price_rsd: Approximate package price in RSD.
        packaging: Approximate package size text.
        updated_at: ISO-8601 UTC timestamp of last update.
    """

    item_key: str
    title: str
    price_rsd: float
    packaging: str
    updated_at: str


@dataclass(frozen=True)
class GearItem:
    """Kitchen appliance or cookware item available to the household.

    Attributes:
        id: Stable identifier referenced by recipes.
        name: Human-readable equipment name.
        category: Group such as ``stove``, ``oven``, ``pan``, ``pot``, or
            ``appliance``.
        constraints: Optional short note describing size, power, or limits.
        available: Whether this equipment is currently present and usable.
    """

    id: str
    name: str
    category: str
    constraints: str
    available: bool = True


@dataclass(frozen=True)
class InventoryItem:
    """Current household stock entry for a normalized ingredient.

    Attributes:
        item_key: Normalized ingredient key.
        name: Display name for the UI.
        qty: Quantity currently available.
        unit: Unit of measurement such as ``pcs``, ``g``, ``ml``, or ``pack``.
        expires_at: Optional ISO-8601 expiration date (YYYY-MM-DD).
        updated_at: ISO-8601 UTC timestamp of last update.
    """

    item_key: str
    name: str
    qty: float
    unit: str
    expires_at: str | None
    updated_at: str


@dataclass(frozen=True)
class RecipeIngredient:
    """Single ingredient requirement within a recipe.

    Attributes:
        item_key: Normalized ingredient key.
        label: Human-readable ingredient name.
        qty: Required quantity.
        unit: Unit of measurement.
        optional: Whether the ingredient can be omitted.
        substitutes: Alternative normalized ingredient keys accepted.
    """

    item_key: str
    label: str
    qty: float
    unit: str
    optional: bool = False
    substitutes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Recipe:
    """Machine-readable recipe definition with gear and difficulty metadata.

    Attributes:
        id: Stable recipe slug identifier.
        title: Display title of the dish.
        servings: Number of servings yielded.
        prep_min: Preparation time in minutes.
        cook_min: Active cooking time in minutes.
        difficulty_score: Complexity tier from 1 (basic) to 3 (advanced).
        required_gear: Equipment IDs required to cook the recipe.
        ingredients: Required and optional ingredients.
        steps: Ordered cooking instructions.
        guide_ref: Optional technique or temperature reference note.
    """

    id: str
    title: str
    servings: int
    prep_min: int
    cook_min: int
    difficulty_score: int
    required_gear: tuple[str, ...]
    ingredients: tuple[RecipeIngredient, ...]
    steps: tuple[str, ...]
    guide_ref: str = ""


@dataclass(frozen=True)
class ShoppingLine:
    """Missing ingredient priced against the catalog or staples fallback.

    Attributes:
        item_key: Normalized ingredient key.
        label: Display name of the missing ingredient.
        qty: Needed quantity.
        unit: Unit of measurement.
        estimated_price_rsd: Matched package price in RSD, or None if unknown.
        price_source: Origin of the price (``lidl``, ``staple``, or ``unknown``).
        matched_title: Matched product title when found.
    """

    item_key: str
    label: str
    qty: float
    unit: str
    estimated_price_rsd: float | None
    price_source: str
    matched_title: str | None


@dataclass(frozen=True)
class RecipeRecommendation:
    """Evaluated recipe match against current gear, inventory, and prices.

    Attributes:
        recipe: Underlying recipe definition.
        matched_count: Number of required ingredients covered by inventory.
        required_count: Total number of non-optional ingredients.
        coverage_ratio: Fraction of required ingredients available (0.0–1.0).
        missing: Missing ingredients with estimated RSD prices.
        estimated_cost_rsd: Total estimated cost to buy all missing items.
    """

    recipe: Recipe
    matched_count: int
    required_count: int
    coverage_ratio: float
    missing: tuple[ShoppingLine, ...]
    estimated_cost_rsd: float


@dataclass(frozen=True)
class PriceChange:
    """Recorded price change between consecutive catalog observations.

    Attributes:
        url: Product page URL.
        title: Product display title.
        old_price_rsd: Previously recorded price in RSD.
        new_price_rsd: Newly observed price in RSD.
        changed_at: ISO-8601 UTC timestamp when the change was recorded.
    """

    url: str
    title: str
    old_price_rsd: float
    new_price_rsd: float
    changed_at: str


@dataclass(frozen=True)
class SyncReport:
    """Summary returned after running an incremental catalog sync.

    Attributes:
        total_urls: Total unique URLs discovered in the sitemap.
        skipped_non_food: URLs filtered out as non-food items.
        skipped_cached: Dead URLs skipped due to cached failure state.
        fetched: URLs requested during this sync run.
        not_modified: URLs returning HTTP 304 based on ETag.
        active_count: Active products parsed successfully in this run.
        failed_count: URLs that failed or returned no title in this run.
        price_changes: Number of recorded price changes during this run.
        finished_at: ISO-8601 UTC completion timestamp.
    """

    total_urls: int
    skipped_non_food: int
    skipped_cached: int
    fetched: int
    not_modified: int
    active_count: int
    failed_count: int
    price_changes: int
    finished_at: str


@dataclass(frozen=True)
class DashboardStats:
    """High-level summary counts displayed at the top of the web UI.

    Attributes:
        active_catalog: Number of active Lidl catalog items.
        promo_count: Number of catalog items with an active discount price.
        staple_count: Number of manual fallback staples.
        inventory_count: Number of tracked inventory entries.
        available_gear: Number of available equipment items.
        recipe_count: Total recipes stored in the database.
        ready_recipes: Recipes cookable right now with zero missing items.
    """

    active_catalog: int
    promo_count: int
    staple_count: int
    inventory_count: int
    available_gear: int
    recipe_count: int
    ready_recipes: int
