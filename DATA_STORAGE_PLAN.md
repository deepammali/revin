# Data Storage Plan for LinkedIn Scraper

## Current State
- Data only saved to `response.json` (single file, overwritten each run)
- No persistence across runs
- No query capability
- No historical tracking

## Requirements
- Store multiple profiles
- Query by name, company, location, skills
- Track scrape history (when, success/failure, cookies used)
- Handle profile updates (re-scrape detection)
- Simple deployment (single file or lightweight)

## Options

### Option 1: SQLite (Recommended)
- **Pros**: Zero-config, single file, SQL queries, ACID, built-in Python
- **Cons**: Not distributed (fine for single-user)
- **Size**: Handles millions of rows easily

### Option 2: DuckDB
- **Pros**: OLAP optimized, Parquet export, fast analytics
- **Cons**: Less common, slight learning curve

### Option 3: JSON Lines + SQLite Index
- **Pros**: Human-readable raw data + query performance
- **Cons**: Two files to manage

### Option 4: PostgreSQL
- **Pros**: Production-grade, concurrent access
- **Cons**: Requires server, overkill for this use case

---

## Recommended: SQLite with Schema

### Database File
`data/profiles.db`

### Schema

```sql
-- Main profile table
CREATE TABLE profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_url TEXT UNIQUE NOT NULL,
    slug TEXT NOT NULL,                    -- e.g., "deepammali"
    
    -- Header
    name TEXT,
    headline TEXT,
    location TEXT,
    profile_picture_url TEXT,
    
    -- Sections (JSON for flexibility)
    about TEXT,                            -- JSON string
    experience TEXT,                       -- JSON array
    education TEXT,                        -- JSON array
    skills TEXT,                           -- JSON array
    recommendations TEXT,                  -- JSON array
    projects TEXT,                         -- JSON array
    honors TEXT,                           -- JSON array
    contact_info TEXT,                     -- JSON object
    
    -- Metadata
    status TEXT NOT NULL,                  -- complete, partial, failed
    extracted_fields TEXT,                 -- JSON array
    warnings TEXT,                         -- JSON array
    scrape_duration_ms INTEGER,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Scrape history (audit trail)
CREATE TABLE scrape_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER REFERENCES profiles(id),
    profile_url TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    failure_reason TEXT,
    diagnostics TEXT,                      -- JSON
    cookie_file_used TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for common queries
CREATE INDEX idx_profiles_slug ON profiles(slug);
CREATE INDEX idx_profiles_name ON profiles(name);
CREATE INDEX idx_profiles_company ON profiles(experience);  -- JSON query via LIKE
CREATE INDEX idx_profiles_location ON profiles(location);
CREATE INDEX idx_scrape_history_profile ON scrape_history(profile_id);
CREATE INDEX idx_scrape_history_date ON scrape_history(scraped_at);
```

### Python Module: `scraper/storage.py`

