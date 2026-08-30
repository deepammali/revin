"""
SLM (small language model) adapter for fallback field extraction.

Provider-agnostic interface. Implementations:
  - OllamaClient: local Llama via Ollama (default if no API key)
  - OpenAIClient: OpenAI-compatible (OpenAI, Together, Groq, vLLM, ...)

Selection: set `OPENAI_API_KEY` env var to use OpenAIClient; otherwise
OllamaClient is the default.

The SLM is only used as a fallback for fields that regex extractors
can't parse. The runtime path in scraper_v2 should:
  1. Try regex extractors first
  2. If a field is still empty, call the SLM
  3. If the SLM also fails, leave the field empty (and log a warning)

Captured bodies are typically < 200KB. We truncate to ~50KB before
sending to the SLM to stay well under context limits.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Protocol


logger = logging.getLogger(__name__)


# Truncate per-call to keep prompts small.
_MAX_PROMPT_BODY = 50000


class SLMClient(Protocol):
    """The interface every SLM provider must implement."""
    def complete(self, prompt: str, *, max_tokens: int = 500) -> str: ...


class OllamaClient:
    """Local Llama via Ollama.

    Default at http://localhost:11434. Override with OLLAMA_HOST env var.
    """
    def __init__(self, model: str = "llama3.1:8b", base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._available: bool | None = None

    def complete(self, prompt: str, *, max_tokens: int = 500) -> str:
        if self._available is False:
            raise SLMUnavailable("Ollama not reachable at " + self.base_url)
        try:
            import json
            import urllib.request
            req = urllib.request.Request(
                f"{self.base_url}/api/generate",
                data=json.dumps({
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"num_predict": max_tokens},
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            self._available = True
            return body.get("response", "")
        except Exception as e:
            self._available = False
            raise SLMUnavailable(f"Ollama call failed: {e}") from e


class OpenAIClient:
    """OpenAI-compatible client (works for OpenAI, Together, Groq, vLLM, ...)."""
    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._available: bool | None = None

    def complete(self, prompt: str, *, max_tokens: int = 500) -> str:
        try:
            import json
            import urllib.request
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=json.dumps({
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            choices = body.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content", "")
            return ""
        except Exception as e:
            raise SLMUnavailable(f"OpenAI call failed: {e}") from e


class SLMUnavailable(Exception):
    """Raised when the SLM can't be reached (network down, no API key, etc.)."""


def get_slm_client() -> SLMClient | None:
    """Return the configured SLM client, or None if SLM is unavailable.

    Order of preference:
      1. OPENAI_API_KEY set -> OpenAIClient
      2. SLM_PROVIDER env var (e.g. "ollama" or "openai") -> explicit
      3. Default to OllamaClient (local, no API key needed)
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    provider = os.environ.get("SLM_PROVIDER", "").lower()
    if provider == "openai" or (not provider and api_key):
        if not api_key:
            logger.warning("SLM_PROVIDER=openai but OPENAI_API_KEY not set; falling back to Ollama")
            return OllamaClient()
        model = os.environ.get("SLM_MODEL", "gpt-4o-mini")
        return OpenAIClient(api_key=api_key, model=model)
    # Default: Ollama (local)
    model = os.environ.get("SLM_MODEL", "llama3.1:8b")
    return OllamaClient(model=model)


def ask_for_field(
    slm: SLMClient | None,
    field_name: str,
    field_description: str,
    captured_bodies: list[str],
    *,
    max_tokens: int = 500,
) -> Any:
    """Ask the SLM to extract `field_name` from the captured bodies.

    Returns the parsed JSON value, or None on failure.
    `slm` may be None, in which case None is returned immediately.
    """
    if slm is None:
        return None
    body_text = "\n\n---\n\n".join(b for b in captured_bodies if b)
    body_text = body_text[:_MAX_PROMPT_BODY]
    prompt = (
        f"You are extracting a single field from a LinkedIn profile's API responses.\n"
        f"Field: {field_name}\n"
        f"Description: {field_description}\n\n"
        f"Return only the JSON value. If the field isn't in the responses, return null.\n"
        f"Do not explain. Do not include any other text. Just the JSON.\n\n"
        f"--- LinkedIn API Responses ---\n{body_text}"
    )
    try:
        raw = slm.complete(prompt, max_tokens=max_tokens)
    except SLMUnavailable as e:
        logger.warning(f"SLM unavailable: {e}")
        return None
    # Try to parse JSON. Be tolerant: extract the first {...} or [...] block.
    raw = raw.strip()
    # Strip markdown code fences
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\s*", "", raw)
        if raw.endswith("```"):
            raw = raw[:-3]
        raw = raw.strip()
    try:
        import json
        return json.loads(raw)
    except Exception:
        # Try to find a JSON value
        for opener, closer in [("{", "}"), ("[", "]")]:
            i = raw.find(opener)
            j = raw.rfind(closer)
            if 0 <= i < j:
                try:
                    return json.loads(raw[i:j + 1])
                except Exception:
                    pass
        # Last resort: return the raw string
        if raw == "null":
            return None
        return raw
