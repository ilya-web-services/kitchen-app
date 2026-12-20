# Kitchen App

Home kitchen planner with incremental Lidl Serbia catalog sync, SQLite WAL persistence, inventory & gear tracking, deterministic menu recommendations, and a calm server-rendered web UI.

---

## Architecture

```text
src/kitchen/
├── __init__.py
├── app.py             # FastAPI factory, lifespan, and HTTP routes
├── catalog.py         # Non-food URL filtering and canonical key normalization
├── cli.py             # CLI entrypoint (sync-catalog, menu, inventory-set, seed-import)
├── config.py          # Environment-backed Settings dataclass
├── db.py              # SQLite WAL repository for catalog, state, gear, inventory, recipes
├── lidl_client.py     # Async httpx client with sitemap gzip decoding, semaphore & etag
├── main.py            # ASGI entrypoint (kitchen.main:app)
├── models.py          # Immutable domain dataclasses
├── nuxt_parser.py     # Pure __NUXT_DATA__ product payload extractor
├── planner.py         # Deterministic gear gate, inventory matching, and RSD basket planner
├── seed.py            # Curated default gear, staples, and 12 recipes
├── sync.py            # Incremental catalog sync orchestrator with price-diff tracking
└── templates/
    └── index.html     # Server-rendered home server dashboard UI
```

---

## Prerequisites

- Python **3.12+**
- [`uv`](https://docs.astral.sh/uv/)

---

## Running Locally

1. **Install dependencies**

   ```zsh
   uv sync
   ```

2. **Start the web dashboard**

   ```zsh
   uv run uvicorn kitchen.main:app --reload
   ```

   Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

3. **Optional CLI commands**

   ```zsh
   uv run kitchen sync-catalog
   uv run kitchen menu
   uv run kitchen inventory-set eggs 6 pcs
   uv run kitchen import-snapshot data/lidl_food.json
   ```

---

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `DB_PATH` | `data/kitchen.db` | Path to the SQLite database file |
| `LIDL_SITEMAP_URL` | `https://www.lidl.rs/p/export/RS/sr/product_sitemap.xml.gz` | Lidl Serbia sitemap URL |
| `MAX_CONCURRENCY` | `5` | Concurrent product requests during sync |
| `REQUEST_DELAY_SEC` | `0.2` | Delay between requests per worker |
| `MAX_FAIL_COUNT` | `3` | Consecutive failures before skipping a URL |
| `RECHECK_FAILED_DAYS` | `7` | Days before retrying a skipped URL |

---

## Docker

```zsh
docker build -t kitchen-app:local .
docker run -d --name kitchen-app -p 8000:8000 -v kitchen-data:/data kitchen-app:local
```

---

## Development & Verification

```zsh
uv run ruff format --check .
uv run ruff check .
uv run ty check
uv run pytest -v
```
