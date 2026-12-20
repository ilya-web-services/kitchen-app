"""Incremental Lidl catalog sync orchestrator and snapshot importer."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from kitchen.catalog import build_canonical_key, is_non_food_url
from kitchen.config import Settings
from kitchen.db import KitchenRepository, utc_now_iso
from kitchen.lidl_client import fetch_product_page, fetch_sitemap_urls
from kitchen.models import ProductRecord, SyncReport, UrlState
from kitchen.nuxt_parser import parse_nuxt_product


def should_skip_url(
    state: UrlState | None,
    max_fail_count: int,
    recheck_failed_days: int,
    now: datetime | None = None,
) -> bool:
    """Determine whether a URL should be skipped based on cached failure state.

    Args:
        state: Previous crawl state for the URL, or None if unseen.
        max_fail_count: Consecutive failures required before skipping.
        recheck_failed_days: Days to wait before retrying a skipped URL.
        now: Optional current UTC datetime for deterministic testing.

    Returns:
        True if the URL should be skipped in the current sync cycle.
    """
    if state is None or state.fail_count < max_fail_count:
        return False
    current = now or datetime.now(UTC)
    try:
        checked_at = datetime.fromisoformat(state.last_checked_at)
    except ValueError:
        return False
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=UTC)
    return current - checked_at < timedelta(days=recheck_failed_days)


async def sync_catalog(
    repo: KitchenRepository,
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> SyncReport:
    """Run an incremental async sync from the Lidl Serbia sitemap into SQLite.

    Args:
        repo: Target repository for catalog items, crawl state, and history.
        settings: Sync configuration controlling concurrency and retry limits.
        transport: Optional custom httpx transport used for testing.

    Returns:
        Summary ``SyncReport`` for the completed run.
    """
    timeout = httpx.Timeout(15.0)
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        transport=transport,
    ) as client:
        all_urls = await fetch_sitemap_urls(client, settings.sitemap_url)
        food_urls = [url for url in all_urls if not is_non_food_url(url)]
        skipped_non_food = len(all_urls) - len(food_urls)

        existing_states = repo.get_url_states()
        now_dt = datetime.now(UTC)
        now_iso = now_dt.isoformat(timespec="seconds")

        to_fetch: list[str] = []
        skipped_cached = 0
        for url in food_urls:
            if should_skip_url(
                existing_states.get(url),
                settings.max_fail_count,
                settings.recheck_failed_days,
                now=now_dt,
            ):
                skipped_cached += 1
            else:
                to_fetch.append(url)

        semaphore = asyncio.Semaphore(settings.max_concurrency)
        not_modified = 0
        active_count = 0
        failed_count = 0
        price_changes = 0

        async def _worker(url: str) -> None:
            nonlocal not_modified, active_count, failed_count, price_changes
            previous = existing_states.get(url)
            async with semaphore:
                result = await fetch_product_page(
                    client,
                    url,
                    etag=previous.etag if previous else None,
                )
                if settings.request_delay_sec > 0:
                    await asyncio.sleep(settings.request_delay_sec)

            if result.not_modified:
                not_modified += 1
                repo.upsert_url_state(
                    UrlState(
                        url=url,
                        last_status=previous.last_status if previous else "ok",
                        last_ok_at=previous.last_ok_at if previous else None,
                        fail_count=0,
                        etag=previous.etag if previous else result.etag,
                        last_checked_at=now_iso,
                    )
                )
                return

            if result.error or result.html is None:
                failed_count += 1
                repo.upsert_url_state(
                    UrlState(
                        url=url,
                        last_status="fetch_error",
                        last_ok_at=previous.last_ok_at if previous else None,
                        fail_count=(previous.fail_count if previous else 0) + 1,
                        etag=previous.etag if previous else None,
                        last_checked_at=now_iso,
                    )
                )
                return

            record = parse_nuxt_product(result.html, url)
            if record.status == "ok" and record.title:
                active_count += 1
                canonical_key = build_canonical_key(record.title)
                if repo.upsert_catalog_record(record, canonical_key, now_iso):
                    price_changes += 1
                repo.upsert_url_state(
                    UrlState(
                        url=url,
                        last_status="ok",
                        last_ok_at=now_iso,
                        fail_count=0,
                        etag=result.etag,
                        last_checked_at=now_iso,
                    )
                )
            elif record.status == "non_food":
                failed_count += 1
                repo.upsert_url_state(
                    UrlState(
                        url=url,
                        last_status="non_food",
                        last_ok_at=None,
                        fail_count=settings.max_fail_count,
                        etag=result.etag,
                        last_checked_at=now_iso,
                    )
                )
            else:
                failed_count += 1
                repo.upsert_url_state(
                    UrlState(
                        url=url,
                        last_status=record.status,
                        last_ok_at=previous.last_ok_at if previous else None,
                        fail_count=(previous.fail_count if previous else 0) + 1,
                        etag=result.etag,
                        last_checked_at=now_iso,
                    )
                )

        await asyncio.gather(*(_worker(url) for url in to_fetch))

    report = SyncReport(
        total_urls=len(all_urls),
        skipped_non_food=skipped_non_food,
        skipped_cached=skipped_cached,
        fetched=len(to_fetch),
        not_modified=not_modified,
        active_count=active_count,
        failed_count=failed_count,
        price_changes=price_changes,
        finished_at=utc_now_iso(),
    )
    repo.record_sync_run(report)
    return report


def import_snapshot_file(repo: KitchenRepository, path: Path) -> tuple[int, int]:
    """Import an existing prototype ``lidl_food.json`` snapshot into SQLite.

    Args:
        repo: Target repository to populate.
        path: Path to a JSON array of scraped product dicts.

    Returns:
        Tuple of ``(active_imported, failed_recorded)`` counts.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    now_iso = utc_now_iso()
    active = 0
    failed = 0
    for row in payload:
        url = str(row.get("url", "")).strip()
        if not url or is_non_food_url(url):
            continue
        status = str(row.get("status", "unknown"))
        title = row.get("title")
        if status == "ok" and isinstance(title, str) and title.strip():
            raw_price = row.get("price_rsd")
            raw_old = row.get("old_price_rsd")
            record = ProductRecord(
                url=url,
                status="ok",
                title=title.strip(),
                full_title=(
                    str(row["full_title"]).strip()
                    if row.get("full_title")
                    else title.strip()
                ),
                price_rsd=float(raw_price)
                if isinstance(raw_price, int | float)
                else None,
                old_price_rsd=float(raw_old)
                if isinstance(raw_old, int | float)
                else None,
                currency=str(row.get("currency") or "RSD"),
                packaging=(
                    str(row["packaging"]).strip() if row.get("packaging") else None
                ),
            )
            repo.upsert_catalog_record(record, build_canonical_key(title), now_iso)
            repo.upsert_url_state(
                UrlState(
                    url=url,
                    last_status="ok",
                    last_ok_at=now_iso,
                    fail_count=0,
                    etag=None,
                    last_checked_at=now_iso,
                )
            )
            active += 1
        else:
            repo.upsert_url_state(
                UrlState(
                    url=url,
                    last_status=status,
                    last_ok_at=None,
                    fail_count=1,
                    etag=None,
                    last_checked_at=now_iso,
                )
            )
            failed += 1
    return active, failed
