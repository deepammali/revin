# revin — LinkedIn Profile Scraper

A minimal webapp for fetching LinkedIn profile data. Two entry points: a CLI (`server.py`) and a FastAPI server (`web.py`).

## What it does

1. Opens the profile URL in headless Chrome (via Playwright)
2. Captures the rendered HTML and the GraphQL/SDUI response bodies
3. Parses them into a `ProfileData` structure
4. Returns the data as JSON

The browser preserves its own internal state (CSRF token, page-instance tracking ID, session cookies), so the API calls we make are identical to what a real user browser would make.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
```

## Auth

There are two ways to authenticate:

### Option 1: Log in with credentials (recommended)

1. Copy `.env.example` to `.env` and fill in your credentials:
   ```
   LINKEDIN_EMAIL=you@example.com
   LINKEDIN_PASSWORD=yourpassword
   # Optional, for 2FA accounts:
   # LINKEDIN_TOTP_SECRET=JBSWY3DPEHPK3PXP
   ```
2. Run the login command:
   ```bash
   python server.py login
   ```
   By default this runs headless. Use `--headful` if you need to solve a captcha or 2FA challenge manually.

   This will:
   - Open LinkedIn in a real browser
   - Fill in your email + password
   - Submit, optionally fill the 2FA TOTP code if `LINKEDIN_TOTP_SECRET` is set
   - Wait for the post-login redirect
   - Save the browser storage state to `storage_state.json`

3. Now `fetch` works:
   ```bash
   python server.py fetch deepammali
   ```

### Option 2: Manual `storage_state.json`

If you already have a `storage_state.json` (e.g. exported from another Playwright session), just place it at the project root. The CLI will use it automatically.

The session in `storage_state.json` will expire after some time. When it does, `fetch` returns an error and you need to run `python server.py login` again.

## Run

### CLI

```bash
# Fetch a profile
python server.py fetch <vanity>
# e.g.
python server.py fetch deepammali

# Login (uses .env credentials)
python server.py login

# Both support --headful for debugging
python server.py login --headful
python server.py fetch deepammali --headful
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
- `GET /openapi.json` — raw OpenAPI schema

## What the JSON looks like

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

If the session is expired, you'll get `_error: Session expired — please run ... login`:

```json
{
  "vanity": "deepammali",
  "header": {...},
  "experience": [],
  "_error": "Session expired — please run `python server.py login` to refresh storage_state.json"
}
```

## File layout

```
.
├── auth.py            # Login flow: fills email + password + (optional) TOTP, saves storage_state
├── browser.py         # LinkedInBrowser + capture/parse logic
├── server.py          # CLI: `python server.py {fetch,login} ...`
├── web.py             # FastAPI server: `python web.py` (GET /profile/{vanity})
├── requirements.txt  # playwright, fastapi, uvicorn
├── .env.example       # template for LINKEDIN_EMAIL / LINKEDIN_PASSWORD / LINKEDIN_TOTP_SECRET
├── storage_state.json # YOUR auth (gitignored: do not commit)
├── cookies.json       # YOUR auth alternative (gitignored: do not commit)
├── README.md
└── .gitignore
```

## Limitations

- Skills/projects/honors parsing depends on the LinkedIn DOM structure, which can change
- Contact info is rarely populated (LinkedIn's privacy defaults)
- Some fields (connection_count, follower_count) require a successful GraphQL response, which depends on the session being valid
- The auth flow is brittle if LinkedIn adds new captcha/verification steps; check `auth.py` if login fails
