import json
import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper import LinkedInScraper
from scraper.auth import load_cookies
from scraper.auth.credentials import Credentials
from scraper.auth.challenges import detect_challenge, Challenge
from scraper.config import DEFAULT_CONFIG
from scraper.extractors import (
    extract_header,
    extract_about,
    extract_experience,
    extract_education,
    extract_skills,
    extract_recommendations,
    extract_projects,
    extract_honors,
    extract_contact_info,
    extract_profile_picture,
)
from scraper.human_behavior import human_type, human_scroll
from scraper.models import ProfileData
from scraper.rate_limiter import RateLimiter, RateLimitExceeded
from scraper.storage import ProfileStorage


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "profile.html"
FIXTURE_URL = FIXTURE_PATH.as_uri()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context()
    page = context.new_page()
    page.goto(FIXTURE_URL)
    yield page
    context.close()


@pytest.fixture
def profile():
    return ProfileData()


@pytest.fixture
def storage(tmp_path):
    db_path = tmp_path / "test.db"
    return ProfileStorage(db_path=db_path)


class TestURLCleaning:
    def test_clean_url_basic(self):
        scraper = LinkedInScraper("cookies.json")
        assert scraper._clean_url("https://www.linkedin.com/in/username/") == "https://www.linkedin.com/in/username/"

    def test_clean_url_with_query_params(self):
        scraper = LinkedInScraper("cookies.json")
        assert scraper._clean_url("https://www.linkedin.com/in/username/?utm_source=share") == "https://www.linkedin.com/in/username/"

    def test_clean_url_with_fragment(self):
        scraper = LinkedInScraper("cookies.json")
        assert scraper._clean_url("https://www.linkedin.com/in/username/#about") == "https://www.linkedin.com/in/username/"


class TestCookieLoading:
    def test_load_cookies_existing_file(self):
        cookies = load_cookies("cookies.json")
        assert len(cookies) > 0

    def test_load_cookies_nonexistent_file(self):
        result = load_cookies("nonexistent.json")
        assert result == []


class TestHeaderExtraction:
    def test_extract_header_name(self, page, profile):
        extract_header(page, profile)
        assert profile.header.name == "John Doe"
        assert "header.name" in profile.metadata.extracted_fields

    def test_extract_header_headline(self, page, profile):
        extract_header(page, profile)
        assert "Senior Software Engineer" in profile.header.headline
        assert "header.headline" in profile.metadata.extracted_fields

    def test_extract_header_location(self, page, profile):
        extract_header(page, profile)
        assert "San Francisco" in profile.header.location
        assert "header.location" in profile.metadata.extracted_fields

    def test_extract_header_profile_picture(self, page, profile):
        extract_header(page, profile)
        extract_profile_picture(page, profile)
        assert profile.header.profile_picture_url == "https://media.licdn.com/dms/image/profile.jpg"
        assert "profile_picture" in profile.metadata.extracted_fields


class TestAboutExtraction:
    def test_extract_about(self, page, profile):
        extract_about(page, profile)
        assert "Experienced software engineer" in profile.about
        assert "about" in profile.metadata.extracted_fields


class TestExperienceExtraction:
    def test_extract_experience(self, page, profile):
        extract_experience(page, profile)
        assert len(profile.experience) == 2
        assert profile.experience[0].title == "Senior Software Engineer"
        assert profile.experience[0].company == "Acme Corp"
        assert profile.experience[1].title == "Software Engineer"
        assert "experience" in profile.metadata.extracted_fields


class TestEducationExtraction:
    def test_extract_education(self, page, profile):
        extract_education(page, profile)
        assert len(profile.education) >= 1
        assert profile.education[0].school == "Stanford University"
        assert "education" in profile.metadata.extracted_fields


class TestSkillsExtraction:
    def test_extract_skills(self, page, profile):
        extract_skills(page, profile)
        skill_names = {s.name for s in profile.skills}
        assert "Python" in skill_names
        assert "JavaScript" in skill_names
        assert "Go" in skill_names
        assert "skills" in profile.metadata.extracted_fields


class TestRecommendationsExtraction:
    def test_extract_recommendations(self, page, profile):
        extract_recommendations(page, profile)
        assert len(profile.recommendations) == 1
        assert "excellent engineer" in profile.recommendations[0].text
        assert "recommendations" in profile.metadata.extracted_fields


class TestProjectsExtraction:
    def test_extract_projects(self, page, profile):
        extract_projects(page, profile)
        assert isinstance(profile.projects, list)


class TestHonorsExtraction:
    def test_extract_honors(self, page, profile):
        extract_honors(page, profile)
        assert len(profile.honors) == 1
        assert "Best Paper Award" in profile.honors[0].title
        assert "honors" in profile.metadata.extracted_fields


class TestContactExtraction:
    def test_extract_contact_info(self, page, profile):
        extract_contact_info(page, profile)
        assert profile.contact_info.email == "john@example.com"
        assert profile.contact_info.website == "johndoe.dev"
        assert "contact_info" in profile.metadata.extracted_fields


