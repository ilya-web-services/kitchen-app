"""Command-line interface for catalog sync, menu preview, and inventory edits."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from kitchen.config import Settings
from kitchen.db import KitchenRepository
from kitchen.planner import recommend_recipes
from kitchen.sync import import_snapshot_file, sync_catalog


def _cmd_sync(repo: KitchenRepository, settings: Settings) -> None:
    """Execute an incremental Lidl catalog sync and print the summary."""
    report = asyncio.run(sync_catalog(repo, settings))
    print(
        f"Total: {report.total_urls} | Non-food skipped: {report.skipped_non_food} | "
        f"Cached skipped: {report.skipped_cached} | Fetched: {report.fetched}"
    )
    print(
        f"Active: {report.active_count} | Failed: {report.failed_count} | "
        f"Not modified: {report.not_modified} | Price changes: {report.price_changes}"
    )


def _cmd_menu(repo: KitchenRepository) -> None:
    """Print ranked recipe recommendations grouped by difficulty tier."""
    grouped = recommend_recipes(
        repo.list_recipes(),
        repo.list_gear(),
        repo.list_inventory(),
        repo.list_catalog(limit=1000),
        repo.list_staples(),
    )
    labels = {
        1: "Уровень 1 · Базовый",
        2: "Уровень 2 · Средний",
        3: "Уровень 3 · Продвинутый",
    }
    for tier in (1, 2, 3):
        print(f"\n{labels[tier]}")
        for rec in grouped[tier]:
            pct = int(rec.coverage_ratio * 100)
            missing = ", ".join(line.label for line in rec.missing) or "можно готовить"
            print(
                f"  - {rec.recipe.title} [{pct}% | +{rec.estimated_cost_rsd:.0f} RSD] "
                f"— {missing}"
            )


def _cmd_inventory_set(
    repo: KitchenRepository,
    item_key: str,
    qty: float,
    unit: str,
) -> None:
    """Set quantity for a single household inventory item."""
    repo.upsert_inventory(item_key=item_key, qty=qty, unit=unit)
    print(f"Updated {item_key}: {qty} {unit}")


def _cmd_import_snapshot(repo: KitchenRepository, path: Path) -> None:
    """Import an existing ``lidl_food.json`` snapshot into SQLite."""
    active, failed = import_snapshot_file(repo, path)
    print(f"Imported {active} active items and {failed} non-ok URL states from {path}")


def main(argv: list[str] | None = None) -> None:
    """Parse CLI arguments and dispatch the requested command."""
    parser = argparse.ArgumentParser(
        prog="kitchen",
        description="Home kitchen planner and Lidl catalog manager.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync-catalog", help="Run incremental Lidl catalog sync.")
    sub.add_parser("menu", help="Display ranked menu grouped by difficulty.")

    inv = sub.add_parser("inventory-set", help="Set quantity for an inventory item.")
    inv.add_argument("item_key")
    inv.add_argument("qty", type=float)
    inv.add_argument("unit", nargs="?", default="pcs")

    imp = sub.add_parser(
        "import-snapshot",
        help="Import a legacy lidl_food.json snapshot into SQLite.",
    )
    imp.add_argument("path", type=Path)

    args = parser.parse_args(argv)
    settings = Settings.from_env()
    repo = KitchenRepository(settings.db_path)
    repo.init_schema()

    if args.command == "sync-catalog":
        _cmd_sync(repo, settings)
    elif args.command == "menu":
        _cmd_menu(repo)
    elif args.command == "inventory-set":
        _cmd_inventory_set(repo, args.item_key, args.qty, args.unit)
    elif args.command == "import-snapshot":
        _cmd_import_snapshot(repo, args.path)


if __name__ == "__main__":
    main()
