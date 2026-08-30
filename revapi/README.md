# revapi — Capture-based LinkedIn API extraction

This folder implements "reversing LinkedIn APIs" as: **let the browser
do the data-fetching, observe what comes back, extract structured
fields from the response bodies**.

The architecture has four sub-packages:

| Sub-package | Lifecycle | Purpose |
|---|---|---|
| `revapi/research/` | Offline, occasional | Capture LinkedIn's wire-format responses for inspection, run live network captures. |
| `revapi/capture.py` | Runtime, on every request | Hook `page.on("response")` and store every JSON/RSC body ≥ 1KB. |
| `revapi/extractor.py` | Runtime, on every request | Per-field regex-based extractors that read captured bodies. |
| `revapi/slm.py` | Runtime, fallback | Provider-agnostic SLM (Ollama or OpenAI) for fields regex can't parse. |
| `revapi/api/` | Runtime, support | Just `QueryIdRegistry` (DB-backed) and exception types now. |
| `revapi/db/` | Runtime, on every request | SQLAlchemy-based persistence (SQLite for dev, Postgres for prod). |

## Why this approach

LinkedIn's data delivery has shifted away from stable Voyager REST
endpoints toward **RSC streaming + SDUI pagination** that's tightly
coupled to component trees. The DOM is the rendering of that wire
data, not the source — and DOM selectors change with every redesign.

The capture approach sidesteps this entirely: a real headless
Playwright browser makes the same calls it would for a logged-in user
browsing the profile. We hook every response, store the bodies, and
extract structured data from the wire format directly.

## Data flow

```
User submits profile URL
        ↓
[1] HybridLinkedInScraper.scrape_profile(url)
        ↓
[2] Open profile in headless Playwright
        ↓
[3] Attach capture handlers (page.on("response"))
        ↓
[4] Wait for page to hydrate; scroll to trigger lazy loads
        ↓
[5] Visit each /details/<section>/ page to capture section data
        ↓
[6] Captures: list of {url, status, body_text, body_json, is_html, is_rsc}
        ↓
[7] extract_*_from_captures(captures) walks the captured bodies
    using regex + JSON walk
        ↓
[8] ProfileData assembled
        ↓
[9] Persist to revapi.db storage (12 SQLAlchemy tables)
```

## Directory layout

```
revapi/
├── README.md                   ◀── this file
│
├── capture.py                  ◀── Captures + attach_capture_handlers
├── extractor.py                ◀── regex parsers for header/about/education/...
├── slm.py                      ◀── provider-agnostic SLM adapter (Ollama/OpenAI)
│
├── research/                   ◀── offline tooling
│   ├── README.md
│   ├── introspect.py           Playwright network listener
│   ├── capture_one.py          Single detail-route capture
│   ├── run_captures.py         Multi-route orchestrator
│   ├── probe_components.py     Part 2/3/4/6 SDUI component probe
│   ├── redact.py               Strip credentials from captures
│   ├── routes.py               13 detail routes + 2 warmups + 6 probes
│   ├── field-to-endpoint-map.md  Field × Endpoint reference (docs)
│   ├── predicted-endpoints.md  12 detail routes × predicted endpoints (docs)
│   ├── header-requirements.md  Cookies, csrf-token, headers (docs)
│   ├── capture-order.md        Recommended 15-step order (docs)
│   └── captures/               Empirical captures (redacted JSON)
│       └── deepammali/          (used as test fixture)
│
├── api/                        ◀── minimal runtime support
│   ├── __init__.py
│   ├── registry.py             QueryIdRegistry (DB-backed)
│   └── exceptions.py           VoyagerError, AuthError, NotFoundError, ...
│
└── db/                         ◀── persistence
    ├── __init__.py
    ├── schema.py               SQLAlchemy 2.0 models (12 tables)
    ├── profile_storage.py      ProfileStorage (SQLite + Postgres)
    ├── alembic.ini
    ├── migrations/
    │   ├── env.py
    │   ├── script.py.mako
    │   └── versions/
    │       └── 0001_initial.py
    └── README.md
```

