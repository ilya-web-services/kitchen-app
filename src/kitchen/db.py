"""SQLite WAL persistence layer for catalog, scrape state, and meal planning."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from kitchen.models import (
    CatalogItem,
    GearItem,
    InventoryItem,
    PriceChange,
    ProductRecord,
    Recipe,
    RecipeIngredient,
    StapleItem,
    SyncReport,
    UrlState,
)
from kitchen.seed import DEFAULT_GEAR, DEFAULT_RECIPES, DEFAULT_STAPLES
from kitchen.translate import translate_category_path, translate_sr_to_ru


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat(timespec="seconds")


class KitchenRepository:
    """Repository managing SQLite WAL storage for all Kitchen domain entities."""

    def __init__(self, db_path: Path) -> None:
        """Initialize the repository with a target SQLite database path.

        Args:
            db_path: Path to the SQLite database file.
        """
        self._db_path = db_path

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        """Open a transactional WAL-mode SQLite connection and close on exit.

        Yields:
            An open ``sqlite3.Connection`` configured with ``sqlite3.Row``.
        """
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create tables and indexes, then seed defaults on an empty database."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS url_state (
                    url TEXT PRIMARY KEY,
                    last_status TEXT NOT NULL,
                    last_ok_at TEXT,
                    fail_count INTEGER NOT NULL DEFAULT 0,
                    etag TEXT,
                    last_checked_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS catalog_items (
                    url TEXT PRIMARY KEY,
                    canonical_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    full_title TEXT NOT NULL,
                    title_ru TEXT NOT NULL DEFAULT '',
                    image_url TEXT NOT NULL DEFAULT '',
                    category_path TEXT NOT NULL DEFAULT '',
                    price_rsd REAL,
                    old_price_rsd REAL,
                    currency TEXT NOT NULL DEFAULT 'RSD',
                    packaging TEXT,
                    source TEXT NOT NULL DEFAULT 'lidl',
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_catalog_canonical_key
                    ON catalog_items(canonical_key);
                CREATE TABLE IF NOT EXISTS price_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    old_price_rsd REAL NOT NULL,
                    new_price_rsd REAL NOT NULL,
                    changed_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS staples (
                    item_key TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    price_rsd REAL NOT NULL,
                    packaging TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gear (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    constraints TEXT NOT NULL DEFAULT '',
                    available INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS inventory (
                    item_key TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    qty REAL NOT NULL,
                    unit TEXT NOT NULL,
                    expires_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recipes (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    servings INTEGER NOT NULL,
                    prep_min INTEGER NOT NULL,
                    cook_min INTEGER NOT NULL,
                    difficulty_score INTEGER NOT NULL
                        CHECK(difficulty_score BETWEEN 1 AND 3),
                    required_gear_json TEXT NOT NULL,
                    ingredients_json TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    guide_ref TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS hidden_recipes (
                    recipe_id TEXT PRIMARY KEY,
                    hidden_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sync_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    total_urls INTEGER NOT NULL,
                    skipped_non_food INTEGER NOT NULL,
                    skipped_cached INTEGER NOT NULL,
                    fetched INTEGER NOT NULL,
                    not_modified INTEGER NOT NULL,
                    active_count INTEGER NOT NULL,
                    failed_count INTEGER NOT NULL,
                    price_changes INTEGER NOT NULL,
                    finished_at TEXT NOT NULL
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(catalog_items)").fetchall()
            }
            if "title_ru" not in cols:
                conn.execute(
                    """
                    ALTER TABLE catalog_items
                    ADD COLUMN title_ru TEXT NOT NULL DEFAULT ''
                    """
                )
            if "image_url" not in cols:
                conn.execute(
                    """
                    ALTER TABLE catalog_items
                    ADD COLUMN image_url TEXT NOT NULL DEFAULT ''
                    """
                )
            if "category_path" not in cols:
                conn.execute(
                    """
                    ALTER TABLE catalog_items
                    ADD COLUMN category_path TEXT NOT NULL DEFAULT ''
                    """
                )
            untranslated = conn.execute(
                "SELECT url, title, category_path FROM catalog_items"
            ).fetchall()
            if untranslated:
                conn.executemany(
                    """
                    UPDATE catalog_items
                    SET title_ru = ?, category_path = ?
                    WHERE url = ?
                    """,
                    [
                        (
                            translate_sr_to_ru(row["title"]),
                            translate_category_path(row["category_path"] or ""),
                            row["url"],
                        )
                        for row in untranslated
                    ],
                )
            now = utc_now_iso()
            gear_count = conn.execute("SELECT COUNT(*) FROM gear").fetchone()[0]
            if gear_count == 0:
                conn.executemany(
                    """
                    INSERT INTO gear (id, name, category, constraints, available)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            item.id,
                            item.name,
                            item.category,
                            item.constraints,
                            1 if item.available else 0,
                        )
                        for item in DEFAULT_GEAR
                    ],
                )
            conn.executemany(
                """
                INSERT OR IGNORE INTO staples (
                    item_key, title, price_rsd, packaging, updated_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        item.item_key,
                        item.title,
                        item.price_rsd,
                        item.packaging,
                        now,
                    )
                    for item in DEFAULT_STAPLES
                ],
            )
            conn.executemany(
                """
                INSERT OR IGNORE INTO recipes (
                    id, title, servings, prep_min, cook_min, difficulty_score,
                    required_gear_json, ingredients_json, steps_json, guide_ref
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [self._recipe_to_row(r) for r in DEFAULT_RECIPES],
            )

    @staticmethod
    def _recipe_to_row(recipe: Recipe) -> tuple[object, ...]:
        """Serialize a Recipe dataclass into a SQLite parameter tuple."""
        ingredients_payload = [
            {
                "item_key": ing.item_key,
                "label": ing.label,
                "qty": ing.qty,
                "unit": ing.unit,
                "optional": ing.optional,
                "substitutes": list(ing.substitutes),
            }
            for ing in recipe.ingredients
        ]
        return (
            recipe.id,
            recipe.title,
            recipe.servings,
            recipe.prep_min,
            recipe.cook_min,
            recipe.difficulty_score,
            json.dumps(list(recipe.required_gear), ensure_ascii=False),
            json.dumps(ingredients_payload, ensure_ascii=False),
            json.dumps(list(recipe.steps), ensure_ascii=False),
            recipe.guide_ref,
        )

    def get_url_states(self) -> dict[str, UrlState]:
        """Load cached crawl states keyed by URL."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT url, last_status, last_ok_at, fail_count, etag, last_checked_at
                FROM url_state
                """
            ).fetchall()
        return {
            row["url"]: UrlState(
                url=row["url"],
                last_status=row["last_status"],
                last_ok_at=row["last_ok_at"],
                fail_count=int(row["fail_count"]),
                etag=row["etag"],
                last_checked_at=row["last_checked_at"],
            )
            for row in rows
        }

    def upsert_url_state(self, state: UrlState) -> None:
        """Persist crawl state for a single URL."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO url_state (
                    url, last_status, last_ok_at, fail_count, etag, last_checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    last_status = excluded.last_status,
                    last_ok_at = excluded.last_ok_at,
                    fail_count = excluded.fail_count,
                    etag = excluded.etag,
                    last_checked_at = excluded.last_checked_at
                """,
                (
                    state.url,
                    state.last_status,
                    state.last_ok_at,
                    state.fail_count,
                    state.etag,
                    state.last_checked_at,
                ),
            )

    def upsert_catalog_record(
        self,
        record: ProductRecord,
        canonical_key: str,
        updated_at: str | None = None,
        title_ru: str | None = None,
    ) -> bool:
        """Insert or update an active catalog item and record price changes.

        Args:
            record: Successfully parsed Lidl product record.
            canonical_key: Normalized search key for matching.
            updated_at: Optional ISO-8601 UTC timestamp.
            title_ru: Optional Russian translation override.

        Returns:
            True if a price change relative to the stored value was recorded.
        """
        if record.status != "ok" or not record.title:
            return False
        timestamp = updated_at or utc_now_iso()
        ru_title = (
            title_ru if title_ru is not None else translate_sr_to_ru(record.title)
        )
        cat_path_ru = translate_category_path(record.category_path)
        price_changed = False
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT price_rsd FROM catalog_items WHERE url = ?",
                (record.url,),
            ).fetchone()
            if (
                existing is not None
                and existing["price_rsd"] is not None
                and record.price_rsd is not None
                and abs(float(existing["price_rsd"]) - record.price_rsd) >= 0.01
            ):
                conn.execute(
                    """
                    INSERT INTO price_history (
                        url, title, old_price_rsd, new_price_rsd, changed_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        record.url,
                        record.title,
                        float(existing["price_rsd"]),
                        record.price_rsd,
                        timestamp,
                    ),
                )
                price_changed = True
            conn.execute(
                """
                INSERT INTO catalog_items (
                    url, canonical_key, title, full_title, title_ru, image_url,
                    category_path, price_rsd, old_price_rsd, currency, packaging,
                    source, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'lidl', ?)
                ON CONFLICT(url) DO UPDATE SET
                    canonical_key = excluded.canonical_key,
                    title = excluded.title,
                    full_title = excluded.full_title,
                    title_ru = excluded.title_ru,
                    image_url = excluded.image_url,
                    category_path = excluded.category_path,
                    price_rsd = excluded.price_rsd,
                    old_price_rsd = excluded.old_price_rsd,
                    currency = excluded.currency,
                    packaging = excluded.packaging,
                    updated_at = excluded.updated_at
                """,
                (
                    record.url,
                    canonical_key,
                    record.title,
                    record.full_title or record.title,
                    ru_title,
                    record.image_url,
                    cat_path_ru,
                    record.price_rsd,
                    record.old_price_rsd,
                    record.currency,
                    record.packaging,
                    timestamp,
                ),
            )
        return price_changed

    def list_catalog(
        self,
        search: str = "",
        category: str = "",
        sort: str = "default",
        limit: int = 250,
    ) -> list[CatalogItem]:
        """List active catalog items filtered by text, category, and sort order."""
        query = search.strip().lower()
        cat_filter = category.strip()
        clauses: list[str] = []
        params: list[object] = []
        if query:
            pattern = f"%{query}%"
            clauses.append(
                "(lower(title) LIKE ? OR lower(title_ru) LIKE ? "
                "OR lower(category_path) LIKE ? OR canonical_key LIKE ?)"
            )
            params.extend([pattern, pattern, pattern, pattern])
        if cat_filter:
            clauses.append("(category_path = ? OR category_path LIKE ?)")
            params.extend([cat_filter, f"{cat_filter} › %"])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        if sort == "price_asc":
            order_sql = "(price_rsd IS NULL) ASC, price_rsd ASC, title ASC"
        elif sort == "price_desc":
            order_sql = "(price_rsd IS NULL) ASC, price_rsd DESC, title ASC"
        else:
            order_sql = "(old_price_rsd IS NOT NULL) DESC, category_path ASC, title ASC"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT url, canonical_key, title, full_title, title_ru, image_url,
                       category_path, price_rsd, old_price_rsd, currency, packaging,
                       source, updated_at
                FROM catalog_items
                {where_sql}
                ORDER BY {order_sql}
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [
            CatalogItem(
                url=row["url"],
                canonical_key=row["canonical_key"],
                title=row["title"],
                full_title=row["full_title"],
                title_ru=row["title_ru"] or "",
                image_url=row["image_url"] or "",
                category_path=row["category_path"] or "",
                price_rsd=row["price_rsd"],
                old_price_rsd=row["old_price_rsd"],
                currency=row["currency"],
                packaging=row["packaging"],
                source=row["source"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def list_categories(self) -> list[tuple[str, int]]:
        """Return top-level translated catalog categories paired with item counts."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT category_path FROM catalog_items WHERE category_path != ''"
            ).fetchall()
        counts: dict[str, int] = {}
        for row in rows:
            top = str(row["category_path"]).split("›")[0].strip()
            if top:
                counts[top] = counts.get(top, 0) + 1
        return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))

    def list_price_changes(self, limit: int = 10) -> list[PriceChange]:
        """Return the most recent recorded price changes."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT url, title, old_price_rsd, new_price_rsd, changed_at
                FROM price_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            PriceChange(
                url=row["url"],
                title=row["title"],
                old_price_rsd=float(row["old_price_rsd"]),
                new_price_rsd=float(row["new_price_rsd"]),
                changed_at=row["changed_at"],
            )
            for row in rows
        ]

    def list_staples(self) -> list[StapleItem]:
        """List all manual Lidl staple fallback items."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT item_key, title, price_rsd, packaging, updated_at
                FROM staples
                ORDER BY item_key ASC
                """
            ).fetchall()
        return [
            StapleItem(
                item_key=row["item_key"],
                title=row["title"],
                price_rsd=float(row["price_rsd"]),
                packaging=row["packaging"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def upsert_staple(
        self,
        item_key: str,
        title: str,
        price_rsd: float,
        packaging: str = "",
    ) -> None:
        """Create or update a fallback staple entry."""
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO staples (item_key, title, price_rsd, packaging, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(item_key) DO UPDATE SET
                    title = excluded.title,
                    price_rsd = excluded.price_rsd,
                    packaging = excluded.packaging,
                    updated_at = excluded.updated_at
                """,
                (item_key.strip().lower(), title.strip(), price_rsd, packaging, now),
            )

    def list_gear(self) -> list[GearItem]:
        """List all kitchen equipment items ordered by category and name."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, category, constraints, available
                FROM gear
                ORDER BY category ASC, name ASC
                """
            ).fetchall()
        return [
            GearItem(
                id=row["id"],
                name=row["name"],
                category=row["category"],
                constraints=row["constraints"],
                available=bool(row["available"]),
            )
            for row in rows
        ]

    def set_gear_available(self, gear_id: str, available: bool) -> None:
        """Update availability state for a single equipment item."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE gear SET available = ? WHERE id = ?",
                (1 if available else 0, gear_id),
            )

    def upsert_gear(
        self,
        gear_id: str,
        name: str,
        category: str = "appliance",
        constraints: str = "",
        available: bool = True,
    ) -> None:
        """Create or update a kitchen equipment entry."""
        normalized_id = gear_id.strip().lower().replace(" ", "_")
        if not normalized_id or not name.strip():
            return
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO gear (id, name, category, constraints, available)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    category = excluded.category,
                    constraints = excluded.constraints,
                    available = excluded.available
                """,
                (
                    normalized_id,
                    name.strip(),
                    category.strip() or "appliance",
                    constraints.strip(),
                    1 if available else 0,
                ),
            )

    def delete_gear(self, gear_id: str) -> None:
        """Delete a kitchen equipment entry by ID."""
        with self._connect() as conn:
            conn.execute("DELETE FROM gear WHERE id = ?", (gear_id,))

    def list_hidden_recipe_ids(self) -> set[str]:
        """Return the set of recipe IDs currently hidden from the main menu."""
        with self._connect() as conn:
            rows = conn.execute("SELECT recipe_id FROM hidden_recipes").fetchall()
        return {str(row["recipe_id"]) for row in rows}

    def hide_recipe(self, recipe_id: str) -> None:
        """Mark a recipe as hidden without deleting it."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO hidden_recipes (recipe_id, hidden_at)
                VALUES (?, ?)
                """,
                (recipe_id, utc_now_iso()),
            )

    def unhide_recipe(self, recipe_id: str) -> None:
        """Restore a previously hidden recipe back to the main menu."""
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM hidden_recipes WHERE recipe_id = ?",
                (recipe_id,),
            )

    def list_inventory(self) -> list[InventoryItem]:
        """List all household inventory items ordered by key."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT item_key, name, qty, unit, expires_at, updated_at
                FROM inventory
                ORDER BY item_key ASC
                """
            ).fetchall()
        return [
            InventoryItem(
                item_key=row["item_key"],
                name=row["name"],
                qty=float(row["qty"]),
                unit=row["unit"],
                expires_at=row["expires_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def upsert_inventory(
        self,
        item_key: str,
        qty: float,
        unit: str,
        name: str | None = None,
        expires_at: str | None = None,
    ) -> None:
        """Insert or update an inventory entry, deleting it when quantity <= 0."""
        normalized_key = item_key.strip().lower().replace(" ", "_")
        if not normalized_key:
            return
        with self._connect() as conn:
            if qty <= 0:
                conn.execute(
                    "DELETE FROM inventory WHERE item_key = ?",
                    (normalized_key,),
                )
                return
            display_name = (
                name.strip()
                if name and name.strip()
                else normalized_key.replace("_", " ").title()
            )
            conn.execute(
                """
                INSERT INTO inventory (
                    item_key, name, qty, unit, expires_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(item_key) DO UPDATE SET
                    name = excluded.name,
                    qty = excluded.qty,
                    unit = excluded.unit,
                    expires_at = excluded.expires_at,
                    updated_at = excluded.updated_at
                """,
                (
                    normalized_key,
                    display_name,
                    qty,
                    unit.strip() or "pcs",
                    expires_at or None,
                    utc_now_iso(),
                ),
            )

    def delete_inventory(self, item_key: str) -> None:
        """Delete an inventory entry by its normalized key."""
        with self._connect() as conn:
            conn.execute("DELETE FROM inventory WHERE item_key = ?", (item_key,))

    def list_recipes(self) -> list[Recipe]:
        """List all stored recipes ordered by difficulty score and title."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, servings, prep_min, cook_min, difficulty_score,
                       required_gear_json, ingredients_json, steps_json, guide_ref
                FROM recipes
                ORDER BY difficulty_score ASC, title ASC
                """
            ).fetchall()
        recipes: list[Recipe] = []
        for row in rows:
            raw_ingredients = json.loads(row["ingredients_json"])
            ingredients = tuple(
                RecipeIngredient(
                    item_key=str(ing["item_key"]),
                    label=str(ing["label"]),
                    qty=float(ing["qty"]),
                    unit=str(ing["unit"]),
                    optional=bool(ing.get("optional", False)),
                    substitutes=tuple(str(s) for s in ing.get("substitutes", ())),
                )
                for ing in raw_ingredients
            )
            recipes.append(
                Recipe(
                    id=row["id"],
                    title=row["title"],
                    servings=int(row["servings"]),
                    prep_min=int(row["prep_min"]),
                    cook_min=int(row["cook_min"]),
                    difficulty_score=int(row["difficulty_score"]),
                    required_gear=tuple(json.loads(row["required_gear_json"])),
                    ingredients=ingredients,
                    steps=tuple(json.loads(row["steps_json"])),
                    guide_ref=row["guide_ref"],
                )
            )
        return recipes

    def record_sync_run(self, report: SyncReport) -> None:
        """Append a completed catalog sync summary record."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sync_runs (
                    total_urls, skipped_non_food, skipped_cached, fetched,
                    not_modified, active_count, failed_count, price_changes, finished_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.total_urls,
                    report.skipped_non_food,
                    report.skipped_cached,
                    report.fetched,
                    report.not_modified,
                    report.active_count,
                    report.failed_count,
                    report.price_changes,
                    report.finished_at,
                ),
            )

    def get_last_sync_run(self) -> SyncReport | None:
        """Return the most recent catalog sync report, if any."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT total_urls, skipped_non_food, skipped_cached, fetched,
                       not_modified, active_count, failed_count, price_changes,
                       finished_at
                FROM sync_runs
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        if row is None:
            return None
        return SyncReport(
            total_urls=int(row["total_urls"]),
            skipped_non_food=int(row["skipped_non_food"]),
            skipped_cached=int(row["skipped_cached"]),
            fetched=int(row["fetched"]),
            not_modified=int(row["not_modified"]),
            active_count=int(row["active_count"]),
            failed_count=int(row["failed_count"]),
            price_changes=int(row["price_changes"]),
            finished_at=row["finished_at"],
        )

    def replace_recipes(self, recipes: Sequence[Recipe]) -> None:
        """Upsert a batch of recipes inside a single transaction."""
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO recipes (
                    id, title, servings, prep_min, cook_min, difficulty_score,
                    required_gear_json, ingredients_json, steps_json, guide_ref
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    servings = excluded.servings,
                    prep_min = excluded.prep_min,
                    cook_min = excluded.cook_min,
                    difficulty_score = excluded.difficulty_score,
                    required_gear_json = excluded.required_gear_json,
                    ingredients_json = excluded.ingredients_json,
                    steps_json = excluded.steps_json,
                    guide_ref = excluded.guide_ref
                """,
                [self._recipe_to_row(r) for r in recipes],
            )
