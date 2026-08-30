"""
FastAPI server for the LinkedIn profile scraper.

Single endpoint: GET /profile/{vanity}
Returns: full profile data as JSON

Requirements: a valid storage_state.json or cookies.json at the
project root with a still-authenticated session.
"""

import sys
from pathlib import Path

# Allow `python server.py` from the project root, or `import server` from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from server import LinkedInBrowser, fetch_profile


app = FastAPI(
    title="LinkedIn Profile Scraper",
    description="Fetches a LinkedIn profile via headless Playwright + captures the rendered DOM.",
    version="1.0.0",
)


@app.get("/profile/{vanity}")
def get_profile(vanity: str, headless: bool = True):
    """Fetch a LinkedIn profile by vanity name and return the data as JSON."""
    b = LinkedInBrowser(headless=headless)
    result = b.fetch(vanity)
    d = result.to_dict()
    if result.error:
        # Return the partial data with a 200 status but include the error
        # in the payload. This lets the caller see what was extracted
        # before the session expired.
        d["_error"] = result.error
    return JSONResponse(content=d)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
