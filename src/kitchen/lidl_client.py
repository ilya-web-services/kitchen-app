"""Async HTTP client for fetching Lidl Serbia sitemap and product pages."""

from __future__ import annotations

import asyncio
import gzip
from dataclasses import dataclass

import httpx

from kitchen.catalog import extract_product_urls

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
    ),
    "Accept-Language": "sr-RS,sr;q=0.9,en;q=0.8",
}


@dataclass(frozen=True)
class FetchResult:
    """Result of fetching a single Lidl product page.

    Attributes:
        url: Requested product URL.
        html: Decoded HTML body when HTTP 200 was returned.
        etag: HTTP ETag header when provided by the server.
        not_modified: True when the server returned HTTP 304.
        error: True when all retry attempts failed.
    """

    url: str
    html: str | None = None
    etag: str | None = None
    not_modified: bool = False
    error: bool = False


async def fetch_sitemap_urls(
    client: httpx.AsyncClient,
    sitemap_url: str,
) -> list[str]:
    """Download and extract unique product URLs from a gzipped XML sitemap.

    Args:
        client: Active async HTTP client.
        sitemap_url: URL pointing to ``product_sitemap.xml.gz`` or plain XML.

    Returns:
        Deduplicated list of Lidl product URLs.
    """
    response = await client.get(sitemap_url, headers=DEFAULT_HEADERS)
    response.raise_for_status()
    raw_bytes = response.content
    if raw_bytes[:2] == b"\x1f\x8b":
        raw_bytes = gzip.decompress(raw_bytes)
    text = raw_bytes.decode("utf-8", errors="ignore")
    return extract_product_urls(text)


async def fetch_product_page(
    client: httpx.AsyncClient,
    url: str,
    etag: str | None = None,
    retries: int = 2,
    backoff_sec: float = 1.0,
) -> FetchResult:
    """Fetch a single product page with conditional ETag and retry backoff.

    Args:
        client: Active async HTTP client.
        url: Lidl product URL to fetch.
        etag: Optional previously saved ETag for ``If-None-Match``.
        retries: Maximum retry attempts after an initial failure.
        backoff_sec: Base backoff delay in seconds multiplied by attempt number.

    Returns:
        A ``FetchResult`` describing HTML body, HTTP 304, or failure.
    """
    headers = dict(DEFAULT_HEADERS)
    if etag:
        headers["If-None-Match"] = etag

    for attempt in range(retries + 1):
        try:
            response = await client.get(url, headers=headers)
            if response.status_code == 304:
                return FetchResult(url=url, etag=etag, not_modified=True)
            if response.status_code >= 400:
                if attempt == retries:
                    return FetchResult(url=url, error=True)
                await asyncio.sleep(backoff_sec * (attempt + 1))
                continue
            return FetchResult(
                url=url,
                html=response.text,
                etag=response.headers.get("etag"),
            )
        except (httpx.HTTPError, UnicodeDecodeError):
            if attempt == retries:
                return FetchResult(url=url, error=True)
            await asyncio.sleep(backoff_sec * (attempt + 1))
    return FetchResult(url=url, error=True)
