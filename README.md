# revin — LinkedIn Profile Scraper

A minimal web app that fetches a LinkedIn profile and returns the data as JSON.

## What it does

1. Opens the profile URL in a headless Chrome (via Playwright)
2. Captures the rendered HTML and the GraphQL/SDUI response bodies
3. Parses them into a `ProfileData` structure
4. Returns the data as JSON

The server preserves the browser's internal state (cookies, CSRF token, page-instance tracking ID) so it can make the same calls a real browser would.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
```

## Auth

You need a valid LinkedIn session. Two options:

1. **`storage_state.json`** (preferred — Playwright's full state).
   Export from a Playwright session that has already logged in.
2. **`cookies.json`** — EditThisCookie export. The `li_at` cookie must be valid.

Place the auth file at the project root.

## Run

### CLI

```bash
python server.py <vanity>
# e.g.
python server.py deepammali
```

Or use it as a library:

```python
from server import fetch_profile
data = fetch_profile("deepammali")
print(data)
```

### Web server

```bash
python web.py
# Then GET /profile/{vanity}
curl http://localhost:8000/profile/deepammali | python -m json.tool
```

The FastAPI server exposes:

- `GET /profile/{vanity}` — returns the full profile as JSON
- `GET /docs` — OpenAPI/Swagger UI

## What it returns

```json
{
  "vanity": "deepammali",
  "header": {
    "name": "Deepam Mali",
    "headline": "Software Engineer",
    "location": "Pune, Maharashtra, India",
    "picture_url": "https://media.licdn.com/...",
    "connection_count": 500,
    "follower_count": 599
  },
  "about": "...",
  "experience": [
    {"title": "Software Engineer", "company": "FreightFox", "duration": "Jun 2023 - Nov 2024", ...}
  ],
  "education": [
    {"school": "G.H. Raisoni College of Engineering", "degree": "B.Tech IT", "start_date": "2019"}
  ],
  "skills": [
    {"name": "Python"}, {"name": "Java"}, ...
  ],
  "contact_info": {"email": "", "linkedin": "https://..."}
}
```

## Architecture

```
GET /profile/{vanity}
       ↓
LinkedInBrowser.fetch(vanity)
       ↓
1. Open page in headless Playwright
2. Wait for SDUI hydration
3. Scroll to trigger lazy loads
4. Visit /details/{section}/ for each section
5. Parse the rendered DOM with regex (and HTML section extraction)
6. Build ProfileData and return as JSON
```

## File layout

```
.
├── linkedin_client.py   # (legacy) raw HTTP + GraphQL client
├── server.py            # main entry point: capture + parse + return
├── web.py               # FastAPI wrapper
├── linkedin_client.py
├── requirements.txt
├── storage_state.json    # YOUR auth (gitignored)
├── cookies.json          # YOUR auth alternative (gitignored)
└── README.md
```

## Limitations

- The session must be fresh (LinkedIn may challenge stale sessions)
- Skills/projects/honors parsing depends on the LinkedIn DOM structure, which can change
- Only fields the page makes available are extracted; no SLM fallback
