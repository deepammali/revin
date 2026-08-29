import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from scraper.logging_config import get_logger

logger = get_logger("storage")

DB_PATH = Path("data/profiles.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_url TEXT UNIQUE NOT NULL,
    slug TEXT NOT NULL,
    name TEXT,
    headline TEXT,
    location TEXT,
    profile_picture_url TEXT,
    about TEXT,
    experience TEXT,
    education TEXT,
    skills TEXT,
    recommendations TEXT,
    projects TEXT,
    honors TEXT,
    contact_info TEXT,
    status TEXT NOT NULL,
    extracted_fields TEXT,
    warnings TEXT,
    scrape_duration_ms INTEGER,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS scrape_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER REFERENCES profiles(id),
    profile_url TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    failure_reason TEXT,
    diagnostics TEXT,
    cookie_file_used TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_profiles_slug ON profiles(slug);
CREATE INDEX IF NOT EXISTS idx_profiles_name ON profiles(name);
CREATE INDEX IF NOT EXISTS idx_profiles_location ON profiles(location);
CREATE INDEX IF NOT EXISTS idx_scrape_history_profile ON scrape_history(profile_id);
CREATE INDEX IF NOT EXISTS idx_scrape_history_date ON scrape_history(scraped_at);
"""


@dataclass
class StoredProfile:
    id: int
    profile_url: str
    slug: str
    name: str
    headline: str
    location: str
    profile_picture_url: str
    about: Any
    experience: List[Dict]
    education: List[Dict]
    skills: List[Dict]
    recommendations: List[Dict]
    projects: List[Dict]
    honors: List[Dict]
    contact_info: Dict
    status: str
    extracted_fields: List[str]
    warnings: List[str]
    scrape_duration_ms: int
    scraped_at: str
    updated_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "profile_url": self.profile_url,
            "slug": self.slug,
            "header": {
                "name": self.name,
                "headline": self.headline,
                "location": self.location,
                "profile_picture_url": self.profile_picture_url,
            },
            "about": self.about,
            "experience": self.experience,
            "education": self.education,
            "skills": self.skills,
            "recommendations": self.recommendations,
            "projects": self.projects,
            "honors": self.honors,
            "contact_info": self.contact_info,
            "status": self.status,
            "extracted_fields": self.extracted_fields,
            "warnings": self.warnings,
            "scrape_duration_ms": self.scrape_duration_ms,
            "scraped_at": self.scraped_at,
            "updated_at": self.updated_at,
        }


class ProfileStorage:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA_SQL)
        logger.debug("db_initialized", path=str(self.db_path))

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_profile(
        self,
        profile_data: Dict[str, Any],
        url: str,
        metadata: Dict[str, Any],
    ) -> int:
        slug = url.rstrip("/").split("/")[-1]
        header = profile_data.get("header", {})
        about = profile_data.get("about", "")
        experience = profile_data.get("experience", [])
        education = profile_data.get("education", [])
        skills = profile_data.get("skills", [])
        recommendations = profile_data.get("recommendations", [])
        projects = profile_data.get("projects", [])
        honors = profile_data.get("honors", [])
        contact_info = profile_data.get("contact_info", {})

        status = metadata.get("status", "partial")
        extracted_fields = metadata.get("extracted_fields", [])
        warnings = metadata.get("warnings", [])
        duration_ms = metadata.get("duration_ms", 0)
        error = metadata.get("error")
        failure_reason = metadata.get("failure_reason")
        diagnostics = metadata.get("diagnostics", {})

        with self._conn() as conn:
            cursor = conn.execute(
                """INSERT INTO profiles (
                    profile_url, slug, name, headline, location, profile_picture_url,
                    about, experience, education, skills, recommendations, projects, honors,
                    contact_info, status, extracted_fields, warnings, scrape_duration_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_url) DO UPDATE SET
                    name=excluded.name, headline=excluded.headline, location=excluded.location,
                    profile_picture_url=excluded.profile_picture_url,
                    about=excluded.about, experience=excluded.experience, education=excluded.education,
                    skills=excluded.skills, recommendations=excluded.recommendations,
                    projects=excluded.projects, honors=excluded.honors,
                    contact_info=excluded.contact_info, status=excluded.status,
                    extracted_fields=excluded.extracted_fields, warnings=excluded.warnings,
                    scrape_duration_ms=excluded.scrape_duration_ms,
                    updated_at=CURRENT_TIMESTAMP
                RETURNING id""",
                (
                    url,
                    slug,
                    header.get("name", ""),
                    header.get("headline", ""),
                    header.get("location", ""),
                    header.get("profile_picture_url", ""),
                    json.dumps(about),
                    json.dumps(experience),
                    json.dumps(education),
                    json.dumps(skills),
                    json.dumps(recommendations),
                    json.dumps(projects),
                    json.dumps(honors),
                    json.dumps(contact_info),
                    status,
                    json.dumps(extracted_fields),
                    json.dumps(warnings),
                    duration_ms,
                ),
            )
            row = cursor.fetchone()
            profile_id = row[0]

            conn.execute(
                """INSERT INTO scrape_history
                   (profile_id, profile_url, status, error, failure_reason, diagnostics, cookie_file_used)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    profile_id,
                    url,
                    status,
                    error,
                    failure_reason,
                    json.dumps(diagnostics),
                    "cookies.json",
                ),
            )

            logger.info(
                "profile_saved",
                profile_id=profile_id,
                slug=slug,
                status=status,
                extracted_fields_count=len(extracted_fields),
            )
            return profile_id

    def get_profile(
        self,
        profile_id: Optional[int] = None,
        slug: Optional[str] = None,
        url: Optional[str] = None,
    ) -> Optional[StoredProfile]:
        with self._conn() as conn:
            if profile_id:
                row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            elif slug:
                row = conn.execute("SELECT * FROM profiles WHERE slug = ?", (slug,)).fetchone()
            elif url:
                row = conn.execute("SELECT * FROM profiles WHERE profile_url = ?", (url,)).fetchone()
            else:
                return None

            if not row:
                return None
            return self._row_to_profile(row)

    def search_profiles(
        self,
        name: Optional[str] = None,
        company: Optional[str] = None,
        location: Optional[str] = None,
        skill: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[StoredProfile]:
        query = "SELECT * FROM profiles WHERE 1=1"
        params: List[Any] = []

        if name:
            query += " AND name LIKE ?"
            params.append(f"%{name}%")
        if location:
            query += " AND location LIKE ?"
            params.append(f"%{location}%")
        if company:
            query += " AND experience LIKE ?"
            params.append(f"%{company}%")
        if skill:
            query += " AND skills LIKE ?"
            params.append(f"%{skill}%")
        if status:
            query += " AND status = ?"
            params.append(status)

        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_profile(r) for r in rows]

    def list_profiles(self, limit: int = 100) -> List[StoredProfile]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM profiles ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_profile(r) for r in rows]

    def get_scrape_history(
        self,
        profile_id: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            if profile_id:
                rows = conn.execute(
                    "SELECT * FROM scrape_history WHERE profile_id = ? ORDER BY scraped_at DESC LIMIT ?",
                    (profile_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM scrape_history ORDER BY scraped_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> Dict[str, Any]:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            successful = conn.execute("SELECT COUNT(*) FROM profiles WHERE status = 'complete'").fetchone()[0]
            failed = conn.execute("SELECT COUNT(*) FROM profiles WHERE status = 'failed'").fetchone()[0]
            partial = conn.execute("SELECT COUNT(*) FROM profiles WHERE status = 'partial'").fetchone()[0]
            history_count = conn.execute("SELECT COUNT(*) FROM scrape_history").fetchone()[0]
            return {
                "total_profiles": total,
                "successful": successful,
                "failed": failed,
                "partial": partial,
                "total_scrapes": history_count,
            }

    def delete_profile(self, profile_id: int) -> bool:
        with self._conn() as conn:
            cursor = conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
            deleted = cursor.rowcount > 0
            if deleted:
                conn.execute("DELETE FROM scrape_history WHERE profile_id = ?", (profile_id,))
                logger.info("profile_deleted", profile_id=profile_id)
            return deleted

    def _row_to_profile(self, row: sqlite3.Row) -> StoredProfile:
        def _json_loads(val: Optional[str], default: Any = None):
            if val is None:
                return default if default is not None else []
            try:
                return json.loads(val)
            except (json.JSONDecodeError, TypeError):
                return default if default is not None else []

        return StoredProfile(
            id=row["id"],
            profile_url=row["profile_url"],
            slug=row["slug"],
            name=row["name"] or "",
            headline=row["headline"] or "",
            location=row["location"] or "",
            profile_picture_url=row["profile_picture_url"] or "",
            about=_json_loads(row["about"], ""),
            experience=_json_loads(row["experience"], []),
            education=_json_loads(row["education"], []),
            skills=_json_loads(row["skills"], []),
            recommendations=_json_loads(row["recommendations"], []),
            projects=_json_loads(row["projects"], []),
            honors=_json_loads(row["honors"], []),
            contact_info=_json_loads(row["contact_info"], {}),
            status=row["status"],
            extracted_fields=_json_loads(row["extracted_fields"], []),
            warnings=_json_loads(row["warnings"], []),
            scrape_duration_ms=row["scrape_duration_ms"] or 0,
            scraped_at=row["scraped_at"] or "",
            updated_at=row["updated_at"] or "",
        )
