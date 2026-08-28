import json
import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper import LinkedInScraper
from scraper.auth import load_cookies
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
from scraper.models import ProfileData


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