## Quick start

```bash
# 1. (one-time) Apply migrations to create the 12-table schema
DATABASE_URL=sqlite:///data/profiles.db alembic upgrade head

# 2. Run a live capture to populate revapi/research/captures/
python -m revapi.research.run_captures --vanities deepammali

# 3. Use the new capture-based scraper
python -c "
from revapi.db import make_storage
from revapi.api import QueryIdRegistry
from scraper.scraper_v2 import HybridLinkedInScraper

storage = make_storage('sqlite:///data/profiles.db')
reg = QueryIdRegistry(storage.make_query_id_registry())
scraper = HybridLinkedInScraper(storage=storage, query_id_registry=reg)
result = scraper.scrape_profile('https://www.linkedin.com/in/<v>/')
print(result.profile.to_dict())
"
```

## What the scraper extracts

For a typical profile, the capture-based scraper returns:

| Field | Source | Method |
|---|---|---|
| `header.name` | `<title>` in main profile HTML | regex |
| `header.headline` | First non-trivial `<p>` after the name | regex (keyword match) |
| `header.location` | `<p>` with "Area" / "Region" / ", " | regex (pattern match) |
| `header.picture_url` | `<meta property="og:image">` | regex |
| `header.connection_count` | "X+ connections" text | regex |
| `header.follower_count` | "X followers" text | regex |
| `about` | About section in RSC or HTML | regex |
| `experience[]` | `/details/experience/` RSC or HTML | regex (grouped p-blocks) |
| `education[]` | `/details/education/` RSC or HTML | regex (school pattern `(\([A-Z0-9]+\))`) |
| `skills[]` | `/details/skills/` RSC | regex (short text blocks) |
| `projects[]` | `/details/projects/` RSC | regex |
| `honors[]` | `/details/honors/` RSC | regex |
| `contact_info` | HTML `<meta>` + `<a>` (mailto:/tel:) | regex |

For fields regex can't parse, the SLM fallback (`revapi.slm`) is called
with the captured bodies. The SLM is provider-agnostic (Ollama by
default, OpenAI when `OPENAI_API_KEY` is set).

## Database configuration

Set `DATABASE_URL` to switch backends:

| URL | Backend |
|---|---|
| `sqlite:///data/profiles.db` (default) | file-based SQLite (dev) |
| `sqlite:///:memory:` | in-memory SQLite (tests) |
| `postgresql://user:pass@host:5432/dbname` | Postgres (prod) |

Both backends share the same `ProfileStorage` interface. The
`query_id_registry` table is created in either backend automatically
by `make_storage()`.

## What "reversing LinkedIn APIs" means here

In this project, it means:

1. **Capture the HTTP responses the browser fetches** when loading a
   profile, with `page.on("response")` → `revapi.capture`
2. **Decode the wire format** (Voyager JSON or RSC line-numbered
   payloads) with regex + JSON walk → `revapi.extractor`
3. **Persist and query** the captured data → `revapi.db`
4. **Document the format** for future maintenance → `revapi/research/`

The browser does the network calls. We just observe and decode.

## Tests

```bash
# All tests (set PYTHONPATH=engine for the existing engine code)
PYTHONPATH=engine python -m pytest tests/ -v
```

The tests use `revapi/captures/deepammali/` as a fixture. No real
browser is launched in tests.

## When to refresh the research layer

The `research/` scripts are run when:

1. A new section is needed (e.g. you want to add "publications").
2. LinkedIn ships a UI redesign and the RSC format changes.
3. The capture-based extractors stop finding the data they expect.

The output (`captures/<vanity>/<route>.json`) is the empirical ground
truth. Update `revapi/extractor.py` to match what the captures show.

## Safety

- All capture files are redacted via `revapi.research.redact` before
  write. `li_at`, `JSESSIONID`, csrf-tokens, and tracking IDs are
  stripped.
- The runtime path does NOT persist cookies or session tokens.
- The DB schema includes `scrape_audit` for observability.
