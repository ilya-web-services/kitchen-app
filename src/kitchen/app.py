"""FastAPI application factory and HTTP route handlers."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from kitchen.config import Settings
from kitchen.db import KitchenRepository
from kitchen.models import DashboardStats
from kitchen.planner import build_shopping_list, recommend_recipes
from kitchen.sync import import_snapshot_file, sync_catalog

_VALID_TABS = {"menu", "pantry", "catalog"}


def _safe_tab(tab: str | None) -> str:
    """Return a valid tab identifier, defaulting to ``menu``."""
    return tab if tab in _VALID_TABS else "menu"


def _wants_json(request: Request) -> bool:
    """Return True when the client expects JSON instead of an HTML redirect."""
    return request.headers.get(
        "x-requested-with"
    ) == "fetch" or "application/json" in request.headers.get("accept", "")


def _format_rsd(value: float | None) -> str:
    """Format a numeric RSD price concisely without redundant decimals."""
    if value is None:
        return "—"
    rounded = round(value, 2)
    if rounded.is_integer():
        return f"{int(rounded):,} RSD".replace(",", " ")
    return f"{rounded:,.2f} RSD".replace(",", " ")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the Kitchen FastAPI application.

    Args:
        settings: Optional Settings override; defaults to environment config.

    Returns:
        Configured FastAPI application instance.
    """
    cfg = settings or Settings.from_env()
    repo = KitchenRepository(cfg.db_path)
    sync_lock = asyncio.Lock()
    templates = Jinja2Templates(directory=str(cfg.templates_dir))
    templates.env.filters["rsd"] = _format_rsd

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
        """Initialize schema and seed catalog from local snapshot if empty."""
        repo.init_schema()
        snapshot_path = Path("data/lidl_food.json")
        if snapshot_path.exists() and not repo.list_catalog(limit=1):
            import_snapshot_file(repo, snapshot_path)
        yield

    app = FastAPI(title="Kitchen", lifespan=lifespan)
    app.state.repo = repo
    app.state.settings = cfg

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Return a minimal liveness probe response."""
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse)
    def index(
        request: Request,
        tab: str | None = Query("menu"),
        q: str = Query(""),
        cat: str = Query(""),
        sort: str = Query("default"),
        show: str = Query(""),
        mf: str = Query("all"),
        mq: str = Query(""),
        selected: list[str] = Query(default=[]),  # noqa: B008
        notice: str = Query(""),
    ) -> HTMLResponse:
        """Render the main Kitchen planner dashboard."""
        active_tab = _safe_tab(tab)
        show_hidden = show == "hidden"
        catalog_sort = (
            sort if sort in {"default", "price_asc", "price_desc"} else "default"
        )
        menu_filter = (
            mf if mf in {"all", "ready", "1", "2", "3", "fast", "chicken"} else "all"
        )
        menu_query = mq.strip().casefold()
        catalog_all = repo.list_catalog(limit=1000)
        catalog_view = (
            repo.list_catalog(search=q, category=cat, sort=catalog_sort, limit=300)
            if (q or cat or catalog_sort != "default")
            else catalog_all
        )
        categories = repo.list_categories()
        staples = repo.list_staples()
        gear = repo.list_gear()
        inventory = repo.list_inventory()
        recipes = repo.list_recipes()
        hidden_ids = repo.list_hidden_recipe_ids()
        base_recipes = (
            [r for r in recipes if r.id in hidden_ids]
            if show_hidden
            else [r for r in recipes if r.id not in hidden_ids]
        )
        all_grouped = recommend_recipes(
            base_recipes, gear, inventory, catalog_all, staples
        )
        all_recs = [rec for tier in (1, 2, 3) for rec in all_grouped[tier]]
        ready_recipes = sum(1 for rec in all_recs if not rec.missing)

        grouped: dict[int, list[object]] = {1: [], 2: [], 3: []}
        for tier in (1, 2, 3):
            for rec in all_grouped[tier]:
                if menu_filter == "ready" and rec.missing:
                    continue
                if menu_filter in {"1", "2", "3"} and str(tier) != menu_filter:
                    continue
                if (
                    menu_filter == "fast"
                    and (rec.recipe.prep_min + rec.recipe.cook_min) > 20
                ):
                    continue
                if menu_filter == "chicken" and not any(
                    "chicken" in ing.item_key for ing in rec.recipe.ingredients
                ):
                    continue
                if menu_query:
                    haystack = " ".join(
                        [
                            rec.recipe.title.casefold(),
                            *(ing.label.casefold() for ing in rec.recipe.ingredients),
                        ]
                    )
                    if menu_query not in haystack:
                        continue
                grouped[tier].append(rec)

        menu_counts = {
            "all": len(all_recs),
            "ready": ready_recipes,
            "1": len(all_grouped[1]),
            "2": len(all_grouped[2]),
            "3": len(all_grouped[3]),
            "fast": sum(
                1
                for rec in all_recs
                if (rec.recipe.prep_min + rec.recipe.cook_min) <= 20
            ),
            "chicken": sum(
                1
                for rec in all_recs
                if any("chicken" in ing.item_key for ing in rec.recipe.ingredients)
            ),
        }

        grouped: dict[int, list[object]] = {1: [], 2: [], 3: []}
        for tier in (1, 2, 3):
            for rec in all_grouped[tier]:
                if menu_filter == "ready" and rec.missing:
                    continue
                if menu_filter in {"1", "2", "3"} and str(tier) != menu_filter:
                    continue
                if (
                    menu_filter == "fast"
                    and (rec.recipe.prep_min + rec.recipe.cook_min) > 20
                ):
                    continue
                if menu_filter == "chicken" and not any(
                    "chicken" in ing.item_key for ing in rec.recipe.ingredients
                ):
                    continue
                if menu_query:
                    haystack = " ".join(
                        [
                            rec.recipe.title.casefold(),
                            *(ing.label.casefold() for ing in rec.recipe.ingredients),
                        ]
                    )
                    if menu_query not in haystack:
                        continue
                grouped[tier].append(rec)

        menu_counts = {
            "all": len(all_recs),
            "ready": ready_recipes,
            "1": len(all_grouped[1]),
            "2": len(all_grouped[2]),
            "3": len(all_grouped[3]),
            "fast": sum(
                1
                for rec in all_recs
                if (rec.recipe.prep_min + rec.recipe.cook_min) <= 20
            ),
            "chicken": sum(
                1
                for rec in all_recs
                if any("chicken" in ing.item_key for ing in rec.recipe.ingredients)
            ),
        }

        selected_recs = [rec for rec in all_recs if rec.recipe.id in set(selected)]
        shopping_lines, shopping_total = build_shopping_list(selected_recs)

        stats = DashboardStats(
            active_catalog=len(catalog_all),
            promo_count=sum(
                1 for item in catalog_all if item.old_price_rsd is not None
            ),
            staple_count=len(staples),
            inventory_count=len(inventory),
            available_gear=sum(1 for item in gear if item.available),
            recipe_count=len(recipes),
            ready_recipes=ready_recipes,
        )

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "active_tab": active_tab,
                "stats": stats,
                "grouped": grouped,
                "gear": gear,
                "inventory": inventory,
                "staples": staples,
                "catalog": catalog_view,
                "categories": categories,
                "active_category": cat,
                "catalog_sort": catalog_sort,
                "translate_catalog": cfg.translate_catalog,
                "show_hidden": show_hidden,
                "hidden_count": len(hidden_ids),
                "menu_filter": menu_filter,
                "menu_query": mq,
                "menu_counts": menu_counts,
                "search_query": q,
                "selected_ids": set(selected),
                "shopping_lines": shopping_lines,
                "shopping_total": shopping_total,
                "last_sync": repo.get_last_sync_run(),
                "price_changes": repo.list_price_changes(limit=8),
                "notice": notice,
                "is_syncing": sync_lock.locked(),
            },
        )

    @app.post("/sync")
    async def run_sync(request: Request) -> Response:
        """Trigger an incremental async Lidl catalog sync."""
        if sync_lock.locked():
            if _wants_json(request):
                return JSONResponse(
                    {"status": "busy", "message": "Синхронизация уже идёт"},
                    status_code=409,
                )
            return RedirectResponse(
                url="/?tab=catalog&notice=Синхронизация+уже+выполняется",
                status_code=303,
            )

        async with sync_lock:
            try:
                report = await sync_catalog(repo, cfg)
            except Exception as exc:
                if _wants_json(request):
                    return JSONResponse(
                        {"status": "error", "message": str(exc)},
                        status_code=502,
                    )
                return RedirectResponse(
                    url="/?tab=catalog&notice=Ошибка+синхронизации.+Проверьте+сеть.",
                    status_code=303,
                )

        message = (
            f"Обновлено {report.active_count} товаров "
            f"(пропущено из кэша: {report.skipped_cached}, "
            f"изменений цен: {report.price_changes})"
        )
        if _wants_json(request):
            return JSONResponse({"status": "ok", "message": message})
        return RedirectResponse(
            url=f"/?tab=catalog&notice={message.replace(' ', '+')}",
            status_code=303,
        )

    @app.post("/inventory")
    def upsert_inventory_route(
        item_key: str = Form(...),
        qty: float = Form(...),
        unit: str = Form("pcs"),
        name: str = Form(""),
        expires_at: str = Form(""),
    ) -> RedirectResponse:
        """Add or update an inventory item from the pantry form."""
        repo.upsert_inventory(
            item_key=item_key,
            qty=qty,
            unit=unit,
            name=name or None,
            expires_at=expires_at or None,
        )
        return RedirectResponse(url="/?tab=pantry", status_code=303)

    @app.post("/inventory/{item_key}/delete")
    def delete_inventory_route(item_key: str) -> RedirectResponse:
        """Remove an item from the household inventory."""
        repo.delete_inventory(item_key)
        return RedirectResponse(url="/?tab=pantry", status_code=303)

    @app.post("/gear")
    def upsert_gear_route(
        gear_id: str = Form(...),
        name: str = Form(...),
        category: str = Form("appliance"),
        constraints: str = Form(""),
        available: str = Form("1"),
    ) -> RedirectResponse:
        """Create or update a kitchen equipment item from the pantry form."""
        repo.upsert_gear(
            gear_id=gear_id,
            name=name,
            category=category,
            constraints=constraints,
            available=available == "1",
        )
        return RedirectResponse(url="/?tab=pantry", status_code=303)

    @app.post("/gear/{gear_id}/toggle")
    def toggle_gear_route(
        gear_id: str,
        available: str = Form("0"),
    ) -> RedirectResponse:
        """Toggle availability for a kitchen equipment entry."""
        repo.set_gear_available(gear_id, available == "1")
        return RedirectResponse(url="/?tab=pantry", status_code=303)

    @app.post("/gear/{gear_id}/delete")
    def delete_gear_route(gear_id: str) -> RedirectResponse:
        """Remove a kitchen equipment entry."""
        repo.delete_gear(gear_id)
        return RedirectResponse(url="/?tab=pantry", status_code=303)

    @app.post("/recipes/{recipe_id}/hide")
    def hide_recipe_route(recipe_id: str) -> RedirectResponse:
        """Hide a recipe from the main menu view."""
        repo.hide_recipe(recipe_id)
        return RedirectResponse(url="/?tab=menu", status_code=303)

    @app.post("/recipes/{recipe_id}/unhide")
    def unhide_recipe_route(recipe_id: str) -> RedirectResponse:
        """Restore a hidden recipe back to the main menu view."""
        repo.unhide_recipe(recipe_id)
        return RedirectResponse(url="/?tab=menu&show=hidden", status_code=303)

    @app.get("/api/menu")
    def api_menu() -> dict[str, object]:
        """Return machine-readable menu recommendations grouped by tier."""
        grouped = recommend_recipes(
            repo.list_recipes(),
            repo.list_gear(),
            repo.list_inventory(),
            repo.list_catalog(limit=1000),
            repo.list_staples(),
        )
        return {
            str(tier): [
                {
                    "id": rec.recipe.id,
                    "title": rec.recipe.title,
                    "coverage_ratio": round(rec.coverage_ratio, 3),
                    "estimated_cost_rsd": rec.estimated_cost_rsd,
                    "missing": [line.item_key for line in rec.missing],
                }
                for rec in items
            ]
            for tier, items in grouped.items()
        }

    return app
