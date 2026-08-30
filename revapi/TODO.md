# TODO: LinkedIn Voyager → RSC Migration

**Status (2026-08-29, updated):** Live scrape partially works.
DOM-only scraper extracts 7 of 11 fields. Skills/Projects/Honors/
Recommendations still empty (their data lives in RSC, not the DOM).

## What works today

The CLI (`python -m engine.main scrape <url>`) **successfully extracts**:

- ✅ header.name (from `h2` in the top card)
- ✅ header.headline (next line after name)
- ✅ header.location (location-pattern line)
- ✅ about (from `<p>` in the About section)
- ✅ experience (5 items, navigated to `/details/experience/`)
- ✅ education (2 items, navigated to `/details/education/`)
- ✅ contact_info (email, vanity, has_contact_link)

The skill/projects/honors/recommendations detail pages do not expose
their data in the rendered DOM (only in RSC streams), so those fields
remain empty.

## What's broken (the remaining gap)

- **API layer (Voyager/SDUI)** — LinkedIn migrated from Voyager REST to
  RSC streaming in 2025–2026. The legacy Voyager endpoints return
  307 redirects to RSC URLs. The new payload format is React Server
  Components (line-based with `$L` lazy references). A real RSC
  decoder is needed.
- **Skills, Projects, Honors, Recommendations** — their detail pages
  render the data only via RSC. The DOM has placeholders, not values.
  A grep over rendered spans finds nav and footer text, not skill
  names.

## What's still useful

- The `LinkedInScraper` (DOM-only, multi-page) extracts 7/11 fields
  end-to-end. That's enough to build basic search, profile preview,
  and a feed of recent LinkedIn profiles.
- The `HybridLinkedInScraper` (API + DOM) is wired and ready; the
  field_map is correctly defined; the audit log records per-field
  success/failure. When the parsers are updated, no wiring change
  is needed.
- The DB layer (12 tables) persists whatever the scraper returns.

## Next steps (in order of effort)

### 1. Update extract_skills to handle RSC fragments (30 min)

The skills detail page might be a single `data-lazy-mount-id` div
that the page.js hydration populates. A different extraction strategy
(`page.evaluate` that walks all `<span>` elements with text length
1-40) might catch more. The current parser is too specific to
`[componentkey*="SkillsDetailsSection"]` which may not exist.

### 2. Build a real RSC decoder (3-5 days)

A proper RSC decoder would:
1. Parse the line protocol (`1:I["hash",[...]]`, `0:[...]` model state)
2. Resolve `$L` lazy references
3. Walk specific component hashes for specific fields
4. Return structured data shaped like `ProfileData`

This is a multi-day project. Recommend: copy the actual
`react-server-dom-webpack` decoder from React and adapt it.

### 3. Wire RSC decoder into `fetch_field` (1 day, after #2)

Update `revapi/api/field_map.py` to call the RSC decoder instead of
(or in addition to) the Voyager parsers.

### 4. Improve company-name extraction in experience (2 hours)

The current experience parser leaves the `company` field empty
because the company name is in a sibling `<p>` above the `<li>`,
not inside it. A small fix: walk up to the company header, capture
the company name, and apply it to all roles in the group.

## Quick stats

- **Time spent on this round:** ~30 min
- **DOM extractors updated:** 4 (`about.py`, `experience.py`, `education.py`, `skills.py`, `contact.py`)
- **Multi-page navigation:** added to `scraper.py::LinkedInScraper._extract_all`
- **New fields extracted:** +2 (experience, education) — was 5, now 7
- **Test status:** 20/20 unit tests still pass
- **CLI end-to-end:** works, real scrape of `shellybiswas` produces
  a usable `response.json`

## Architecture health

- `revapi/api/` is correctly structured for when parsers are ready
- `revapi/db/` schema is correct, just needs data
- `revapi/research/` capture scripts work (12+ captures in
  `revapi/research/captures/deepammali/`)
- `web/app.py` imports cleanly, all 11 routes register
- `engine/scraper/scraper.py` (DOM-only) is the working path
- `engine/scraper/scraper_v2.py` (hybrid) is wired but blocked on
  parsers

## TL;DR

The migration is partially done. The DOM extractor layer has been
updated for 4 of the most-used fields. The other 4 fields (skills,
projects, honors, recommendations) need either more aggressive DOM
extraction or a real RSC decoder. Most importantly: the architecture
is sound, the data layer is sound, and the runtime path works for
7/11 fields end-to-end. The remaining work is purely data extraction.
