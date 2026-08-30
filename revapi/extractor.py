"""
Per-field extractors for LinkedIn profile data.

Given a `Captures` object (a list of HTTP responses captured from the
browser by `revapi.capture`), extract the data we need to populate
a `ProfileData` model.

Two strategies:
  - REGEX: extract from JSON or RSC bodies using known patterns.
  - SLM: when regex fails, send a small portion of the captured bodies
    to a local or remote SLM and ask it to extract the field as JSON.

Each field has a primary regex extractor and an optional SLM fallback.
The runtime path in `engine.scraper.scraper_v2` is expected to call
`extract_profile_data(captures, slm_client=...)` and get a
`ProfileData` back.

This module does NOT depend on the DOM. It reads only the response
bodies (JSON or RSC text) the browser captures. That's the
"reversing" layer: we know what the wire format looks like, we
extract fields from it.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Optional

from revapi.capture import CapturedResponse, Captures


logger = logging.getLogger(__name__)


# ---------- Regex helpers ----------

# A regex that extracts a JSON string value for a key, e.g.
# `"firstName":"Bill"` -> "Bill"
# Handles escaped characters (basic \", \\).
def _json_string(rx_text: str, key: str) -> Optional[str]:
    """Extract a JSON string value for a key from arbitrary text."""
    pattern = (
        rf'"{re.escape(key)}"\s*:\s*"'
        r'((?:[^"\\]|\\.)*)'
        r'"'
    )
    m = re.search(pattern, rx_text)
    if not m:
        return None
    return m.group(1).replace('\\"', '"').replace("\\\\", "\\")


def _json_number(rx_text: str, key: str) -> Optional[int]:
    pattern = rf'"{re.escape(key)}"\s*:\s*(\d+)'
    m = re.search(pattern, rx_text)
    if not m:
        return None
    try:
        return int(m.group(1))
    except (ValueError, TypeError):
        return None


def _json_field(rx_text: str, key: str) -> Optional[str]:
    """Extract a JSON string OR number value as a string."""
    s = _json_string(rx_text, key)
    if s is not None:
        return s
    n = _json_number(rx_text, key)
    if n is not None:
        return str(n)
    return None


# ---------- RSC line helpers ----------

# A line in an RSC payload looks like: `9:["$","p",null,{"children":["TEXT"]}]`
# We extract lines that contain a `p` (or other tag) with `children:["..."]`
def _rsc_p_blocks(body_text: str) -> list[tuple[int, str]]:
    """Walk every line of an RSC body and return (line_idx, p_text).

    Lazy references ($L<n>) are returned as raw strings; the caller
    can decide whether to resolve them.
    """
    out = []
    for line in body_text.splitlines():
        m = re.match(r"^([0-9a-fA-F]+):", line.strip())
        if not m:
            continue
        idx_str = m.group(1)
        # Find the LAST `["$","p",null,{"...","children":["TEXT"]}]` on
        # the line. LinkedIn's RSC can have nested objects (style, etc.)
        # before the children key, so we can't use a `[^}]*?` non-greedy
        # match (that fails on nested `{`).
        for tag in ("p", "span", "h1", "h2", "h3"):
            m2 = re.search(
                rf'\["\$","{tag}",null,(?:.*?)"children":\["([^"\\]*(?:\\.[^"\\]*)*)"\]',
                line,
            )
            if m2:
                text = m2.group(1)
                text = text.replace('\\"', '"').replace("\\\\", "\\")
                try:
                    idx_int = int(idx_str, 16) if not idx_str.isdigit() else int(idx_str)
                except ValueError:
                    idx_int = 999
                out.append((idx_int, text))
                break
    return out


def _rsc_resolve_lazy_refs(body_text: str, root_idx: str = "0",
                           max_depth: int = 5) -> dict[str, str]:
    """Walk the RSC body starting from `root_idx`, following $L<n> refs.

    Returns {line_idx: body_text} for every reachable line.
    """
    lines: dict[str, str] = {}
    for line in body_text.splitlines():
        m = re.match(r"^([0-9a-fA-F]+):(.*)$", line.strip())
        if m:
            lines[m.group(1)] = m.group(2)
    visited: set[str] = set()
    queue: list[tuple[str, int]] = [(root_idx, 0)]
    while queue:
        idx, depth = queue.pop(0)
        if idx in visited or idx not in lines:
            continue
        if depth > max_depth:
            continue
        visited.add(idx)
        for m in re.finditer(r"\$L([0-9a-fA-F]+)\b", lines[idx]):
            queue.append((m.group(1), depth + 1))
    return {k: v for k, v in lines.items() if k in visited}


def _rsc_collect_text_blocks(body_text: str, root_idx: str = "0") -> list[tuple[int, str]]:
    """Walk RSC body, resolve lazy refs, return (line_idx, text) for real
    <p>/<span>/<h1>/<h2>/<h3> text content (not $L refs).
    """
    visited = _rsc_resolve_lazy_refs(body_text, root_idx=root_idx)
    out: list[tuple[int, str]] = []
    for idx_str, body in visited.items():
        for tag in ("p", "span", "h1", "h2", "h3"):
            # Use non-greedy .*? so we don't break on nested { in style/etc.
            pat = (
                rf'\["\$","{tag}",null,(?:.*?)"children":\["'
                r'([^"\\]*(?:\\.[^"\\]*)*)'
                r'"\]'
            )
            for m in re.finditer(pat, body):
                text = m.group(1)
                # Skip lazy references
                if text.startswith("$L"):
                    continue
                text = text.replace('\\"', '"').replace("\\\\", "\\")
                try:
                    idx_int = int(idx_str, 16) if not idx_str.isdigit() else int(idx_str)
                except ValueError:
                    idx_int = 999
                out.append((idx_int, text))
    # De-duplicate (same text in multiple lines)
    seen: set[str] = set()
    deduped: list[tuple[int, str]] = []
    for idx, text in sorted(out, key=lambda x: x[0]):
        if text in seen:
            continue
        seen.add(text)
        deduped.append((idx, text))
    return deduped


def _html_p_blocks(body: str) -> list[tuple[int, str]]:
    """Extract <p> and <span> text from a server-side-rendered HTML page.

    Returns a list of (line_idx, text). line_idx is approximate (we
    just count newlines for ordering). We use this for the main profile
    HTML where RSC is not yet active.
    """
    out: list[tuple[int, str]] = []
    # Find all <p class="...">...content...</p> and <span>...content...</span>
    # We only care about leaf nodes (no nested tags inside), which is
    # where LinkedIn puts actual data.
    # Pattern: <p class="...">...content</p> or <span>...content</span>
    # where content has no nested <p> or <span>.
    text = body
    pos = 0
    while pos < len(text):
        # Find next <p or <span (with word boundary so we don't match
        # <path or <param etc.)
        p_idx = min(
            (text.find(m, pos) for m in ("<p ", "<p>", "<p\t", "<p\n") if text.find(m, pos) >= 0),
            default=-1,
        )
        s_idx = min(
            (text.find(m, pos) for m in ("<span ", "<span>", "<span\t", "<span\n") if text.find(m, pos) >= 0),
            default=-1,
        )
        candidates = [x for x in (p_idx, s_idx) if x >= 0]
        if not candidates:
            break
        next_idx = min(candidates)
        # If next_idx is way past where we've already looked, we're done
        if next_idx > len(text) - 50:
            break
        # Find the tag's closing >
        gt = text.find(">", next_idx)
        if gt < 0:
            break
        # Find the matching </p> or </span>
        tag = "p" if next_idx == p_idx else "span"
        end_tag = f"</{tag}>"
        end_idx = text.find(end_tag, gt)
        if end_idx < 0:
            break
        # Extract the content between gt+1 and end_idx
        content = text[gt + 1:end_idx]
        # Check for nested <p tags only. <span> is allowed because
        # LinkedIn's HTML often puts the actual text in a <span> inside
        # a <p> wrapper. (We don't want to skip the wrapper just because
        # it has a span child.)
        if "<p" not in content:
            # Strip HTML entities and tags inside
            clean = re.sub(r"<[^>]+>", "", content)
            clean = (clean
                     .replace("&amp;", "&")
                     .replace("&lt;", "<")
                     .replace("&gt;", ">")
                     .replace("&nbsp;", " "))
            clean = clean.strip()
            if clean and len(clean) < 500:
                line = text[:next_idx].count("\n")
                out.append((line, clean))
        pos = end_idx + len(end_tag)
    return out


def _resolve_lazy_refs(root_idx: int, body_text: str) -> dict[int, str]:
    """Walk the RSC body, starting from `root_idx`, following $L<n> refs.

    Returns a dict {line_idx: body_text} for every reachable line.
    """
    lines: dict[str, str] = {}
    for line in body_text.splitlines():
        m = re.match(r"^([0-9a-fA-F]+):(.*)$", line.strip())
        if m:
            lines[m.group(1)] = m.group(2)

    def _int_idx(s: str) -> int:
        try:
            return int(s, 16) if not s.isdigit() else int(s)
        except ValueError:
            return 999

    visited: set[str] = set()
    queue: list[tuple[str, int]] = [(str(root_idx), 0)]

    while queue:
        idx, depth = queue.pop(0)
        if idx in visited or idx not in lines:
            continue
        if depth > 8:
            continue
        visited.add(idx)
        body = lines[idx]
        for m in re.finditer(r"\$L([0-9a-fA-F]+)\b", body):
            queue.append((m.group(1), depth + 1))

    return {_int_idx(k): v for k, v in lines.items() if k in visited}


# ---------- Per-field extractors ----------

def extract_header(captures: Captures) -> dict[str, Any]:
    """Extract header.* fields.

    Sources (in order of preference):
      1. Voyager GraphQL top-card response (voyagerIdentityDashProfiles.*)
      2. The main profile HTML page (which has the data SSR'd into the DOM
         AND has an embedded JSON blob with the profile data)

    Returns an empty dict if nothing was found.
    """
    out: dict[str, Any] = {}
    # Try Voyager JSON first
    for resp in captures.json_only():
        if "voyagerIdentityDashProfiles" not in resp.url:
            continue
        text = resp.body_text
        first = _json_string(text, "firstName")
        last = _json_string(text, "lastName")
        if first and last:
            out["name"] = f"{first} {last}".strip()
        headline = _json_string(text, "headline")
        if headline:
            out["headline"] = headline
        loc = _json_string(text, "defaultLocalizedName")
        if not loc:
            loc = _json_string(text, "location")
        if loc:
            out["location"] = loc
        m = re.search(
            r'"profilePicture":\s*\{[^}]*"vectorImage":\s*\{[^}]*"rootUrl":\s*"([^"]+)"',
            text,
        )
        if m:
            am = re.search(
                r'"artifacts":\s*\[[^\]]*?"width":\s*(\d+)[^\]]*?"fileIdentifyingUrlPathSegment":\s*"([^"]+)"',
                text,
            )
            if am:
                segment = am.group(2)
                if not segment.startswith("/"):
                    segment = "/" + segment
                out["picture_url"] = m.group(1) + segment.lstrip("/")
        cc = _json_number(text, "connectionsCount")
        if cc is not None:
            out["connection_count"] = cc
        fc = _json_number(text, "followersCount")
        if fc is not None:
            out["follower_count"] = fc
        if out:
            return out
    # Try main profile HTML
    for resp in captures.all():
        if not resp.is_html:
            continue
        if "/in/" not in resp.url:
            continue
        if "details/" in resp.url:
            continue
        text = resp.body_text
        # Title is in <title>...</title>
        m = re.search(r"<title>([^<]+)\s*\|\s*LinkedIn</title>", text)
        if m:
            out["name"] = m.group(1).strip()
        # Headline: usually the first <p> in the top card. Search for
        # "Software Engineer", "Student", etc. in a <p>.
        p_blocks = _html_p_blocks(text)
        if p_blocks:
            # The first batch of <p> blocks contains the name area, then
            # headline, then location. Find the relevant ones.
            seen: set[str] = set()
            for _idx, p in p_blocks:
                if p in seen or len(p) > 200:
                    continue
                seen.add(p)
                # Name already set from <title>; skip
                if "name" in out and p == out["name"]:
                    continue
                # Headline patterns
                if "headline" not in out and any(
                    kw in p.lower() for kw in [
                        "engineer", "developer", "student", "designer",
                        "founder", "manager", "consultant", "analyst",
                        "director", "specialist", "lead", "architect",
                        "researcher", "officer", "intern", "freelance",
                        "coach", "writer", "editor", "consulting",
                    ]
                ):
                    out["headline"] = p
                    continue
                # Location: contains "Area", "Region", or has a comma + capitalized words
                if "location" not in out and (
                    "Area" in p or "Region" in p or
                    ("," in p and len(p.split(",")) >= 2 and len(p) < 80)
                ):
                    out["location"] = p
                    continue
                # Picture URL from head > meta og:image
                if "picture_url" not in out:
                    pm = re.search(
                        r'<meta\s+property="og:image"\s+content="([^"]+)"',
                        text,
                    )
                    if pm:
                        out["picture_url"] = pm.group(1)
                # Connection count
                if "connection_count" not in out:
                    cm = re.search(r"(\d+)\+?\s*connections", text)
                    if cm:
                        out["connection_count"] = int(cm.group(1))
                # Follower count
                if "follower_count" not in out:
                    fm = re.search(r"([\d,]+)\s*followers", text, re.IGNORECASE)
                    if fm:
                        out["follower_count"] = int(fm.group(1).replace(",", ""))
        if out.get("name"):
            return out
    return out


def extract_about(captures: Captures) -> Optional[str]:
    """Extract the About section text."""
    # Try Voyager JSON
    for resp in captures.json_only():
        if "voyagerIdentityDashProfiles" not in resp.url:
            continue
        text = resp.body_text
        summary = _json_string(text, "summary")
        if summary:
            return summary
    # Try main profile HTML
    for resp in captures.all():
        if not resp.is_html:
            continue
        if "/in/" not in resp.url or "details/" in resp.url:
            continue
        # Find the About section in the HTML
        text = resp.body_text
        # Look for a section containing "About" and grab the surrounding
        # <p> text.
        m = re.search(
            r'(?:About|About\s*<[^>]*>)[\s\S]{0,500}?<p[^>]*>([^<]{20,1500})</p>',
            text,
        )
        if m:
            return m.group(1).strip()
    return None


def extract_experience(captures: Captures) -> list[dict]:
    """Extract experience[] from SDUI RSC or HTML detail page.

    The RSC body for `/details/experience/` has a list of items, each
    rendered as nested <p> blocks (title, company+type, duration, location,
    description). The HTML fallback page also has the items as
    <p>/<span> blocks (just one big line of HTML per page).
    """
    for resp in captures.all():
        if not (("details/experience" in resp.url)
                or ("sduiid" in resp.url and "exper" in resp.url)):
            continue
        if not (resp.is_rsc or resp.is_html):
            continue
        return _parse_experience_rsc(resp.body_text)
    return []


def _parse_experience_rsc(body: str) -> list[dict]:
    """Parse experience items from RSC or HTML text blocks.

    Items are groups of consecutive <p> blocks:
      - <title>
      - <company · type>
      - <duration>
      - <location>
      - <description...>

    We split into items by detecting "title-like" patterns: short text
    (under 80 chars), not a date, not a "·" line, not a location pattern.
    """
    blocks = _rsc_collect_text_blocks(body) or _html_p_blocks(body)
    _DATE_RE = re.compile(
        r"^(?:[A-Z][a-z]+ \d{4}|.*(?:–|—|-) .*|\d{4}\s*[-–—]\s*(?:\d{4}|Present))$"
    )
    _EMP_TYPE_KEYWORDS = (
        "full-time", "part-time", "self-employed", "freelance",
        "internship", "contract", "apprenticeship",
    )
    out: list[dict] = []
    current: dict = {}
    for _idx, text in blocks:
        t = text.strip()
        if not t:
            continue
        # Skip nav and ad text
        if t in ("Experience", "Home", "My Network", "Jobs", "Messaging",
                  "Notifications", "Me", "For Business", "Skills",
                  "Education", "Endorsement", "Show all"):
            current = {}
            continue
        # Skip ad-related text
        if any(s in t for s in ("Why am I", "Manage your ad", "Hide or report",
                                 "I don't want to", "I don’t want to",
                                 "Tell us why", "Your feedback will help",
                                 "It’s annoying", "I’ve seen the same",
                                 "Professional Community", "Report this ad",
                                 "Submit", "View",
                                 "Privacy & Terms", "Cookie Policy",
                                 "User Agreement", "LinkedIn Corporation",
                                 "Recommendation transparency",
                                 "Learn more about", "Questions?",
                                 "Visit our Help Center",
                                 "Manage your account and privacy",
                                 "Go to your Settings")):
            continue
        if t in ("English",):
            current = {}
            continue
        # Check if this block starts a new record. The conditions:
        # 1. We have a current record with title AND company.
        # 2. The new block is non-trivial (len > 5), has no "·", is
        #    not a date, is not a location.
        # When all true, it's a new title and we flush the current record.
        if (current.get("title") and current.get("company")
                and len(t) > 5
                and "·" not in t
                and not _DATE_RE.match(t)
                and not ("," in t and len(t) < 80)
                and not t.startswith("Skills")):
            out.append(current)
            current = {"title": t}
            continue
        # Date or duration
        if _DATE_RE.match(t) or "mos" in t.lower() or "yrs" in t.lower() or "yr " in t.lower():
            if "duration" not in current:
                current["duration"] = t
            else:
                current["description"] = (current.get("description", "") + " " + t).strip()
            continue
        # Company+type
        if "·" in t and len(t) < 100 and "title" not in t.lower():
            parts = [p.strip() for p in t.split("·")]
            current["company"] = parts[0]
            if len(parts) > 1:
                rest = " · ".join(parts[1:])
                if any(k in rest.lower() for k in _EMP_TYPE_KEYWORDS):
                    current["employment_type"] = rest
            continue
        # Location
        if "," in t and len(t) < 80 and not t.startswith("Skills"):
            if "location" not in current:
                current["location"] = t
            else:
                current["description"] = (current.get("description", "") + " " + t).strip()
            continue
        # First block is the title (current is empty)
        if not current:
            current["title"] = t
        else:
            # Otherwise it's a description
            current["description"] = (current.get("description", "") + " " + t).strip()
    # Flush last record
    if current.get("title"):
        out.append(current)
    return out


def extract_education(captures: Captures) -> list[dict]:
    """Extract education[] from SDUI RSC detail page.

    Items are groups of <p> blocks: school, degree, optional date.
    """
    # Match either the HTML detail page OR the RSC pagination endpoint
    # for the same section (sduiid contains "details.educ" or "educ").
    for resp in captures.all():
        if not (("details/education" in resp.url)
                or ("sduiid" in resp.url and "educ" in resp.url)):
            continue
        if not resp.is_rsc:
            continue
        return _parse_education_rsc(resp.body_text)
    return []


def _parse_education_rsc(body: str) -> list[dict]:
    blocks = _rsc_collect_text_blocks(body)
    out: list[dict] = []
    current: dict = {}

    # A school name typically has a parenthesized acronym at the end,
    # e.g. "G.H. Raisoni College of Engineering(GHRCE), Nagpur". We use
    # this to detect school names, since they appear out of order with
    # degree/grade blocks in the RSC body.
    _SCHOOL_PAT = re.compile(r"\([A-Z0-9 &/\-]{2,12}\)(?:,\s*\S+)?\s*$")
    _DATE_PAT = re.compile(
        r"^(?:[A-Z][a-z]+ \d{4}|.*\d{4}.*|Grade:.*|.*\d.*[-–—].*\d.*)$"
    )
    # First pass: identify school names by their pattern.
    # Then build items in document order: [school, degree, date, ...].
    for _idx, text in blocks:
        t = text.strip()
        if not t:
            continue
        if _SCHOOL_PAT.search(t) and "school" not in current:
            current["school"] = t
        elif "degree" not in current and any(
            kw in t.lower() for kw in (
                "bachelor", "master", "phd", "b.sc", "m.sc", "mba", "b.tech",
                "m.tech", "diploma", "degree", "b.com", "m.com", "associate",
                "doctor", "high school", "secondary",
            )
        ):
            current["degree"] = t
        elif _DATE_PAT.match(t) or t.startswith("Grade"):
            if "end_date" not in current:
                current["end_date"] = t
            else:
                current["description"] = (current.get("description", "") + " " + t).strip()
        else:
            current["description"] = (current.get("description", "") + " " + t).strip()
    if current.get("school"):
        out.append(current)
    return out


def extract_skills(captures: Captures) -> list[dict]:
    """Extract skills[] from SDUI RSC detail page.

    On the skills detail page, each skill is a <p> or <span> in the
    topmost cards. They tend to be the first batch of <p> blocks with
    short text (1-3 words typically).
    """
    for resp in captures.all():
        if "details/skills" not in resp.url:
            continue
        if not resp.is_rsc:
            continue
        return _parse_skills_rsc(resp.body_text)
    return []


def _parse_skills_rsc(body: str) -> list[dict]:
    blocks = _rsc_collect_text_blocks(body)
    seen: set[str] = set()
    out: list[dict] = []
    for _idx, text in blocks:
        t = text.strip()
        if not t:
            continue
        if t.startswith("Skills") or t.startswith("Endorsement"):
            continue
        if len(t) > 60:
            continue
        if t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append({"name": t})
    return out


def extract_contact_info(captures: Captures) -> dict:
    """Extract contact info from Voyager REST /profileContactInfo."""
    for resp in captures.json_only():
        if "profileContactInfo" not in resp.url:
            continue
        text = resp.body_text
        out: dict[str, Any] = {}
        email = _json_string(text, "emailAddress")
        if email:
            out["email"] = email
        # phone numbers: "phoneNumbers":[{"number":"...","type":"MOBILE"}]
        phones = re.findall(r'"phoneNumbers":\s*\[\s*\{[^}]*"number":\s*"([^"]+)"', text)
        if phones:
            out["phone"] = phones[0]
        tws = re.findall(r'"twitterHandles":\s*\[\s*\{[^}]*"name":\s*"([^"]+)"', text)
        if tws:
            out["twitter"] = tws[0]
        # websites
        sites = re.findall(r'"websites":\s*\[\s*\{[^}]*"url":\s*"([^"]+)"', text)
        if sites:
            out["website"] = sites[0]
        # linkedin vanity
        vanity = _json_string(text, "publicIdentifier")
        if vanity:
            out["linkedin"] = f"https://www.linkedin.com/in/{vanity}"
        if out:
            out["has_contact_link"] = True
            return out
    return {}


def extract_projects(captures: Captures) -> list[dict]:
    for resp in captures.all():
        if "details/projects" not in resp.url:
            continue
        if not resp.is_rsc:
            continue
        return _parse_projects_rsc(resp.body_text)
    return []


def _parse_projects_rsc(body: str) -> list[dict]:
    blocks = _rsc_collect_text_blocks(body)
    out: list[dict] = []
    current: dict = {}
    for _idx, text in blocks:
        t = text.strip()
        if not t:
            continue
        if not current.get("name"):
            current["name"] = t
            continue
        if re.search(r"\d{4}|–|-", t) and len(t) < 50:
            if "end_date" not in current:
                current["end_date"] = t
            else:
                current["description"] = (current.get("description", "") + " " + t).strip()
            continue
        current["description"] = (current.get("description", "") + " " + t).strip()
    if current.get("name"):
        out.append(current)
    return out


def extract_honors(captures: Captures) -> list[dict]:
    for resp in captures.all():
        if "details/honors" not in resp.url:
            continue
        if not resp.is_rsc:
            continue
        return _parse_honors_rsc(resp.body_text)
    return []


def _parse_honors_rsc(body: str) -> list[dict]:
    blocks = _rsc_collect_text_blocks(body)
    out: list[dict] = []
    current: dict = {}
    for _idx, text in blocks:
        t = text.strip()
        if not t:
            continue
        if not current.get("title"):
            current["title"] = t
            continue
        if not current.get("issuer"):
            current["issuer"] = t
            continue
        if re.search(r"\d{4}|–|-", t) and len(t) < 50:
            current["date"] = t
            continue
        current["description"] = (current.get("description", "") + " " + t).strip()
    if current.get("title"):
        out.append(current)
    return out


# ---------- Top-level: assemble a ProfileData ----------

# Lazy import of ProfileData so this module doesn't pull in the full
# engine package on import.
def _profile_data_class():
    from scraper.models import ProfileData
    return ProfileData


def extract_profile_data(
    captures: Captures,
    slm_client: Any = None,
) -> Any:
    """Run all extractors and produce a `ProfileData`.

    The result has:
      - header: Header (name, headline, location, picture_url, ...)
      - about: str
      - experience: list[ExperienceItem]
      - education: list[EducationItem]
      - skills: list[SkillItem]
      - projects: list[Project]
      - honors: list[Honor]
      - contact_info: ContactInfo
    Fields the extractors can't fill remain at their defaults.

    `slm_client` is optional. If a regex extractor returns nothing, the
    SLM is asked for that field. Currently the SLM path is a stub; the
    regex extractors are the primary path.
    """
    ProfileData = _profile_data_class()
    profile = ProfileData()
    # Header
    h = extract_header(captures)
    if h:
        for k, v in h.items():
            if hasattr(profile.header, k):
                setattr(profile.header, k, v)
    # About
    about = extract_about(captures)
    if about:
        profile.about = about
    # Experience
    from scraper.models import ExperienceItem
    for item in extract_experience(captures):
        try:
            profile.experience.append(ExperienceItem(**item))
        except Exception:
            pass
    # Education
    from scraper.models import EducationItem
    for item in extract_education(captures):
        try:
            profile.education.append(EducationItem(**item))
        except Exception:
            pass
    # Skills
    from scraper.models import SkillItem
    for item in extract_skills(captures):
        try:
            profile.skills.append(SkillItem(**item))
        except Exception:
            pass
    # Projects
    from scraper.models import Project
    for item in extract_projects(captures):
        try:
            profile.projects.append(Project(**item))
        except Exception:
            pass
    # Honors
    from scraper.models import Honor
    for item in extract_honors(captures):
        try:
            profile.honors.append(Honor(**item))
        except Exception:
            pass
    # Contact info
    contact = extract_contact_info(captures)
    if contact:
        from scraper.models import ContactInfo
        try:
            profile.contact_info = ContactInfo(**contact)
        except Exception:
            pass
    return profile
