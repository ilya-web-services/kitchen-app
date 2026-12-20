import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from kitchen.config import Settings
from kitchen.db import KitchenRepository
from kitchen.models import ProductRecord, UrlState
from kitchen.sync import should_skip_url, sync_catalog


def _product_html(title: str, price: float) -> str:
    payload = [
        {"title": 1, "price": 2},
        title,
        {"price": 3, "currencyCode": 4, "packaging": 5},
        price,
        "RSD",
        {"text": 6},
        "500 g",
    ]
    return f'<script id="__NUXT_DATA__">{json.dumps(payload)}</script>'


def test_should_skip_url_respects_fail_threshold_and_ttl() -> None:
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    recent = UrlState(
        url="https://www.lidl.rs/p/dead/p1",
        last_status="no_title",
        last_ok_at=None,
        fail_count=3,
        etag=None,
        last_checked_at=(now - timedelta(days=2)).isoformat(),
    )
    expired = UrlState(
        url="https://www.lidl.rs/p/dead/p2",
        last_status="no_title",
        last_ok_at=None,
        fail_count=3,
        etag=None,
        last_checked_at=(now - timedelta(days=10)).isoformat(),
    )
    assert should_skip_url(recent, max_fail_count=3, recheck_failed_days=7, now=now)
    assert not should_skip_url(
        expired, max_fail_count=3, recheck_failed_days=7, now=now
    )


def test_sync_catalog_incremental_and_price_diff(tmp_path: Path) -> None:
    db_path = tmp_path / "kitchen.db"
    repo = KitchenRepository(db_path)
    repo.init_schema()

    live_url = "https://www.lidl.rs/p/pasta-penne/p1"
    dead_url = "https://www.lidl.rs/p/old-item/p2"
    non_food_url = "https://www.lidl.rs/p/parkside-alat/p3"

    repo.upsert_catalog_record(
        ProductRecord(
            url=live_url,
            status="ok",
            title="Pasta Penne",
            price_rsd=120.0,
        ),
        canonical_key="pasta_penne",
    )
    repo.upsert_url_state(
        UrlState(
            url=dead_url,
            last_status="no_title",
            last_ok_at=None,
            fail_count=5,
            etag=None,
            last_checked_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
    )

    sitemap = (
        f"<urlset><url><loc>{live_url}</loc></url>"
        f"<url><loc>{dead_url}</loc></url>"
        f"<url><loc>{non_food_url}</loc></url></urlset>"
    )
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if str(request.url).endswith("sitemap.xml.gz"):
            return httpx.Response(200, text=sitemap)
        if str(request.url) == live_url:
            return httpx.Response(
                200,
                text=_product_html("Pasta Penne", 149.99),
                headers={"etag": '"v2"'},
            )
        return httpx.Response(404)

    settings = Settings(
        db_path=db_path,
        sitemap_url="https://www.lidl.rs/p/export/RS/sr/product_sitemap.xml.gz",
        max_concurrency=2,
        request_delay_sec=0.0,
        max_fail_count=3,
        recheck_failed_days=7,
    )

    report = asyncio.run(
        sync_catalog(repo, settings, transport=httpx.MockTransport(handler))
    )

    assert report.total_urls == 3
    assert report.skipped_non_food == 1
    assert report.skipped_cached == 1
    assert report.fetched == 1
    assert report.active_count == 1
    assert report.price_changes == 1
    assert dead_url not in requested
    assert non_food_url not in requested
    changes = repo.list_price_changes()
    assert len(changes) == 1
    assert changes[0].old_price_rsd == 120.0
    assert changes[0].new_price_rsd == 149.99
