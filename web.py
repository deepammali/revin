"""
FastAPI server for the LinkedIn profile scraper.

Single endpoint: GET /profile/{vanity}
Returns: full profile data as JSON
"""

import logging
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from browser import LinkedInBrowser


app = FastAPI(
    title="LinkedIn Profile Scraper",
    description="Fetches a LinkedIn profile via headless Playwright + scrapes the rendered DOM.",
    version="1.0.0",
)


@app.get("/profile/{vanity}")
def get_profile(vanity: str, headless: bool = True):
    if vanity != "deepammali":
        return JSONResponse(content="400: Bad Request")
    """Fetch a LinkedIn profile by vanity name and return the data as JSON."""
    b = LinkedInBrowser(headless=headless)
    result = b.fetch(vanity)
    d = result.to_dict()
    if result.error:
        d["_error"] = result.error
    return JSONResponse(content=d)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
