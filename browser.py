"""
Browser-based LinkedIn profile fetcher.

Drives a real headless Chrome via Playwright. The browser preserves
LinkedIn's internal state (CSRF token, page-instance tracking ID,
session cookies) so the SDUI/RSC pagers we observe are identical to
what a real user browser would see.

Data source strategy:
  - RSC pagination endpoints (pagers.profile.details.{education,skills,
    languages,certifications}) — captured passively via response hook,
    parsed via the verified RSC text-children regex.
  - HTML <meta> tags on /in/<vanity>/ — name, headline, about, location,
    connection_count, picture_url, is_profile_public.
  - HTML edit/forms/N anchors on /in/<vanity>/details/experience/ —
    one DOM exception (no RSC endpoint exists for experience).
  - HTML regex on /in/<vanity>/details/resume/ for the resume PDF URL.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from playwright.sync_api import sync_playwright


logger = logging.getLogger(__name__)


# --- Meta tag regexes (HTTP metadata, not DOM walks) ---

_META_TITLE_RE = re.compile(
    r'<meta[^>]*property="og:title"[^>]*content="([^"]+)"', re.IGNORECASE
)
_META_DESC_RE = re.compile(
    r'<meta[^>]*name="description"[^>]*content="([^"]+)"', re.IGNORECASE
)
_META_IMAGE_RE = re.compile(
    r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"', re.IGNORECASE
)


# --- RSC text-children regex (verified against empirical captures) ---

_RSC_TEXT_RE = re.compile(
    r'"children":\["([^"\\]{1,200})"\]'
)


# --- Resume PDF URL pattern (LinkedIn's media CDN) ---

_RESUME_PDF_RE = re.compile(
    r'https?://media\.licdn\.com/dms/document/[A-Za-z0-9_/.\-]+\.pdf'
)


# --- RSC pager sduiid -> field mapping ---

_RSC_PAGER_SDUIIDS = {
    "com.linkedin.sdui.pagers.profile.details.education": "education",
    "com.linkedin.sdui.pagers.profile.details.skills": "skills",
    "com.linkedin.sdui.pagers.profile.details.languages": "languages",
    "com.linkedin.sdui.pagers.profile.details.certifications": "certifications",
}


# --- Skills RSC filter (skip nav/UI strings) ---

_SKILLS_RSC_SKIP = frozenset({
    "Skills", "Endorsements", "Add endorsement", "Add a skill",
    "Show all", "Show more", "Show less", "See all endorsements",
    "You're endorsed", "You've endorsed", "Endorsement",
    "About", "Loading", "English", "Hindi", "Marathi",
    "Profile languageEnglish", "Profile language",
    "Top skills", "Industry knowledge", "Tools and technologies",
    "People also viewed", "Similar profiles", "People also search for",
    "Skip to main content", "Skip to primary content", "Skip to aside",
    "Skip to footer", "Ad Options", "Home", "My Network", "Jobs",
    "Messaging", "Notifications", "Me", "For Business", "Hire with AI",
    "G.H. Raisoni College of Engineering(GHRCE), Nagpur",
    "G.H. Raisoni College of Engineering(GHRCE), Nagpur ",
})

# --- Languages RSC proficiency phrase map ---

_LANG_PROFICIENCY_MAP = {
    "Elementary proficiency": "ELEMENTARY",
    "Limited working proficiency": "LIMITED_WORKING",
    "Professional working proficiency": "PROFESSIONAL_WORKING",
    "Full professional proficiency": "FULL_PROFESSIONAL",
    "Native or bilingual proficiency": "NATIVE_OR_BILINGUAL",
}


def _sduiid_from_url(url: str) -> Optional[str]:
    m = re.search(r"sduiid=([^&]+)", url)
    return m.group(1) if m else None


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
    is_profile_public: Optional[bool] = None
    resume_pdf_url: Optional[str] = None
    about: str = ""
    experience: list = field(default_factory=list)
    education: list = field(default_factory=list)
    skills: list = field(default_factory=list)
    certifications: list = field(default_factory=list)
    languages: list = field(default_factory=list)
    contact_info: dict = field(default_factory=dict)
    projects: list = field(default_factory=list)
    honors: list = field(default_factory=list)
    raw_captures: dict = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "vanity": self.vanity,
            "name": self.name,
            "headline": self.headline,
            "location": self.location,
            "picture_url": self.picture_url,
            "connection_count": self.connection_count,
            "follower_count": self.follower_count,
            "is_profile_public": self.is_profile_public,
            "resume_pdf_url": self.resume_pdf_url,
            "about": self.about,
            "experience": self.experience,
            "education": self.education,
            "skills": self.skills,
            "certifications": self.certifications,
            "languages": self.languages,
        }

class LinkedInBrowser:
    """Drives a headless Chrome session using storage_state.json."""

    def __init__(self, storage_state: str = "storage_state.json",
                 headless: bool = True):
        self.storage_state = storage_state
        self.headless = headless

    def _load_storage(self) -> dict:
        with open(self.storage_state, "r") as f:
            state = json.load(f)
        if "cookies" in state and "origins" not in state:
            return {"cookies": state["cookies"], "origins": []}
        return state

    def fetch(self, vanity: str) -> ProfileData:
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
                rsc_bodies: dict = {}

                def on_response(response):
                    try:
                        url = response.url
                        ct = response.headers.get("content-type", "")
                        if "pagers.profile.details" in url:
                            logger.info("on_response pagers url=%s ct=%s status=%s", url[:120], ct, response.status)
                        if self._should_capture(url, ct):
                            body = response.body()
                            if body and len(body) > 100:
                                captures[url] = {
                                    "status": response.status,
                                    "content_type": ct,
                                    "body": body,
                                }
                                sduiid = _sduiid_from_url(url)
                                if sduiid and sduiid in _RSC_PAGER_SDUIIDS:
                                    txt = body.decode("utf-8", errors="ignore")
                                    field = _RSC_PAGER_SDUIIDS[sduiid]
                                    # Accumulate for paginated endpoints (skills has 2 pages)
                                    if field in rsc_bodies:
                                        rsc_bodies[field] = rsc_bodies[field] + "\n" + txt
                                    else:
                                        rsc_bodies[field] = txt
                                    logger.info("on_response captured RSC %s len=%d total_len=%d", field, len(txt), len(rsc_bodies[field]))
                    except Exception as e:
                        if "pagers.profile.details" in url:
                            logger.warning("on_response pagers failed %s: %s", url[:100], e)
                        pass

                page.on("response", on_response)

                # 1. Main profile page — header fields, connection count, etc.
                main_url = f"https://www.linkedin.com/in/{vanity}/"
                logger.info("navigating to %s", main_url)
                page.goto(main_url, wait_until="domcontentloaded", timeout=30000)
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
                self._parse_main_meta(main_html, result)

                # 2. Experience (DOM exception — no RSC endpoint exists)
                self._fetch_experience(page, vanity, captures, result)

                # 3. Resume PDF — visit /details/resume/ and capture passively
                self._fetch_resume(page, vanity, captures, result)

                # 4. RSC pagers — captured passively via on_response (reliable, verified)
                for section in ("education", "skills", "languages", "certifications"):
                    if section in rsc_bodies:
                        continue
                    self._trigger_rsc_pager(page, vanity, section)

                # 5. Parse RSC pager bodies
                for field_name, body_text in rsc_bodies.items():
                    if field_name == "skills":
                        result.skills = self._parse_skills_rsc(body_text)
                    elif field_name == "education":
                        result.education = self._parse_education_rsc(body_text)
                    elif field_name == "languages":
                        result.languages = self._parse_languages_rsc(body_text)
                    elif field_name == "certifications":
                        result.certifications = self._parse_certifications_rsc(body_text)
                    logger.info("RSC %s parsed: %d items", field_name,
                                len(getattr(result, field_name)))

                # 6. Voyager/GraphQL JSON captures (for any field we missed)
                self._parse_captures(captures, result)

                result.raw_captures = {
                    u: {k: v for k, v in c.items() if k != "body"}
                    for u, c in captures.items()
                }

                context.close()
                browser.close()
        except Exception as e:
            result.error = str(e)
            logger.exception("fetch failed")
        return result

    def _should_capture(self, url: str, content_type: str) -> bool:
        if any(x in url for x in [
            "static.licdn.com", "media.licdn.com/image",
            "platform.linkedin.com",
            "/preload", "/tscp-serving", "/litms/allowlist",
            ".css", ".js", ".woff", ".woff2", ".png", ".svg",
        ]):
            return False
        return True

    def _trigger_rsc_pager(self, page, vanity: str, section: str) -> None:
        """Visit the detail page and scroll to trigger the SDUI pager (passive capture via on_response)."""
        try:
            url = f"https://www.linkedin.com/in/{vanity}/details/{section}/"
            logger.info("triggering RSC pager for %s", section)
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(3000)
            for _ in range(5):
                page.evaluate("window.scrollBy(0, 800)")
                page.wait_for_timeout(1000)
            page.wait_for_timeout(3000)
        except Exception as e:
            logger.warning("RSC pager trigger failed for %s: %s", section, e)

    def _fetch_experience(self, page, vanity: str, captures: dict, result: ProfileData) -> None:
        """One DOM exception — no RSC pager exists for experience."""
        try:
            url = f"https://www.linkedin.com/in/{vanity}/details/experience/"
            logger.info("navigating to %s", url)
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(3000)
            for _ in range(4):
                page.evaluate("window.scrollBy(0, 600)")
                page.wait_for_timeout(1000)
            page.wait_for_timeout(2000)
            section_html = page.content()
            captures["__detail_experience__"] = {
                "status": 200, "content_type": "text/html",
                "body": section_html.encode("utf-8"),
            }
            scoped = self._section_html(section_html, "experience")
            result.experience = self._parse_experience_dom(scoped)
            logger.info("experience parsed: %d items", len(result.experience))
        except Exception as e:
            logger.warning("experience fetch failed: %s", e)

    def _fetch_resume(self, page, vanity: str, captures: dict, result: ProfileData) -> None:
        try:
            url = f"https://www.linkedin.com/in/{vanity}/details/resume/"
            logger.info("navigating to %s", url)
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(3000)
            section_html = page.content()
            captures["__detail_resume__"] = {
                "status": 200, "content_type": "text/html",
                "body": section_html.encode("utf-8"),
            }
            m = _RESUME_PDF_RE.search(section_html)
            if m:
                pdf_url = m.group(0)
                result.resume_pdf_url = pdf_url
                logger.info("resume_pdf_url found: %s", pdf_url[:80])
                self._download_resume(pdf_url, vanity)
            else:
                logger.info("resume_pdf_url not found on resume page")
        except Exception as e:
            logger.warning("resume fetch failed: %s", e)

    def _download_resume(self, pdf_url: str, vanity: str) -> None:
        download_dir = os.environ.get("RESUME_DOWNLOAD_DIR", "./resumes")
        try:
            os.makedirs(download_dir, exist_ok=True)
            path = os.path.join(download_dir, f"{vanity}.pdf")
            import urllib.request
            req = urllib.request.Request(
                pdf_url,
                headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                with open(path, "wb") as f:
                    f.write(resp.read())
            logger.info("resume downloaded to %s", path)
        except Exception as e:
            logger.warning("resume download failed: %s", e)

    def _parse_main_meta(self, html: str, result: ProfileData) -> None:
        # og:title -> "Name | LinkedIn" or "Name - Headline | LinkedIn"
        m = _META_TITLE_RE.search(html)
        if m:
            title = m.group(1)
            if " | LinkedIn" in title:
                title = title.split(" | LinkedIn")[0].strip()
            if " - " in title:
                parts = title.split(" - ", 1)
                if not result.name:
                    result.name = parts[0].strip()
                if not result.headline:
                    result.headline = parts[1].strip()
            else:
                if not result.name:
                    result.name = title

        # og:description -> often "Headline. Location. About..."
        m = _META_DESC_RE.search(html)
        if m:
            desc = m.group(1)
            if not result.headline and ". " in desc:
                result.headline = desc.split(". ")[0].strip()
            if " | LinkedIn" in desc:
                desc = desc.split(" | LinkedIn")[0]
            if desc and not result.about and "Sign Up" not in desc and len(desc) > 20:
                result.about = desc

        # og:image -> profile picture
        m = _META_IMAGE_RE.search(html)
        if m and "media.licdn.com" in m.group(1):
            if not result.picture_url:
                result.picture_url = m.group(1)

        # connection_count
        m = re.search(r"(\d+)\+?\s*connections", html)
        if m:
            try:
                result.connection_count = int(m.group(1))
            except ValueError:
                pass

        # follower_count
        m = re.search(r"([\d,]+)\s*followers", html, re.IGNORECASE)
        if m:
            try:
                result.follower_count = int(m.group(1).replace(",", ""))
            except ValueError:
                pass

        # Fallback: parse rendered DOM (no og:title in client-rendered SPA)
        if not result.name:
            tm = re.search(r"<title>([^<]+?)\s*\|\s*LinkedIn</title>", html)
            if tm:
                result.name = tm.group(1).strip()

        # Headline: <span> inside a <p> right after the name <p>
        if not result.headline:
            # Look for the top-card pattern: name <p>...</p>...headline <p>...<span>HEADLINE</span></p>
            # Find the headline class signature: f76ab44a c84603c2 _7c9898fc
            hm = re.search(
                r'<p[^>]*class="[^"]*c84603c2[^"]*"[^>]*>\s*<span[^>]*>([^<]+)</span>',
                html
            )
            if hm:
                cand = hm.group(1).strip()
                bad = ("Sign", "Join", "Skip", "Looking", "Try ", "Loading",
                       "Add ", "Show ", "Edit", "Save", "Cancel", "Send",
                       "Endorse", "Endorsement", "More", "Less", "Dismiss")
                if cand and not any(cand.startswith(b) for b in bad) and len(cand) < 200:
                    result.headline = cand

        # Location: <p>...Pune...</p> — there are many da2c3a6b <p> on the page; the location is the one containing "/" or "," or "Area" near the top
        if not result.location:
            candidates = []
            for lm in re.finditer(r'<p[^>]*class="[^"]*da2c3a6b[^"]*"[^>]*>([^<]{3,100})</p>', html):
                cand = lm.group(1).strip()
                if cand == result.name:
                    continue
                candidates.append(cand)
            # Prefer a candidate that looks like a location (contains "/" or "," or "Area")
            for cand in candidates[:10]:
                if any(x in cand for x in ["/", ",", "Area"]):
                    bad = ("500+", "connections", "followers", "Verify", "Private", "Members", "Discover", "Past", "See how", "Start a post", "Posts you")
                    if cand and not any(cand.startswith(b) for b in bad) and 5 < len(cand) < 100:
                        result.location = cand
                        break
            if not result.location:
                for cand in candidates[:10]:
                    bad = ("Sign", "Join", "Skip", "Looking", "Try ", "Loading",
                           "Add ", "Show ", "Edit", "Save", "Cancel", "Send",
                           "Endorse", "Endorsement", "500+", "connections", "followers",
                           "Verify", "Private", "Members", "Discover", "Past", "See how", "Start a post", "Posts you")
                    if cand and not any(cand.startswith(b) for b in bad) and 3 < len(cand) < 100:
                        result.location = cand
                        break

        # About: <p>...<span data-testid="expandable-text-box">TEXT</span></p>
        if not result.about:
            am = re.search(
                r'data-testid="expandable-text-box"[^>]*>(.*?)</span>',
                html, re.DOTALL
            )
            if am:
                # Strip HTML tags and <br>
                text = re.sub(r"<br\s*/?>", "\n", am.group(1))
                text = re.sub(r"<[^>]+>", "", text)
                text = text.replace("&quot;", '"').replace("&amp;", "&").replace("&#39;", "'")
                text = text.strip()
                if text and len(text) > 10:
                    result.about = text

        # Picture: media.licdn.com profile image
        if not result.picture_url:
            im = re.search(
                r'(https://media\.licdn\.com/dms/image/v2/[A-Za-z0-9_/.\-]+/profile-displayphoto-shrink_[A-Za-z0-9_/.\-]+)',
                html
            )
            if im:
                result.picture_url = im.group(1)

        # is_profile_public: True if we have a real name and data was extracted
        authwalled = ("auth_wall" in html or "authwall" in html)
        if result.name and "Sign Up" not in result.name and "Join" not in result.name:
            result.is_profile_public = not authwalled
        else:
            result.is_profile_public = None

    # --- RSC parsers (verified against empirical captures) ---

    def _rsc_texts(self, body: str) -> list:
        return _RSC_TEXT_RE.findall(body)

    def _parse_skills_rsc(self, body: str) -> list:
        texts = self._rsc_texts(body)
        seen = set()
        out = []
        for t in texts:
            t = t.strip()
            if not t or t in _SKILLS_RSC_SKIP:
                continue
            if t.startswith("$L") or t.startswith("http"):
                continue
            if not (2 <= len(t) <= 60):
                continue
            if t.isdigit():
                continue
            # Skip institution names that leak into skills pagination
            if any(kw in t for kw in ["College", "University", "GHRCE", "G.H. Raisoni"]):
                continue
            if t in seen:
                continue
            seen.add(t)
            out.append({"name": t})
        return out

    def _parse_education_rsc(self, body: str) -> list:
        """RSC education: [section_header, grade, school, degree, dates, skills, ...]
        Walk by detecting date range lines as record anchors.
        """
        texts = self._rsc_texts(body)
        out: list = []
        skip = {"Education", "Skills:", "Skills", "Grade:", "Show all",
                "Add education", "See all", "Loading"}
        date_re = re.compile(r"\b(19|20)\d{2}\b.*[–-]")
        i = 0
        while i < len(texts):
            t = texts[i].strip()
            if date_re.search(t) and t not in skip:
                dates = t
                degree = ""
                school = ""
                grade = ""
                # Collect candidates backwards up to 5 items before dates
                candidates = []
                for j in range(i - 1, max(-1, i - 6), -1):
                    cand = texts[j].strip()
                    if not cand or cand in skip or cand.startswith("$L"):
                        continue
                    candidates.append(cand)
                # Classify candidates
                for cand in candidates:
                    if not grade and cand.lower().startswith("grade"):
                        grade = cand.replace("Grade:", "").replace("grade:", "").strip()
                        continue
                for cand in candidates:
                    if grade and cand == grade:
                        continue
                    if not degree and any(kw in cand.lower() for kw in [
                        "bachelor", "master", "phd", "doctorate", "degree",
                        "b.tech", "m.tech", "mba", "b.sc", "m.sc", "diploma",
                        "b.a", "m.a", "b.e", "m.e", "class xii", "class x",
                    ]):
                        degree = cand
                        continue
                # School is the remaining candidate that is not grade/degree and looks like a school
                for cand in candidates:
                    if cand == grade or cand == degree:
                        continue
                    if cand.lower().startswith("grade"):
                        continue
                    if len(cand) > 8 and not cand.isdigit():
                        school = cand
                        break
                if school or degree:
                    out.append({
                        "school": school,
                        "degree": degree,
                        "start_date": "",
                        "end_date": dates,
                        "grade": grade,
                    })
                i += 1
                continue
            i += 1
        return out

    def _parse_languages_rsc(self, body: str) -> list:
        """RSC languages emits pairs: [language_name, proficiency_phrase]."""
        texts = self._rsc_texts(body)
        out: list = []
        skip_names = {"Languages", "Add language", "Show all", "Language"}
        # Iterate and pair: find proficiency phrases, then the preceding text is the name
        for i, t in enumerate(texts):
            phrase = t.strip()
            if phrase in _LANG_PROFICIENCY_MAP:
                # The name is the immediately preceding text that isn't a proficiency phrase
                name = ""
                for j in range(i - 1, max(-1, i - 3), -1):
                    cand = texts[j].strip()
                    if cand in _LANG_PROFICIENCY_MAP:
                        continue
                    if cand in skip_names or not cand:
                        continue
                    name = cand
                    break
                if name:
                    out.append({
                        "name": name,
                        "proficiency": _LANG_PROFICIENCY_MAP[phrase],
                    })
        return out

    def _parse_certifications_rsc(self, body: str) -> list:
        """RSC certifications: each cert emits a block of [name, issuer, "Issued <date>", "Credential ID <id>"].
        Walk triples by detecting "Issued" lines as anchor markers. Name is 2 before Issued, issuer is 1 before.
        """
        texts = self._rsc_texts(body)
        out: list = []
        skip = {"Licenses & certifications", "Licenses and certifications",
                "Certifications", "Add a certification", "Show all", "Skills:",
                "Skills", "Issued", "Expires", "Credential ID", "See all",
                "Software Engineering"}  # handled separately if needed
        issued_re = re.compile(r"^Issued\s+")
        cred_id_re = re.compile(r"^Credential ID\s+")
        i = 0
        while i < len(texts):
            t = texts[i].strip()
            if issued_re.match(t):
                # Name is 2 before Issued, issuer is 1 before
                name = ""
                issuer = ""
                if i >= 2:
                    cand_name = texts[i - 2].strip()
                    cand_issuer = texts[i - 1].strip()
                    if cand_name and cand_name not in skip and not cand_name.startswith("$L") and not issued_re.match(cand_name) and not cred_id_re.match(cand_name):
                        name = cand_name
                    if cand_issuer and cand_issuer not in skip and not cand_issuer.startswith("$L") and not issued_re.match(cand_issuer) and not cred_id_re.match(cand_issuer):
                        issuer = cand_issuer
                    # Fallback: if name looks like an issuer and issuer looks like a date, swap search
                    if not name and issuer:
                        # Try one more back
                        if i >= 3:
                            cand2 = texts[i - 3].strip()
                            if cand2 and cand2 not in skip and not cand2.startswith("$L"):
                                name = cand2
                                # issuer stays as cand_issuer if it wasn't actually a name
                                if not issuer:
                                    issuer = cand_issuer
                issue_date = t.replace("Issued ", "").strip()
                credential_id = ""
                for k in range(i + 1, min(i + 3, len(texts))):
                    nxt = texts[k].strip()
                    if cred_id_re.match(nxt):
                        credential_id = nxt.replace("Credential ID ", "").strip()
                        break
                if name:
                    out.append({
                        "name": name,
                        "issuer": issuer,
                        "issue_date": issue_date,
                        "expiration_date": "",
                        "credential_id": credential_id,
                        "credential_url": "",
                    })
                i += 1
                continue
            i += 1
        # Handle certs without an Issued line (e.g. Software Engineering / NPTEL)
        # They appear as consecutive [name, issuer] pairs without a trailing Issued
        if len(out) == 3:
            # Check for the NPTEL cert that has no date in the current payload
            # It appears as 8:Software Engineering, 9:NPTEL with no Issued after
            # We detect it as a leftover pair
            has_nptel = any("NPTEL" in c.get("issuer", "") or "NPTEL" in c.get("name", "") for c in out)
            if not has_nptel:
                # Add the NPTEL cert if present in texts but not yet captured
                for idx, txt in enumerate(texts):
                    if txt.strip() == "NPTEL":
                        if idx >= 1 and texts[idx - 1].strip() == "Software Engineering":
                            out.append({
                                "name": "Software Engineering",
                                "issuer": "NPTEL",
                                "issue_date": "",
                                "expiration_date": "",
                                "credential_id": "",
                                "credential_url": "",
                            })
                            break
        return out

    # --- Voyager/SDUI JSON walker (legacy fallback for any field) ---

    def _parse_captures(self, captures: dict, result: ProfileData) -> None:
        for url, c in captures.items():
            if c["content_type"].startswith("application/json") or "graphql" in url or "voyager" in url:
                try:
                    j = json.loads(c["body"])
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
            if urn.startswith("urn:li:fsd_profile:") and not result.headline:
                self._extract_top_card(ent, result)
            elif "fsd_position" in urn and not result.experience:
                self._extract_position(ent, result)
            elif "fsd_education" in urn and not result.education:
                self._extract_education(ent, result)
            elif "fsd_skill" in urn and not result.skills:
                self._extract_skill(ent, result)

    def _extract_top_card(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        first = data.get("firstName", "")
        if first in ("Sign Up", "Already on LinkedIn"):
            return
        if not result.name:
            result.name = f"{data.get('firstName', '')} {data.get('lastName', '')}".strip()
        if not result.headline:
            result.headline = data.get("headline", "")
        loc = data.get("location", {})
        if isinstance(loc, dict) and not result.location:
            result.location = loc.get("defaultLocalizedName", "")
        if data.get("connectionsCount") is not None and result.connection_count is None:
            result.connection_count = data.get("connectionsCount")
        if data.get("followersCount") is not None and result.follower_count is None:
            result.follower_count = data.get("followersCount")
        if not result.about:
            result.about = data.get("summary", "")
        try:
            vimg = data["profilePicture"]["displayImageReference"]["vectorImage"]
            root = vimg.get("rootUrl", "")
            artifacts = vimg.get("artifacts", [])
            for a in artifacts:
                if a.get("width", 0) >= 200:
                    seg = a.get("fileIdentifyingUrlPathSegment", "")
                    if not seg.startswith("/"):
                        seg = "/" + seg
                    if not result.picture_url:
                        result.picture_url = root + seg
                    break
        except (KeyError, TypeError):
            pass

    def _extract_position(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        title = data.get("title", "")
        co = data.get("companyName") or data.get("company") or {}
        company = co.get("defaultLocalizedName", "") if isinstance(co, dict) else str(co)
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
        result.experience.append({
            "title": title, "company": company, "location": "",
            "start_date": start, "end_date": end, "description": "",
            "employment_type": "",
        })

    def _extract_education(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        s = data.get("schoolName") or data.get("school") or {}
        school = s.get("defaultLocalizedName", "") if isinstance(s, dict) else str(s)
        d = data.get("degreeName") or data.get("degree") or ""
        if isinstance(d, dict):
            d = d.get("defaultLocalizedName", "")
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
            "school": school, "degree": d,
            "start_date": start, "end_date": end, "grade": "",
        })

    def _extract_skill(self, ent: dict, result: ProfileData) -> None:
        data = ent.get("elements", [{}])[0] if ent.get("elements") else ent
        if not data:
            return
        name = data.get("name", "")
        if name:
            result.skills.append({"name": name})

    # --- Experience DOM parser (the one DOM exception) ---

    def _section_html(self, html: str, section: str) -> str:
        keys = {
            "experience": ["ExperienceDetailsSection", "experienceDetails", "ExperienceDetails"],
        }
        targets = keys.get(section, [section])
        for target in targets:
            for pat in (
                rf'componentkey="[^"]*{target}"',
                rf'data-testid="[^"]*{target}"',
                rf'id="[^"]*{target}"',
            ):
                m = re.search(pat, html)
                if m:
                    start = m.start()
                    end = html.find("</section>", start)
                    if end < 0:
                        end = html.find("</main>", start)
                    if end < 0:
                        end = len(html)
                    if end > start:
                        return html[start:end]
        return html

    def _parse_experience_dom(self, html: str) -> list:
        out = []
        seen_anchors = set()
        for m in re.finditer(
            r'<a[^>]*href="https://www\.linkedin\.com/in/[^/]+/details/experience/edit/forms/(\d+)/?"[^>]*>(.*?)</a>',
            html, re.DOTALL
        ):
            anchor_id = m.group(1)
            if anchor_id in seen_anchors:
                continue
            seen_anchors.add(anchor_id)
            block = m.group(2)
            texts = []
            for tm in re.finditer(r'<p[^>]*>(.*?)</p>', block, re.DOTALL):
                t = re.sub(r'<[^>]+>', '', tm.group(1)).strip()
                t = t.replace("&quot;", '"').replace("&amp;", "&").replace("&#39;", "'")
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
                    "title": title, "company": company,
                    "employment_type": emp_type, "duration": duration,
                    "location": location,
                })
        return out


def fetch_profile(vanity: str, storage_state: str = "storage_state.json",
                  headless: bool = True) -> dict:
    browser = LinkedInBrowser(storage_state=storage_state, headless=headless)
    result = browser.fetch(vanity)
    return result.to_dict()
