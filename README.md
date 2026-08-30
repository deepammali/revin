# revin — Capture-based LinkedIn Profile Scraper

A Python-based tool to extract profile details from LinkedIn using
Playwright + a capture-based wire-format decoder.

## What it does

The scraper takes a LinkedIn profile URL and returns a `ProfileData`
object with all 11+ fields: name, headline, location, picture, about,
experience (5+ items), education (with school, degree, dates), skills
(10+ items), projects, honors, contact info, connection count,
follower count.

## How it works

We let a real headless browser do the network calls. As the browser
loads a profile, it fires a coordinated burst of HTTP requests to
LinkedIn's backend. We hook every response with `page.on("response")`
and store the bodies. After the page is loaded, we walk the captured
bodies with regex + JSON-walk to extract structured fields.

The data the browser fetches is the source of truth. We don't depend
on the rendered DOM (which changes with every LinkedIn redesign) —
we depend on the wire format, which is more stable.

## Quick start

```bash
# 1. Install dependencies
pip install -r requirements.txt
playwright install

# 2. Save your LinkedIn cookies to cookies.json (or use
#    the storage_state.json from a Playwright session).

# 3. Run the scraper
python -m engine.main scrape https://www.linkedin.com/in/<v>/

# 4. Or run the web app
python -m uvicorn web.app:app --reload
```

## Project structure

```
revin/
├── engine/                        Application code
│   ├── scraper/                   Scraper package
│   │   ├── scraper_v2.py         ◀── capture-based HybridLinkedInScraper
│   │   ├── browser.py            Playwright BrowserManager
│   │   ├── config.py             ScraperConfig + browser/auth
│   │   ├── models.py             ProfileData + ScrapeResult
│   │   ├── rate_limiter.py       Throttling
│   │   ├── auth/                 Auth flow (Credentials, detect_challenge, cookies)
│   │   └── __init__.py
│   └── main.py                    ◀── CLI entry point
│
├── web/                           FastAPI app
│   ├── app.py                     ◀── web routes
│   └── frontend/                  Vite + React UI
│
├── revapi/                        ◀── LinkedIn API reverse engineering
│   ├── capture.py                 ◀── Playwright response hook
│   ├── extractor.py               ◀── per-field regex parsers
│   ├── slm.py                     ◀── SLM fallback (Ollama / OpenAI)
│   ├── api/                       QueryIdRegistry + exceptions
│   ├── db/                        SQLAlchemy 2.0 persistence
│   └── research/                  Offline capture scripts
│       └── captures/deepammali/   Empirical captures (test fixture)
│
├── tests/                         Pytest suite
├── requirements.txt
├── alembic.ini
├── context.md
└── README.md
```

## Architecture

```
[1] HybridLinkedInScraper.scrape_profile(url)
    │  opens headless Playwright with auth cookies
    │
[2] page.on("response") -> store bodies >= 1KB
    │
[3] visit profile + scroll to trigger lazy loads
    │  visit each /details/<section>/ page to capture section data
    │
[4] Captures = list of {url, body_text, body_json, is_html, is_rsc}
    │
[5] revapi.extractor walks the captured bodies:
    │  - JSON responses -> regex on keys (firstName, headline, ...)
    │  - RSC responses -> regex on <p> text blocks, group by section
    │  - HTML pages    -> regex on <p>/<span> elements
    │
[6] ProfileData assembled
    │
[7] revapi.db stores to 12 tables
    │  profiles, profile_experiences, profile_educations, ...
```

## Tests

```bash
PYTHONPATH=engine python -m pytest tests/ -v
```

13 tests, including parser tests using `revapi/captures/deepammali/`
as a fixture. No real browser is launched in tests.

## What fields are extracted

For a typical profile, all 11+ `ProfileData` fields are populated:

| Field | Where it comes from |
|---|---|
| `header.name` | `<title>` in main profile HTML |
| `header.headline` | First non-trivial `<p>` after the name |
| `header.location` | `<p>` with "Area" / "Region" / ", " |
| `header.picture_url` | `<meta property="og:image">` |
| `header.connection_count` | "X+ connections" text |
| `header.follower_count` | "X followers" text |
| `about` | About section (RSC or HTML) |
| `experience[]` | `/details/experience/` RSC or HTML |
| `education[]` | `/details/education/` RSC |
| `skills[]` | `/details/skills/` RSC |
| `projects[]` | `/details/projects/` RSC |
| `honors[]` | `/details/honors/` RSC |
| `contact_info` | `<meta>` and `<a href="mailto:">` |

For fields regex can't parse, the SLM fallback (`revapi.slm`) is
called. The SLM is provider-agnostic (Ollama by default, OpenAI
when `OPENAI_API_KEY` is set).

## Configuration

- `cookies.json`: LinkedIn cookies (EditThisCookie export)
- `storage_state.json`: Playwright storage state (alternative to cookies)
- `OPENAI_API_KEY`: if set, use OpenAI for SLM fallback. Otherwise Ollama.
- `DATABASE_URL`: storage backend. Default `sqlite:///data/profiles.db`. Also `postgresql://...` for prod.

## Why capture + regex, not direct API calls

LinkedIn migrated from Voyager REST to RSC streaming in 2025-2026.
Calling specific Voyager endpoints directly returns 307 redirects
to RSC URLs. The new RSC payload format is React Server Components
(line-based, with `$L<n>` lazy references) — not a stable JSON schema
that's worth reverse-engineering for every field.

The browser does the work for us. The same `page.on("response")`
hook works regardless of how LinkedIn restructures the data delivery.

## See also

- `revapi/README.md` — full architecture for the extraction layer
- `revapi/research/header-requirements.md` — what cookies + headers are needed
- `revapi/research/field-to-endpoint-map.md` — what endpoints LinkedIn calls
- `context.md` — earlier design notes (predates the capture approach)
