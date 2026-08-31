"""
Browser-based LinkedIn profile fetcher.

Drives a real headless Chrome via Playwright, scrapes the rendered
DOM, and parses fields with regex.

The browser preserves its own internal state (CSRF token,
page-instance tracking ID, session cookies), so we can capture
exactly what a real user sees — no need to manually construct the
auth headers and cookie values that LinkedIn requires.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from playwright.sync_api import sync_playwright


# --- Parsing utilities ---

_RSC_TITLE_RE = re.compile(
    r'<meta[^>]*property="og:title"[^>]*content="([^"]+)"'
)


def _unescape(s: str) -> str:
    return (
        s.replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&#39;", "'")
    )


@dataclass
class ProfileData:
    """Result of fetching a LinkedIn profile."""
    vanity: str
    name: str = ""
    headline: str = ""
    location: str = ""
    picture_url: str = ""
    connection_count: Optional[int] = None
    follower_count: Optional[int] = None
    about: str = ""
    experience: list = field(default_factory=list)
    education: list = field(default_factory=list)
    skills: list = field(default_factory=list)
    contact_info: dict = field(default_factory=dict)
    projects: list = field(default_factory=list)
    honors: list = field(default_factory=list)
    raw_captures: dict = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "vanity": self.vanity,
            "header": {
                "name": self.name,
                "headline": self.headline,
                "location": self.location,
                "picture_url": self.picture_url,
                "connection_count": self.connection_count,
                "follower_count": self.follower_count,
            },
            "about": self.about,
            "experience": self.experience,
            "education": self.education,
            "skills": self.skills,
            "contact_info": self.contact_info,
            "projects": self.projects,
            "honors": self.honors,
        }


class LinkedInBrowser:
    """Drives a headless Chrome session using storage_state.json or cookies.json."""

    def __init__(self, storage_state: str = "storage_state.json",
                 headless: bool = True):
        self.storage_state = storage_state
        self.headless = headless

    def _load_storage(self) -> dict:
        """Load auth state from either storage_state.json or cookies.json.
        storage_state.json is preferred (Playwright's full state).
        cookies.json is the EditThisCookie export (raw cookies).
        """
        with open(self.storage_state, "r") as f:
            state = json.load(f)
        # If it has a "cookies" key, treat as cookies.json
        if "cookies" in state and "origins" not in state:
            return {"cookies": state["cookies"], "origins": []}
        return state

    def fetch(self, vanity: str) -> ProfileData:
        """Open the profile in a browser and capture all responses."""
        result = ProfileData(vanity=vanity)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=self.headless)
                context = browser.new_context(
                    storage_state=self._load_storage(),
                    user_agent=(
                        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    ),
                    viewport={"width": 1920, "height": 1080},
                    locale="en-US",
                    timezone_id="America/Los_Angeles",
                )
                page = context.new_page()

                captures: dict = {}
                def on_response(response):
                    try:
                        url = response.url
                        if self._should_capture(url, response.headers.get("content-type", "")):
                            body = response.body()
                            if body and len(body) > 100:
                                captures[url] = {
                                    "status": response.status,
                                    "content_type": response.headers.get("content-type", ""),
                                    "body": body,
                                }
                    except Exception:
                        pass
                page.on("response", on_response)

                page.goto(
                    f"https://www.linkedin.com/in/{vanity}/",
                    wait_until="domcontentloaded", timeout=30000,
                )
                page.wait_for_timeout(5000)
                if "auth_wall" in page.url or page.url.endswith("/authwall"):
                    result.error = (
                        "Session expired — please run `python server.py login` "
                        "to refresh storage_state.json"
                    )
                    context.close()
                    browser.close()
                    return result
                for _ in range(3):
                    page.evaluate("window.scrollBy(0, 600)")
                    page.wait_for_timeout(1500)
                page.wait_for_timeout(2000)
                main_html = page.content()
                captures["__main_html__"] = {
                    "status": 200,
                    "content_type": "text/html",
                    "body": main_html.encode("utf-8"),
                }

                for section in (
                    "experience", "education", "skills",
                    "projects", "honors",
                ):
                    try:
                        page.goto(
                            f"https://www.linkedin.com/in/{vanity}/details/{section}/",
                            wait_until="domcontentloaded", timeout=20000,
                        )
                        page.wait_for_timeout(4000)
                        for _ in range(3):
                            page.evaluate("window.scrollBy(0, 600)")
                            page.wait_for_timeout(1500)
                        page.wait_for_timeout(3000)
                        section_html = page.content()
                        if "auth_wall" in section_html:
                            continue
                        scoped_html = self._section_html(section_html, section)
                        captures[f"__detail_{section}__"] = {
                            "status": 200,
                            "content_type": "text/html",
                            "body": scoped_html.encode("utf-8"),
                        }
                        if section == "experience":
                            result.experience = self._parse_experience_dom(scoped_html)
                        elif section == "education":
                            result.education = self._parse_education_dom(scoped_html)
                        elif section == "skills":
                            result.skills = self._parse_skills_dom(scoped_html)
                    except Exception:
                        pass

                self._parse_captures(captures, vanity, result)
                result.raw_captures = {
                    u: {k: v for k, v in c.items() if k != "body"}
                    for u, c in captures.items()
                }
                self._parse_main_page(main_html, vanity, result)

                context.close()
                browser.close()
        except Exception as e:
            result.error = str(e)
        return result

    def _should_capture(self, url: str, content_type: str) -> bool:
        if any(x in url for x in [
            "static.licdn.com", "media.licdn.com", "platform.linkedin.com",
            "/preload", "/tscp-serving", "/litms/allowlist", ".css", ".js",
            ".woff", ".woff2", ".png", ".svg",
        ]):
            return False
        return True

    def _parse_captures(self, captures: dict, vanity: str, result: ProfileData) -> None:
        for url, c in captures.items():
            body = c["body"]
            if c["content_type"].startswith("application/json") or "graphql" in url or "voyager" in url:
                try:
                    j = json.loads(body)
                    self._extract_from_json(j, result)
                except Exception:
                    pass

    def _extract_from_json(self, j: dict, result: ProfileData) -> None:
        included = j.get("included", [])
        if not isinstance(included, list):
            return
        for ent in included:
            urn = ent.get("entityUrn", "")
            if not isinstance(urn, str):
                continue
            if urn.startswith("urn:li:fsd_profile:"):
                self._extract_top_card(ent, result)
            elif "fsd_position" in urn:
                self._extract_position(ent, result)
            elif "fsd_education" in urn:
                self._extract_education(ent, result)
            elif "fsd_skill" in urn:
                self._extract_skill(ent, result)
            elif "fsd_project" in urn:
                self._extract_project(ent, result)
            elif "fsd_honor" in urn or "fsd_award" in urn:
                self._extract_honor(ent, result)
            elif "fs_miniProfile" in urn:
                self._extract_contact(ent, result)

    def _extract_top_card(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        first = data.get("firstName", "")
        if first in ("Sign Up", "Already on LinkedIn", "Agree & Join LinkedIn"):
            return
        result.name = (
            f"{data.get('firstName', '')} {data.get('lastName', '')}"
        ).strip() or result.name
        result.headline = data.get("headline", "") or result.headline
        loc = data.get("location", {})
        if isinstance(loc, dict):
            result.location = loc.get("defaultLocalizedName", "") or result.location
        elif isinstance(loc, str):
            result.location = loc or result.location
        cc = data.get("connectionsCount")
        if cc is not None:
            result.connection_count = cc
        fc = data.get("followersCount")
        if fc is not None:
            result.follower_count = fc
        try:
            vimg = data["profilePicture"]["displayImageReference"]["vectorImage"]
            root = vimg.get("rootUrl", "")
            artifacts = vimg.get("artifacts", [])
            seg = ""
            for a in artifacts:
                if a.get("width", 0) >= 200:
                    seg = a.get("fileIdentifyingUrlPathSegment", "")
                    break
            if not seg and artifacts:
                seg = artifacts[-1].get("fileIdentifyingUrlPathSegment", "")
            if not seg.startswith("/"):
                seg = "/" + seg
            result.picture_url = root + seg
        except (KeyError, TypeError):
            pass
        result.about = data.get("summary", "") or result.about

    def _extract_position(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        title = data.get("title", "")
        co = data.get("companyName") or data.get("company") or {}
        if isinstance(co, dict):
            company = co.get("defaultLocalizedName", "") or co.get("name", "")
        else:
            company = str(co)
        if not (title or company):
            return
        dr = data.get("dateRange") or data.get("timePeriod") or {}
        start = end = ""
        if isinstance(dr, dict):
            s = dr.get("startDate") or {}
            e = dr.get("endDate") or {}
            if isinstance(s, dict):
                start = f"{s.get('month', '')}/{s.get('year', '')}".strip("/")
            if isinstance(e, dict):
                end = f"{e.get('month', '')}/{e.get('year', '')}".strip("/")
        loc_obj = data.get("locationName") or data.get("location") or {}
        if isinstance(loc_obj, dict):
            loc = loc_obj.get("defaultLocalizedName", "")
        else:
            loc = str(loc_obj)
        result.experience.append({
            "title": title,
            "company": company,
            "location": loc,
            "start_date": start,
            "end_date": end,
            "description": data.get("description", ""),
            "employment_type": data.get("employmentType", ""),
        })

    def _extract_education(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        s = data.get("schoolName") or data.get("school") or {}
        if isinstance(s, dict):
            school = s.get("defaultLocalizedName", "") or s.get("name", "")
        else:
            school = str(s)
        d = data.get("degreeName") or data.get("degree") or ""
        if isinstance(d, dict):
            d = d.get("defaultLocalizedName", "") or d.get("name", "")
        if not (school or d):
            return
        dr = data.get("dateRange") or data.get("timePeriod")
        start = end = ""
        if isinstance(dr, dict):
            s = dr.get("startDate") or {}
            e = dr.get("endDate") or {}
            if isinstance(s, dict):
                start = str(s.get("year", ""))
            if isinstance(e, dict):
                end = str(e.get("year", ""))
        result.education.append({
            "school": school,
            "degree": d,
            "start_date": start,
            "end_date": end,
            "grade": data.get("grade", ""),
        })

    def _extract_skill(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        name = data.get("name", "")
        if name:
            result.skills.append({"name": name})

    def _extract_project(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        title = data.get("title", "")
        if not title:
            return
        dr = data.get("dateRange") or data.get("timePeriod")
        start = end = ""
        if isinstance(dr, dict):
            s = dr.get("startDate") or {}
            e = dr.get("endDate") or {}
            if isinstance(s, dict):
                start = f"{s.get('month', '')}/{s.get('year', '')}".strip("/")
            if isinstance(e, dict):
                end = f"{e.get('month', '')}/{e.get('year', '')}".strip("/")
        result.projects.append({
            "title": title,
            "description": data.get("description", ""),
            "start_date": start,
            "end_date": end,
        })

    def _extract_honor(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        title = data.get("title", "")
        if not title:
            return
        issuer_obj = data.get("issuer") or data.get("issuerName") or {}
        if isinstance(issuer_obj, dict):
            issuer = issuer_obj.get("defaultLocalizedName", "") or issuer_obj.get("name", "")
        else:
            issuer = str(issuer_obj)
        dr = data.get("dateRange") or data.get("issueDate") or data.get("timePeriod") or {}
        date = ""
        if isinstance(dr, dict):
            s = dr.get("startDate") or dr
            if isinstance(s, dict):
                m_ = s.get("month", "")
                y = s.get("year", "")
                if m_ and y:
                    date = f"{m_}/{y}"
                elif y:
                    date = str(y)
        elif isinstance(dr, str):
            date = dr
        result.honors.append({"title": title, "issuer": issuer, "date": date})

    def _extract_contact(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        ci = data.get("publicContactInfo") or data
        if not isinstance(ci, dict):
            return
        result.contact_info.setdefault("email", ci.get("emailAddress", ""))
        result.contact_info.setdefault("twitter", "")
        for handle in ci.get("twitterHandles", []) or []:
            if isinstance(handle, dict) and "name" in handle:
                result.contact_info["twitter"] = handle["name"]
                break
        result.contact_info.setdefault("linkedin", f"https://www.linkedin.com/in/{result.vanity}")
        result.contact_info.setdefault("has_contact_link", bool(ci.get("emailAddress")))

    def _parse_main_page(self, html: str, vanity: str, result: ProfileData) -> None:
        if not result.name:
            m = _RSC_TITLE_RE.search(html)
            if m:
                title = m.group(1)
                if " | LinkedIn" in title:
                    title = title.split(" | LinkedIn")[0].strip()
                if title:
                    result.name = title
        if not result.about:
            m = re.search(
                r'<meta[^>]*name="description"[^>]*content="([^"]{20,1500})"',
                html,
            )
            if m:
                desc = m.group(1)
                if " | LinkedIn" in desc:
                    desc = desc.split(" | LinkedIn")[0]
                if "LinkedIn" not in desc or desc != desc[:50]:
                    result.about = desc
        if not result.connection_count:
            m = re.search(r"(\d+)\+?\s*connections", html)
            if m:
                try:
                    result.connection_count = int(m.group(1))
                except ValueError:
                    pass
        if not result.follower_count:
            m = re.search(r"([\d,]+)\s*followers", html, re.IGNORECASE)
            if m:
                try:
                    result.follower_count = int(m.group(1).replace(",", ""))
                except ValueError:
                    pass

    def _parse_section_dom(self, html: str) -> list:
        text_blocks = []
        for m in re.finditer(r'<p[^>]*>(.*?)</p>', html, re.DOTALL):
            text = re.sub(r'<[^>]+>', '', m.group(1)).strip()
            text = _unescape(text)
            if text and len(text) < 200:
                text_blocks.append(text)
        for m in re.finditer(r'<span[^>]*>(.*?)</span>', html, re.DOTALL):
            text = re.sub(r'<[^>]+>', '', m.group(1)).strip()
            text = _unescape(text)
            if text and len(text) < 200:
                text_blocks.append(text)
        deduped = []
        prev = None
        for t in text_blocks:
            if t != prev:
                deduped.append(t)
            prev = t
        return deduped

    def _section_html(self, html: str, section: str) -> str:
        keys = {
            "experience": ["ExperienceDetailsSection", "experienceDetails"],
            "education": ["EducationDetailsSection", "educationDetails"],
            "skills": ["SkillsDetailsSection", "skillsDetails"],
            "projects": ["ProjectsDetailsSection", "projectsDetails"],
            "honors": ["HonorsDetailsSection", "honorsDetails"],
        }
        targets = keys.get(section, [section])
        for target in targets:
            for pat in (
                rf'id="[^"]*{target}"',
                rf'componentkey="[^"]*{target}"',
                rf'data-testid="[^"]*{target}"',
            ):
                m = re.search(pat, html)
                if m:
                    start = m.start()
                    end = html.find("</section>", start)
                    if end < 0:
                        end = html.find("</main>", start)
                    if end > start:
                        return html[start:end]
        return html

    def _parse_experience_dom(self, html: str) -> list:
        out = []
        for m in re.finditer(
            r'<a[^>]*href="https://www\.linkedin\.com/in/[^/]+/details/experience/edit/forms/\d+"[^>]*>(.*?)</a>',
            html, re.DOTALL
        ):
            block = m.group(1)
            texts = []
            for tm in re.finditer(r'<p[^>]*>(.*?)</p>', block, re.DOTALL):
                t = re.sub(r'<[^>]+>', '', tm.group(1)).strip()
                t = _unescape(t)
                if t and len(t) < 300:
                    texts.append(t)
            if len(texts) >= 2:
                title = texts[0]
                co = texts[1]
                duration = texts[2] if len(texts) > 2 else ""
                location = texts[3] if len(texts) > 3 else ""
                company = co
                emp_type = ""
                if "·" in co:
                    parts = [p.strip() for p in co.split("·")]
                    company = parts[0]
                    emp_type = " · ".join(parts[1:])
                out.append({
                    "title": title,
                    "company": company,
                    "employment_type": emp_type,
                    "duration": duration,
                    "location": location,
                })
        return out

    def _parse_education_dom(self, html: str) -> list:
        out = []
        for m in re.finditer(
            r'<a[^>]*href="https://www\.linkedin\.com/in/[^/]+/details/education/edit/forms/\d+"[^>]*>(.*?)</a>',
            html, re.DOTALL
        ):
            block = m.group(1)
            texts = []
            for tm in re.finditer(r'<p[^>]*>(.*?)</p>', block, re.DOTALL):
                t = re.sub(r'<[^>]+>', '', tm.group(1)).strip()
                t = _unescape(t)
                if t and len(t) < 300:
                    texts.append(t)
            if len(texts) >= 2:
                school = texts[0]
                degree = texts[1]
                start_date = texts[2] if len(texts) > 2 else ""
                grade_or_activity = texts[3] if len(texts) > 3 else ""
                out.append({
                    "school": school,
                    "degree": degree,
                    "start_date": start_date,
                    "end_date": "",
                    "grade": grade_or_activity,
                })
        return out

    def _parse_skills_dom(self, html: str) -> list:
        out = []
        blocks = self._parse_section_dom(html)
        skip_exact = {
            "Home", "My Network", "Jobs", "Messaging", "Notifications", "Me",
            "For Business", "Hire with AI", "Profile languageEnglish",
            "English", "Skip to main content", "Skip to primary content",
            "Skip to aside", "Skip to footer", "Ad Options",
            "Skills", "Endorsements", "Add endorsement",
            "About", "Show all", "Loading", "I\u2019m looking for\u2026",
        }
        seen = set()
        for b in blocks:
            if b in skip_exact or not b or b.startswith(("http", "Skip", "I’m", "I\u2019m")):
                continue
            if 2 <= len(b) <= 60 and b not in seen:
                if any(s in b.lower() for s in [
                    "skill", "endorsement", "show all", "add ", "loading",
                    "you're endorsed", "you've endorsed",
                ]):
                    continue
                seen.add(b)
                out.append({"name": b})
        return out


def fetch_profile(vanity: str, storage_state: str = "storage_state.json",
                  headless: bool = True) -> dict:
    """Fetch a LinkedIn profile and return its data as a dict."""
    browser = LinkedInBrowser(storage_state=storage_state, headless=headless)
    result = browser.fetch(vanity)
    return result.to_dict()