```python
import sqlite3
import json
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from datetime import datetime
from contextlib import contextmanager

DB_PATH = Path("data/profiles.db")

@dataclass
class StoredProfile:
    id: int
    profile_url: str
    slug: str
    name: str
    headline: str
    location: str
    profile_picture_url: str
    about: str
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

class ProfileStorage:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        with self._conn() as conn:
            conn.executescript(SCHEMA_SQL)
    
    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
    
    def save_profile(self, profile_data: Dict, url: str, metadata: Dict) -> int:
        """Insert or update profile. Returns profile_id."""
        slug = url.rstrip('/').split('/')[-1]
        
        with self._conn() as conn:
            cursor = conn.execute("""
                INSERT INTO profiles (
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
                RETURNING id
            """, (
                url, slug,
                profile_data.get('header', {}).get('name', ''),
                profile_data.get('header', {}).get('headline', ''),
                profile_data.get('header', {}).get('location', ''),
                profile_data.get('header', {}).get('profile_picture_url', ''),
                json.dumps(profile_data.get('about', '')),
                json.dumps(profile_data.get('experience', [])),
                json.dumps(profile_data.get('education', [])),
                json.dumps(profile_data.get('skills', [])),
                json.dumps(profile_data.get('recommendations', [])),
                json.dumps(profile_data.get('projects', [])),
                json.dumps(profile_data.get('honors', [])),
                json.dumps(profile_data.get('contact_info', {})),
                metadata.get('status', 'partial'),
                json.dumps(metadata.get('extracted_fields', [])),
                json.dumps(metadata.get('warnings', [])),
                metadata.get('duration_ms', 0),
            ))
            profile_id = cursor.fetchone()[0]
            
            # Log scrape history
            conn.execute("""
                INSERT INTO scrape_history (profile_id, profile_url, status, error, failure_reason, diagnostics, cookie_file_used)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                profile_id, url, metadata.get('status', 'partial'),
                metadata.get('error'), metadata.get('failure_reason'),
                json.dumps(metadata.get('diagnostics', {})),
                'cookies.json'
            ))
            
            return profile_id
    
    def get_profile(self, profile_id: int = None, slug: str = None, url: str = None) -> Optional[StoredProfile]:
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
    
    def search_profiles(self, 
                        name: str = None, 
                        company: str = None, 
                        location: str = None, 
                        skill: str = None,
                        limit: int = 50) -> List[StoredProfile]:
        """Search profiles with filters."""
        query = "SELECT * FROM profiles WHERE 1=1"
        params = []
        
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
        
        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)
        
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_profile(r) for r in rows]
    
    def get_scrape_history(self, profile_id: int = None, limit: int = 100) -> List[Dict]:
        with self._conn() as conn:
            if profile_id:
                rows = conn.execute(
                    "SELECT * FROM scrape_history WHERE profile_id = ? ORDER BY scraped_at DESC LIMIT ?",
                    (profile_id, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM scrape_history ORDER BY scraped_at DESC LIMIT ?",
                    (limit,)
                ).fetchall()
            return [dict(r) for r in rows]
    
    def _row_to_profile(self, row: sqlite3.Row) -> StoredProfile:
        return StoredProfile(
            id=row['id'],
            profile_url=row['profile_url'],
            slug=row['slug'],
            name=row['name'],
            headline=row['headline'],
            location=row['location'],
            profile_picture_url=row['profile_picture_url'],
            about=json.loads(row['about']) if row['about'] else '',
            experience=json.loads(row['experience']) if row['experience'] else [],
            education=json.loads(row['education']) if row['education'] else [],
            skills=json.loads(row['skills']) if row['skills'] else [],
            recommendations=json.loads(row['recommendations']) if row['recommendations'] else [],
            projects=json.loads(row['projects']) if row['projects'] else [],
            honors=json.loads(row['honors']) if row['honors'] else [],
            contact_info=json.loads(row['contact_info']) if row['contact_info'] else {},
            status=row['status'],
            extracted_fields=json.loads(row['extracted_fields']) if row['extracted_fields'] else [],
            warnings=json.loads(row['warnings']) if row['warnings'] else [],
            scrape_duration_ms=row['scrape_duration_ms'],
            scraped_at=row['scraped_at'],
            updated_at=row['updated_at'],
        )

# CLI Commands
# python -m scraper.storage list
# python -m scraper.storage get deepammali
# python -m scraper.storage search --company "FreightFox"
# python -m scraper.storage history deepammali
```

---

## Integration with Scraper

In `scraper.py` after successful scrape:
```python
from scraper.storage import ProfileStorage

storage = ProfileStorage()
profile_id = storage.save_profile(
    profile_data=result.profile.to_dict(),
    url=clean_url,
    metadata=result.profile.metadata.__dict__
)
logger.info("profile_saved", profile_id=profile_id, slug=slug)
```

---

## Migration from response.json

```python
# One-time migration script
import json
from scraper.storage import ProfileStorage

storage = ProfileStorage()
# ... load old response.json files and insert
```

---

## Approval

Reply "approved" to implement SQLite storage with the above schema and `scraper/storage.py` module.