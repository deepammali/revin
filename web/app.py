import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from scraper.config import ScraperConfig
from scraper.logging_config import setup_logging, get_logger
from scraper.scraper_v2 import HybridLinkedInScraper

from revapi.db import make_storage
from revapi.api import QueryIdRegistry

logger = get_logger("web")

setup_logging(level="INFO", json_output=False)

# Single shared storage + queryId registry for the whole web app.
storage = make_storage("sqlite:///data/profiles.db")
db_query_id_registry = storage.make_query_id_registry()
query_id_registry = QueryIdRegistry(db_query_id_registry)
query_id_registry.load()

scraper_lock = threading.Lock()
active_scrapes: Dict[str, Dict[str, Any]] = {}


class ScrapeRequest(BaseModel):
    url: str
    cookie_file: str = "cookies.json"


class ScrapeResponse(BaseModel):
    status: str
    profile_id: Optional[str] = None
    message: str
    job_id: Optional[str] = None


class ProfileResponse(BaseModel):
    id: str
    profile_url: str
    slug: str
    name: str = ""
    headline: str = ""
    location: str = ""
    profile_picture_url: str = ""
    header: Dict[str, str] = {}
    about: str
    experience: List[Dict[str, Any]]
    education: List[Dict[str, Any]]
    skills: List[Dict[str, Any]]
    recommendations: List[Dict[str, Any]]
    projects: List[Dict[str, Any]]
    honors: List[Dict[str, Any]]
    contact_info: Dict[str, Any]
    status: str
    extracted_fields: List[str]
    warnings: List[str]
    scrape_duration_ms: int
    scraped_at: str
    updated_at: str


class ProfileSummary(BaseModel):
    id: str
    slug: str
    name: str
    headline: str
    location: str
    status: str
    scraped_at: str


class StatsResponse(BaseModel):
    total_profiles: int
    successful: int
    failed: int
    partial: int
    total_scrapes: int


class HistoryEntry(BaseModel):
    id: int
    profile_id: Optional[str] = None
    profile_url: str
    status: str
    error: Optional[str]
    failure_reason: Optional[str]
    scraped_at: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("web_app_started")
    yield
    logger.info("web_app_stopped")


app = FastAPI(
    title="LinkedIn Scraper Dashboard",
    description="Web interface for LinkedIn profile scraping",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/stats", response_model=StatsResponse)
def get_stats():
    return StatsResponse(**storage.get_stats())


@app.get("/api/profiles", response_model=List[ProfileSummary])
def list_profiles(
    limit: int = Query(50, ge=1, le=500),
    name: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    skill: Optional[str] = None,
):
    if name or company or location or skill:
        profiles = storage.search_profiles(
            name=name, company=company, location=location, skill=skill, limit=limit
        )
    else:
        profiles = storage.list_profiles(limit=limit)

    return [
        ProfileSummary(
            id=p.id,
            slug=p.slug,
            name=p.name,
            headline=p.headline,
            location=p.location,
            status=p.status,
            scraped_at=p.scraped_at,
        )
        for p in profiles
    ]


@app.get("/api/profiles/{vanity}", response_model=ProfileResponse)
def get_profile(vanity: str):
    profile = storage.get_stored_profile(vanity=vanity)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileResponse(**profile.to_dict())


@app.delete("/api/profiles/{vanity}")
def delete_profile(vanity: str):
    deleted = storage.delete_profile(vanity)
    if not deleted:
        raise HTTPException(status_code=404, detail="Profile not found")
    return {"status": "deleted", "vanity": vanity}


@app.post("/api/scrape", response_model=ScrapeResponse)
def start_scrape(request: ScrapeRequest):
    import uuid

    job_id = str(uuid.uuid4())[:8]

    active_scrapes[job_id] = {
        "url": request.url,
        "status": "running",
        "started_at": __import__("datetime").datetime.utcnow().isoformat(),
    }

    def _run_scrape():
        try:
            config = ScraperConfig()
            config.auth.cookie_file = request.cookie_file

            with scraper_lock:
                scraper = HybridLinkedInScraper(
                    cookie_file=request.cookie_file,
                    config=config,
                    storage=storage,
                    query_id_registry=query_id_registry,
                )
                result = scraper.scrape_profile(request.url)

            if result.success and result.profile:
                active_scrapes[job_id]["status"] = "completed"
                active_scrapes[job_id]["profile"] = result.profile.to_dict()
            else:
                active_scrapes[job_id]["status"] = "failed"
                active_scrapes[job_id]["error"] = result.error
        except Exception as e:
            active_scrapes[job_id]["status"] = "failed"
            active_scrapes[job_id]["error"] = str(e)

    thread = threading.Thread(target=_run_scrape, daemon=True)
    thread.start()

    return ScrapeResponse(
        status="started",
        message=f"Scrape job {job_id} started for {request.url}",
        job_id=job_id,
    )


@app.get("/api/scrape/{job_id}")
def get_scrape_status(job_id: str):
    if job_id not in active_scrapes:
        raise HTTPException(status_code=404, detail="Job not found")
    return active_scrapes[job_id]


@app.get("/api/history", response_model=List[HistoryEntry])
def get_history(
    limit: int = Query(50, ge=1, le=500),
    vanity: Optional[str] = Query(None, description="Filter by profile vanity"),
):
    history = storage.get_scrape_history(vanity=vanity, limit=limit)
    return [
        HistoryEntry(
            id=h["id"],
            profile_id=h.get("profile_id"),
            profile_url=h["profile_url"],
            status=h["status"],
            error=h.get("error"),
            failure_reason=h.get("failure_reason"),
            scraped_at=h["scraped_at"],
        )
        for h in history
    ]


web_dir = Path(__file__).parent
static_dir = web_dir / "static"

if static_dir.exists():
    app.mount("/assets", StaticFiles(directory=str(static_dir / "assets")), name="assets")

    @app.get("/{path:path}")
    async def serve_spa(path: str = ""):
        file_path = static_dir / path
        if file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(static_dir / "index.html"))
