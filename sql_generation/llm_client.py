"""Gemini client with retry/backoff for transient API errors."""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable
from typing import Protocol, TypeVar

from .models import LLMResponse

logger = logging.getLogger(__name__)
T = TypeVar("T")
TRANSIENT_CODES = {429, 500, 502, 503, 504}
MAX_WAIT_S = 120.0
DEFAULT_MODEL = "gemini-3.6-flash"  # override with GEMINI_MODEL in .env


class MissingConfigError(RuntimeError):
    """Raised when a required setting (e.g. GEMINI_API_KEY) is missing."""


class LLMClient(Protocol):
    def generate(self, system: str, prompt: str) -> LLMResponse: ...


def is_transient(exc: BaseException) -> bool:
    """True for rate limits, 5xx errors, and network timeouts."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return isinstance(exc, (ConnectionError, TimeoutError)) or code in TRANSIENT_CODES


def retry_hint_seconds(exc: BaseException) -> float | None:
    """Parse Google's 'Please retry in 44.8s' / retryDelay '44s' hint from a 429 error."""
    m = re.search(r"retry in ([\d.]+)\s*s", str(exc), re.IGNORECASE) or re.search(
        r"retryDelay['\"]?:\s*['\"]?(\d+(?:\.\d+)?)s", str(exc)
    )
    return float(m.group(1)) if m else None


def call_with_retry(
    fn: Callable[[], T],
    tries: int = 5,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call fn(); on a transient error wait base_delay * 2**attempt and retry."""
    for attempt in range(tries):
        try:
            return fn()
        except Exception as exc:
            if attempt == tries - 1 or not is_transient(exc):
                raise
            hint = retry_hint_seconds(exc)
            if hint is not None and hint > MAX_WAIT_S:
                raise  # daily quota used up: waiting a couple of minutes will not help
            delay = base_delay * 2**attempt
            if hint is not None:
                delay = min(max(delay, hint + 1.0), MAX_WAIT_S)
            logger.warning("Transient LLM error (%s); retrying in %.1fs", exc, delay)
            sleep(delay)
    raise RuntimeError("unreachable")  # pragma: no cover


class GeminiClient:
    """Wrapper over the google-genai SDK. Reads GEMINI_API_KEY from env / .env."""

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        temperature: float = 0.0,
        tries: int = 5,
    ):
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise MissingConfigError(
                "GEMINI_API_KEY is not set. Add it to a .env file at the repo root "
                "(GEMINI_API_KEY=your_key) or export it in your shell."
            )
        from google import genai
        from google.genai import types

        self._types = types
        self.client = genai.Client(api_key=key)
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
        self.temperature, self.tries = temperature, tries

    def generate(self, system: str, prompt: str) -> LLMResponse:
        cfg = self._types.GenerateContentConfig(
            system_instruction=system, temperature=self.temperature
        )

        def _call():
            return self.client.models.generate_content(
                model=self.model, contents=prompt, config=cfg
            )

        resp = call_with_retry(_call, tries=self.tries)
        usage = getattr(resp, "usage_metadata", None)
        return LLMResponse(
            text=resp.text or "",
            prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
            output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
        )