class TestProfileDataModel:
    def test_to_dict(self):
        profile = ProfileData()
        profile.header.name = "Test"
        profile.mark_field_extracted("header.name")
        d = profile.to_dict()
        assert d["header"]["name"] == "Test"
        assert "header.name" in d["metadata"]["extracted_fields"]

    def test_metadata_tracking(self):
        profile = ProfileData()
        profile.mark_field_extracted("test_field")
        profile.add_warning("test warning")
        assert "test_field" in profile.metadata.extracted_fields
        assert "test warning" in profile.metadata.warnings


class TestConfig:
    def test_default_config_has_selectors(self):
        assert DEFAULT_CONFIG.selectors is not None
        assert len(DEFAULT_CONFIG.selectors.header_name) > 0

    def test_default_config_has_browser_config(self):
        assert DEFAULT_CONFIG.browser is not None
        assert DEFAULT_CONFIG.browser.timeout > 0

    def test_default_config_has_auth_config(self):
        assert DEFAULT_CONFIG.auth is not None
        assert DEFAULT_CONFIG.auth.storage_state_path == "storage_state.json"

    def test_default_config_has_rate_limit(self):
        assert DEFAULT_CONFIG.rate_limit is not None
        assert DEFAULT_CONFIG.rate_limit.daily_limit == 50


class TestCredentials:
    def test_mask_email(self):
        creds = Credentials(email="john.doe@example.com", password="pass")
        assert creds.mask_email() == "jo***@example.com"

    def test_mask_short_email(self):
        creds = Credentials(email="ab@example.com", password="pass")
        assert creds.mask_email() == "a***@example.com"


class TestRateLimiter:
    def test_rate_limiter_init(self):
        limiter = RateLimiter(daily_limit=10, hourly_limit=5)
        status = limiter.get_status()
        assert status["daily_limit"] == 10
        assert status["hourly_limit"] == 5
        assert status["requests_today"] == 0

    def test_rate_limiter_reset(self):
        limiter = RateLimiter()
        limiter.wait()
        limiter.reset()
        status = limiter.get_status()
        assert status["requests_today"] == 0

    def test_rate_limiter_daily_limit(self):
        limiter = RateLimiter(daily_limit=2, min_delay=0, max_delay=0)
        limiter.wait()
        limiter.wait()
        with pytest.raises(RateLimitExceeded):
            limiter.wait()


class TestStorage:
    def test_save_and_get_profile(self, storage):
        profile_data = {
            "header": {"name": "Test User", "headline": "Engineer"},
            "about": "Test about",
            "experience": [{"title": "Engineer", "company": "Acme"}],
            "education": [],
            "skills": [{"name": "Python"}],
        }
        metadata = {"status": "complete", "extracted_fields": ["header.name"], "warnings": [], "duration_ms": 1000}

        profile_id = storage.save_profile(profile_data, "https://www.linkedin.com/in/testuser/", metadata)
        assert profile_id > 0

        profile = storage.get_profile(slug="testuser")
        assert profile is not None
        assert profile.name == "Test User"
        assert profile.headline == "Engineer"

    def test_search_profiles(self, storage):
        storage.save_profile(
            {"header": {"name": "Alice", "headline": "Dev"}, "experience": [{"company": "Google"}], "education": [], "skills": []},
            "https://www.linkedin.com/in/alice/",
            {"status": "complete", "extracted_fields": ["header.name"], "warnings": [], "duration_ms": 500},
        )
        storage.save_profile(
            {"header": {"name": "Bob", "headline": "PM"}, "experience": [{"company": "Meta"}], "education": [], "skills": []},
            "https://www.linkedin.com/in/bob/",
            {"status": "complete", "extracted_fields": ["header.name"], "warnings": [], "duration_ms": 500},
        )

        results = storage.search_profiles(name="Alice")
        assert len(results) == 1
        assert results[0].name == "Alice"

        results = storage.search_profiles(company="Meta")
        assert len(results) == 1
        assert results[0].name == "Bob"

    def test_get_stats(self, storage):
        storage.save_profile(
            {"header": {"name": "A"}, "experience": [], "education": [], "skills": []},
            "https://www.linkedin.com/in/a/",
            {"status": "complete", "extracted_fields": [], "warnings": [], "duration_ms": 100},
        )
        storage.save_profile(
            {"header": {"name": "B"}, "experience": [], "education": [], "skills": []},
            "https://www.linkedin.com/in/b/",
            {"status": "failed", "error": "test", "extracted_fields": [], "warnings": [], "duration_ms": 100},
        )

        stats = storage.get_stats()
        assert stats["total_profiles"] == 2
        assert stats["successful"] == 1
        assert stats["failed"] == 1

    def test_delete_profile(self, storage):
        storage.save_profile(
            {"header": {"name": "Del"}, "experience": [], "education": [], "skills": []},
            "https://www.linkedin.com/in/del/",
            {"status": "complete", "extracted_fields": [], "warnings": [], "duration_ms": 100},
        )

        profile = storage.get_profile(slug="del")
        assert profile is not None

        storage.delete_profile(profile.id)
        assert storage.get_profile(slug="del") is None

    def test_scrape_history(self, storage):
        storage.save_profile(
            {"header": {"name": "Hist"}, "experience": [], "education": [], "skills": []},
            "https://www.linkedin.com/in/hist/",
            {"status": "complete", "extracted_fields": [], "warnings": [], "duration_ms": 100},
        )

        history = storage.get_scrape_history()
        assert len(history) == 1
        assert history[0]["status"] == "complete"
