# revapi — Voyager/SDUI reverse engineering for LinkedIn profile scraping

This folder has three sub-packages with distinct lifecycles:

| Sub-package | Lifecycle | Purpose |
|---|---|---|
| `revapi/research/` | Offline, occasional | Capture & analyze the actual API responses that LinkedIn makes. Used to build the runtime layer. |
| `revapi/api/` | Runtime, on every request | Voyager REST + GraphQL + SDUI client with auto-refresh. |
| `revapi/db/` | Runtime, on every request | SQLAlchemy-based persistence (SQLite for dev, Postgres for prod). |

## Directory layout

```
revapi/
├── README.md                   ◀── this file
│
├── research/                   ◀── offline, one-shot
│   ├── README.md
│   ├── introspect.py           Playwright network listener (raw capture)
│   ├── capture_one.py          Single detail-route capture
│   ├── run_captures.py         12-route orchestrator
│   ├── probe_components.py     Part 2/3/4/6 SDUI component probe
│   ├── redact.py               Strip credentials from captures
│   ├── routes.py               13 detail routes + 2 warmups + 6 probes
│   ├── field-to-endpoint-map.md  Field × Endpoint reference (docs)
│   ├── predicted-endpoints.md  12 detail routes × predicted endpoints (docs)
│   ├── header-requirements.md  Cookies, csrf-token, headers (docs)
│   ├── capture-order.md        Recommended 15-step order (docs)
│   └── captures/               Empirical captures (redacted JSON)
│       ├── deepammali/
│       └── shellybiswas/
│
├── api/                        ◀── runtime
│   ├── __init__.py
│   ├── client.py               VoyagerClient (REST + GraphQL + SDUI)
│   ├── endpoints.py            URL builders per field
│   ├── graphql.py              queryId registry + GraphQL invoker
│   ├── sdui.py                 SDUI component invoker
│   ├── parsers.py              Voyager/SDUI JSON → ProfileData values
│   ├── field_map.py            FieldStrategy registry (FIELDS list)
│   ├── refresh.py              Auto-refresh on 403/404
│   ├── registry.py             QueryIdRegistry (DB-backed)
│   ├── exceptions.py           VoyagerError, AuthError, NotFoundError, ...
│   └── README.md
│
└── db/                         ◀── persistence
    ├── __init__.py
    ├── schema.py               SQLAlchemy 2.0 models (14 tables)
    ├── profile_storage.py      ProfileStorage (SQLite + Postgres)
    ├── alembic.ini
    ├── migrations/
    │   ├── env.py              Alembic env (reads DATABASE_URL)
    │   ├── script.py.mako
    │   └── versions/
    │       └── 0001_initial.py
    └── README.md
```

## How the three layers relate

```
User → app.py (existing)
   │
   ▼
engine/scraper/scraper_v2.py::scrape_profile(url)
   │
   │ for field in revapi.api.field_map.FIELDS:
   │     try:
   │         value = field.fetch(client, registry, page, vanity)  ← revapi/api
   │     except 403/404:
   │         revapi.api.refresh.handle_403(...)                   ← revapi/api
   │     on all-strategies-failed:
   │         field.dom_fallback(page, profile)                   ← engine/scraper/extractors
   │
   ▼
ProfileData
   │
   ▼
revapi.db.profile_storage.ProfileStorage.save(...)               ← revapi/db
   │
   ▼
SQLite (dev) or Postgres (prod)
```

The `research/` layer is **not** in the runtime path. It is the atelier where the
`api/` layer's strategies are designed and verified.

## Quick start

```bash
# 1. Apply migrations (creates the schema)
DATABASE_URL=sqlite:///data/profiles.db alembic upgrade head

# 2. Run a capture to populate research/ (one-time, with your cookies)
python -m revapi.research.run_captures --vanities deepammali,shellybiswas

# 3. Use the new hybrid scraper in your app
python -c "
from revapi.db import make_storage
from revapi.api import QueryIdRegistry
from scraper.scraper_v2 import HybridLinkedInScraper

storage = make_storage('sqlite:///data/profiles.db')
reg = QueryIdRegistry(storage.make_query_id_registry())
scraper = HybridLinkedInScraper(storage=storage, query_id_registry=reg)
result = scraper.scrape_profile('https://www.linkedin.com/in/williamhgates/')
print(result.profile.to_dict())
"
```

## Database configuration

Set `DATABASE_URL` to switch backends:

| URL | Backend |
|---|---|
| `sqlite:///data/profiles.db` (default) | file-based SQLite (dev) |
| `sqlite:///:memory:` | in-memory SQLite (tests) |
| `postgresql://user:pass@host:5432/dbname` | Postgres (prod) |

Both backends share the same `ProfileStorage` interface. The `query_id_registry`
table is created in either backend automatically.

## Auto-refresh

When a GraphQL call returns 403 or 404 (LinkedIn rotated a queryId), the runtime
automatically:

1. Captures traffic to a known warmup URL
2. Extracts the new queryId for the affected family
3. Updates `query_id_registry` in the DB
4. Retries the original call
5. Falls back to DOM extraction if retry also fails

The user pays for ~2-5s of additional latency during a refresh, but never sees
a 403. The new queryId is persisted to the DB, so subsequent requests in any
worker process use it immediately.

## Safety

- All capture files are redacted via `revapi.research.redact` before write.
  `li_at`, `JSESSIONID`, csrf-tokens, and tracking IDs are stripped.
- The `query_id_registry` table only stores the `family` and `hash` strings.
  Cookies and session tokens are never persisted by `revapi.api`.
- The DB schema includes `scrape_audit` for observability of which endpoints
  are healthy.

## Tests

```bash
# All tests (set PYTHONPATH=engine for the existing engine code)
PYTHONPATH=engine python -m pytest tests/ -v
```

## When to refresh the research layer

The `research/` scripts are run when:

1. A new section is needed (e.g. you want to add "patents" to the API).
2. A queryId rotation isn't auto-caught (refresh fails).
3. LinkedIn ships a UI redesign and SDUI componentIds change.

The output (`captures/<vanity>/<route>.json`) becomes the empirical proof that
the `api/` layer's strategies are still correct.
