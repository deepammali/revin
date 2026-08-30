# revapi — Research & Capture for LinkedIn Profile Voyager/SDUI

This folder is the empirical research layer for the LinkedIn profile scraper at the project root.

It does **two** things:

1. **Documents** the predicted Voyager REST / GraphQL / SDUI endpoints for every `ProfileData` field (and every detail route) — so we have a complete reference map even before live capture.
2. **Captures** the actual network traffic for those endpoints using the authenticated Playwright session that already exists in `engine/scraper/browser.py`, then redacts credentials and stores the responses for analysis.

It does **not** replace the existing DOM-based extractors in `engine/scraper/extractors/`. The point is to gather ground-truth data so the future hybrid layer (API-first, DOM-fallback) can be built on top of real responses instead of guesses.

## Layout

```
revapi/
├── README.md                     # this file
├── field-to-endpoint-map.md      # every ProfileData field × every candidate endpoint
├── predicted-endpoints.md        # the 12 detail routes × predicted backing endpoints
├── header-requirements.md        # cookies, csrf-token derivation, every required header
├── capture-order.md              # the 12-step capture order
│
├── introspect.py                 # Playwright network listener, dump everything to JSON
├── capture_one.py                # capture a single detail route, write redacted JSON
├── run_captures.py               # orchestrator: 12 routes × 2 profiles
├── probe_components.py           # probe Part 2/3/4/6 SDUI componentIds
├── redact.py                     # strip cookies, csrf-token, x-li-page-instance, etc.
│
├── captures/
│   ├── deepammali/               # one redacted capture per route
│   └── shellybiswas/             # one redacted capture per route
│
└── snippets/                     # ad-hoc captures & notes during research
```

## Workflow

### 1. (You) Provide an authenticated session

The capture script needs a real browser session. Either:

- `cookies.json` (linkedin cookie list exported from your browser), or
- `storage_state.json` (Playwright's session format — the project already has this at `storage_state.json`).

The existing `engine/scraper/browser.py` accepts both, so we'll reuse it directly.

### 2. (You) Run captures

```bash
# Capture a single detail route
python revapi/capture_one.py \
  --vanity deepammali \
  --route education \
  --out revapi/captures/deepammali/details-education.json

# Capture all 12 routes for both profiles
python revapi/run_captures.py --vanities deepammali,shellybiswas

# Probe the missing Part 2/3/4/6 components
python revapi/probe_components.py --vanity deepammali
```

### 3. (Anyone) Read the outputs

Each capture file is a JSON object with:
- the redacted request (method, URL, headers, body)
- the full response (parsed JSON if possible, raw text otherwise)
- the matched prediction (which of the candidates in `field-to-endpoint-map.md` was hit)
- timestamp and session metadata

### 4. (Future) Build the hybrid layer

Once captures are in, you can either:
- (A) update `field-to-endpoint-map.md` with empirical results and build parsers per verified endpoint, or
- (B) hand the captures to a parser-builder that auto-generates Pydantic models from the response shapes.

## Safety / credentials

The capture scripts always redact:
- `Cookie` header (contains `li_at`, `JSESSIONID`)
- `csrf-token` header (derived from `JSESSIONID`)
- `authorization` header (if any)
- `x-li-page-instance-tracking-id` (per-session)

The redaction is applied via `redact.py` and is mandatory before the JSON is written to disk. The raw responses are kept only in memory; only the redacted version is persisted.

The captures are useful for **structural analysis** of the response shapes — fields, IDs, URNs — without exposing live session material.

## Sources

All predictions in `field-to-endpoint-map.md` and `predicted-endpoints.md` are sourced from:

- `github.com/nsandman/linkedin-api` (REST.li + auth/header construction) — fork of the original tomquirk library
- `github.com/mguttmann/linkedin-internal-api` (130-endpoint catalog, `docs/23-READ-DISCOVERY.md` for verified queryId hashes, `lib/vgreq.py` for header set)
- `github.com/devag7/linkedin-mcp` (in-page Voyager pattern, Cloudflare 2026 notes)
- Live capture results from your existing research (GlobalNav, Part 1, Part 5, Activity, Comments loader)

See `header-requirements.md` for the exact `client.py` snippet and `lib/vgreq.py` snippet these are based on.
