"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SITEMAP_URL = "https://www.lidl.rs/p/export/RS/sr/product_sitemap.xml.gz"


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for the Kitchen application.

    Attributes:
        db_path: Filesystem path to the SQLite database file.
        sitemap_url: URL of the gzipped Lidl Serbia product sitemap.
        max_concurrency: Maximum concurrent HTTP requests during catalog sync.
        request_delay_sec: Delay in seconds applied per worker between requests.
        max_fail_count: Consecutive failures before a URL is temporarily skipped.
        recheck_failed_days: Days before retrying a previously skipped URL.
        translate_catalog: Whether to show Russian product title translations
            in the catalog UI.
        templates_dir: Directory containing Jinja2 HTML templates.
    """

    db_path: Path = Path("data/kitchen.db")
    sitemap_url: str = DEFAULT_SITEMAP_URL
    max_concurrency: int = 5
    request_delay_sec: float = 0.2
    max_fail_count: int = 3
    recheck_failed_days: int = 7
    translate_catalog: bool = False
    templates_dir: Path = Path(__file__).resolve().parent / "templates"

    @classmethod
    def from_env(cls) -> Settings:
        """Create a Settings instance from process environment variables.

        Returns:
            A populated Settings object with defaults for unset variables.
        """
        return cls(
            db_path=Path(os.getenv("DB_PATH", "data/kitchen.db")),
            sitemap_url=os.getenv("LIDL_SITEMAP_URL", DEFAULT_SITEMAP_URL),
            max_concurrency=max(1, int(os.getenv("MAX_CONCURRENCY", "5"))),
            request_delay_sec=max(0.0, float(os.getenv("REQUEST_DELAY_SEC", "0.2"))),
            max_fail_count=max(1, int(os.getenv("MAX_FAIL_COUNT", "3"))),
            recheck_failed_days=max(1, int(os.getenv("RECHECK_FAILED_DAYS", "7"))),
            translate_catalog=os.getenv("TRANSLATE_CATALOG", "0").lower()
            in {"1", "true", "yes", "on"},
        )
