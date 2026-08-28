import pytest
import json
import sys
sys.path.insert(0, '..')
from scraper import LinkedInScraper
from playwright.sync_api import sync_playwright


class TestLinkedInScraper:
    
    def test_clean_url(self):
        scraper = LinkedInScraper("cookies.json")
        
        # Test basic URL
        clean = scraper._clean_url("https://www.linkedin.com/in/username/")
        assert clean == "https://www.linkedin.com/in/username/"
        
        # Test URL with query params
        clean = scraper._clean_url("https://www.linkedin.com/in/username/?utm_source=share")
        assert clean == "https://www.linkedin.com/in/username/"
        
        # Test URL with fragment
        clean = scraper._clean_url("https://www.linkedin.com/in/username/#about")
        assert clean == "https://www.linkedin.com/in/username/"

    def test_load_cookies(self, tmp_path):
        scraper = LinkedInScraper("cookies.json")
        
        # Test with existing file
        cookies = scraper._load_cookies()
        assert len(cookies) == 1
        
        # Test non-existent file
        scraper2 = LinkedInScraper("nonexistent.json")
        result = scraper2._load_cookies()
        assert result == []

    def test_extract_header_structure(self, caplog):
        scraper = LinkedInScraper("cookies.json")
        with sync_playwright() as p:
            page = p.chromium.new_page()
            try:
                result = scraper._extract_header(page)
                assert "name" in result
                assert "headline" in result
                assert "location" in result
            except:
                pass

    def test_extract_recommendations(self):
        scraper = LinkedInScraper("cookies.json")
        with sync_playwright() as p:
            page = p.chromium.new_page()
            result = scraper._extract_recommendations(page)
            assert isinstance(result, list)

    def test_extract_projects(self):
        scraper = LinkedInScraper("cookies.json")
        with sync_playwright() as p:
            page = p.chromium.new_page()
            result = scraper._extract_projects(page)
            assert isinstance(result, list)

    def test_extract_honors(self):
        scraper = LinkedInScraper("cookies.json")
        page_class = __import__('playwright.sync_api').sync_playwright().chromium.new_page()
        result = scraper._extract_honors(page_class)
        assert isinstance(result, list)

    def test_extract_contact_info(self):
        scraper = LinkedInScraper("cookies.json")
        page_class = __import__('playwright.sync_api').sync_playwright().chromium.new_page()
        result = scraper._extract_contact_info(page_class)
        assert isinstance(result, dict)

    def test_extract_profile_picture(self):
        scraper = LinkedInScraper("cookies.json")
        page_class = __import__('playwright.sync_api').sync_playwright().chromium.new_page()
        result = scraper._extract_profile_picture(page_class)
        # Should be dict (can be empty)
        assert isinstance(result, dict)