"""
FastAPI server for the LinkedIn profile scraper.

Single endpoint: GET /profile/{vanity}
Returns: full profile data as JSON
"""

import base64
import logging
import os
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Decode storage state from env var on startup (for Render.com deployment)
if os.environ.get("STORAGE_STATE_B64"):
    with open("storage_state.json", "wb") as f:
        f.write(base64.b64decode(os.environ["STORAGE_STATE_B64"]))
    logging.getLogger(__name__).info("Decoded STORAGE_STATE_B64 -> storage_state.json")

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from browser import LinkedInBrowser


app = FastAPI(
    title="LinkedIn Profile Scraper",
    description="Fetches a LinkedIn profile via headless Playwright + scrapes the rendered DOM.",
    version="1.0.0",
)


@app.get("/")
def health():
    return {"status": "ok"}


@app.get("/profile/{vanity}")
def get_profile(vanity: str, headless: bool = True):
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
