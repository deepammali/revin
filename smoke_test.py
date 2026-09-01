"""
Smoke test for the LinkedIn profile scraper.

Fetches `deepammali` and asserts the 12-field schema is fully populated.

Exit code 0 = all assertions pass.
Exit code 1 = at least one field failed; prints a summary.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from browser import fetch_profile


REQUIRED_KEYS = [
    "name", "headline", "location", "about", "picture_url",
    "connection_count", "follower_count", "is_profile_public",
    "resume_pdf_url", "experience", "education", "skills",
    "certifications", "languages",
]


def main() -> int:
    data = fetch_profile("deepammali", headless=True)
    if data.get("_error"):
        print(f"FAIL: fetch returned error: {data['_error']}", file=sys.stderr)
        return 1

    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        print(f"FAIL: missing keys: {missing}", file=sys.stderr)
        return 1

    failures = []
    if not data.get("name"):
        failures.append("name is empty")
    if not data.get("headline"):
        failures.append("headline is empty")
    if not data.get("location"):
        failures.append("location is empty")
    if not isinstance(data.get("experience"), list) or len(data["experience"]) < 1:
        failures.append("experience is empty")
    if not isinstance(data.get("education"), list) or len(data["education"]) < 1:
        failures.append("education is empty")
    if not isinstance(data.get("skills"), list) or len(data["skills"]) < 1:
        failures.append("skills is empty")
    if not isinstance(data.get("certifications"), list):
        failures.append("certifications is not a list")
    if not isinstance(data.get("languages"), list) or len(data["languages"]) < 1:
        failures.append("languages is empty")
    if data.get("is_profile_public") is None:
        failures.append("is_profile_public is None")
    if not data.get("picture_url"):
        failures.append("picture_url is empty")
    if data.get("connection_count") is None:
        failures.append("connection_count is None")
    if not data.get("about"):
        failures.append("about is empty")

    print("=" * 60)
    print(f"Profile: {data.get('name')} (@{data.get('vanity', 'deepammali')})")
    print(f"Headline: {data.get('headline')}")
    print(f"Location: {data.get('location')}")
    print(f"About: {(data.get('about') or '')[:100]}")
    print(f"Picture: {(data.get('picture_url') or '')[:80]}")
    print(f"Connections: {data.get('connection_count')}, Followers: {data.get('follower_count')}")
    print(f"Is profile public: {data.get('is_profile_public')}")
    print(f"Resume PDF: {(data.get('resume_pdf_url') or 'null')[:80]}")
    print(f"Experience: {len(data.get('experience', []))} items")
    for e in data.get("experience", []):
        print(f"  - {e.get('title')} @ {e.get('company')} ({e.get('duration', '')})")
    print(f"Education: {len(data.get('education', []))} items")
    for e in data.get("education", []):
        print(f"  - {e.get('school')} | {e.get('degree')} | {e.get('end_date', '')}")
    print(f"Skills: {len(data.get('skills', []))} items")
    for s in data.get("skills", [])[:5]:
        print(f"  - {s.get('name')}")
    if len(data.get("skills", [])) > 5:
        print(f"  ... and {len(data['skills']) - 5} more")
    print(f"Certifications: {len(data.get('certifications', []))} items")
    for c in data.get("certifications", []):
        print(f"  - {c.get('name')} ({c.get('issuer')})")
    print(f"Languages: {len(data.get('languages', []))} items")
    for L in data.get("languages", []):
        print(f"  - {L.get('name')}: {L.get('proficiency')}")
    print("=" * 60)

    if failures:
        print(f"FAIL ({len(failures)} failures):", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1
    print("OK: all assertions passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
