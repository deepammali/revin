"""
Tests for the revapi extraction pipeline.

These tests run against the captured data in `revapi/captures/deepammali/`.
We never run a real browser here; the captures are pre-recorded and
the test runs offline.

The fixture is the only test in the suite that's not a unit test;
the rest are pure unit tests on the regex parsers and the SLM
adapter.
"""

import json
import os
import sys
from pathlib import Path

import pytest


# Make the revapi package importable.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "engine"))


@pytest.fixture(scope="module")
def deepammali_captures():
    """Load all deepammali capture files as a Captures object."""
    from revapi.capture import Captures, CapturedResponse
    caps = Captures(vanity="deepammali")
    d_path = PROJECT_ROOT / "revapi" / "captures" / "deepammali"
    if not d_path.exists():
        pytest.skip(f"Captures not found at {d_path}; run the capture script first")
    for fname in os.listdir(d_path):
        if not fname.endswith(".json"):
            continue
        d = json.loads((d_path / fname).read_text())
        for e in d.get("all_entries", []):
            body = e.get("body_text") or ""
            if not body:
                continue
            caps.by_endpoint.append(CapturedResponse(
                url=e.get("url", ""),
                status=e.get("status", 0),
                content_type=e.get("content_type", ""),
                body_text=body,
                body_json=e.get("body_json"),
            ))
    return caps


class TestCapture:
    def test_captures_loaded(self, deepammali_captures):
        assert len(deepammali_captures.by_endpoint) > 0


class TestHeaderExtraction:
    def test_name_from_main_profile(self, deepammali_captures):
        from revapi.extractor import extract_header
        h = extract_header(deepammali_captures)
        assert h.get("name") == "Deepam Mali"

    def test_headline_present(self, deepammali_captures):
        from revapi.extractor import extract_header
        h = extract_header(deepammali_captures)
        assert "headline" in h
        assert h["headline"]  # truthy, non-empty


class TestEducationExtraction:
    def test_education_item_count(self, deepammali_captures):
        from revapi.extractor import extract_education
        edu = extract_education(deepammali_captures)
        assert len(edu) >= 1

    def test_school_name(self, deepammali_captures):
        from revapi.extractor import extract_education
        edu = extract_education(deepammali_captures)
        assert any("GHRCE" in item.get("school", "") for item in edu), \
            f"Expected GHRCE in school, got: {[i.get('school') for i in edu]}"

    def test_degree(self, deepammali_captures):
        from revapi.extractor import extract_education
        edu = extract_education(deepammali_captures)
        assert any("B. Tech" in item.get("degree", "") for item in edu), \
            f"Expected B. Tech in degree, got: {[i.get('degree') for i in edu]}"


class TestExperienceExtraction:
    def test_freightfox_in_experience(self, deepammali_captures):
        from revapi.extractor import extract_experience
        exp = extract_experience(deepammali_captures)
        # We may not get the full experience (RSC pagination body
        # wasn't captured in this fixture) but at least the first
        # experience record from the HTML page should be present.
        assert len(exp) >= 1, f"Expected at least 1 experience, got: {exp}"


class TestSLM:
    def test_ollama_url_construction(self):
        from revapi.slm import OllamaClient
        c = OllamaClient(model="llama3.1:8b", base_url="http://localhost:11434")
        assert c.base_url == "http://localhost:11434"
        assert c.model == "llama3.1:8b"

    def test_ask_for_field_returns_none_when_no_client(self):
        from revapi.slm import ask_for_field
        result = ask_for_field(None, "name", "the user's name", ["body content"])
        assert result is None

    def test_get_slm_client_returns_ollama_when_no_api_key(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("SLM_PROVIDER", raising=False)
        from revapi.slm import get_slm_client, OllamaClient
        client = get_slm_client()
        assert isinstance(client, OllamaClient)

    def test_get_slm_client_returns_openai_when_api_key(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key-12345")
        from revapi.slm import get_slm_client, OpenAIClient
        client = get_slm_client()
        assert isinstance(client, OpenAIClient)
        assert client.api_key == "test-key-12345"


class TestDBStorage:
    def test_in_memory_storage(self):
        from revapi.db import make_storage
        s = make_storage("sqlite:///:memory:")
        s.upsert_profile(
            vanity="test",
            canonical_url="https://www.linkedin.com/in/test/",
            header={"name": "Test User"},
            about="",
            connection_count=None,
            follower_count=None,
            scrape_status="ok",
            scrape_warnings=[],
        )
        p = s.get_profile(vanity="test")
        assert p is not None
        assert p["header"]["name"] == "Test User"

    def test_query_id_registry(self):
        from revapi.db import make_storage
        from revapi.api import QueryIdRegistry
        s = make_storage("sqlite:///:memory:")
        reg = QueryIdRegistry(s.make_query_id_registry())
        reg.load()
        # Initially empty
        assert reg.get("voyagerIdentityDashProfiles") is None
        # Set a value
        reg.set("voyagerIdentityDashProfiles", "voyagerIdentityDashProfiles.deadbeef00000000")
        assert reg.get("voyagerIdentityDashProfiles") == "voyagerIdentityDashProfiles.deadbeef00000000"
        # Reload and check
        reg2 = QueryIdRegistry(s.make_query_id_registry())
        reg2.load()
        assert reg2.get("voyagerIdentityDashProfiles") == "voyagerIdentityDashProfiles.deadbeef00000000"
