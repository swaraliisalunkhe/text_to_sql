import pytest

from sql_generation.llm_client import call_with_retry, is_transient


class Boom(Exception):
    def __init__(self, code):
        self.code = code


def test_retries_transient_then_succeeds():
    calls, sleeps = [], []

    def fn():
        calls.append(1)
        if len(calls) < 3:
            raise Boom(429)
        return "ok"

    assert call_with_retry(fn, tries=3, base_delay=1, sleep=sleeps.append) == "ok"
    assert sleeps == [1, 2]


def test_non_transient_raises_immediately():
    sleeps = []
    with pytest.raises(Boom):
        call_with_retry(lambda: (_ for _ in ()).throw(Boom(400)), sleep=sleeps.append)
    assert sleeps == []


def test_gives_up_after_tries():
    with pytest.raises(Boom):
        call_with_retry(lambda: (_ for _ in ()).throw(Boom(503)), tries=2, sleep=lambda s: None)
    assert is_transient(TimeoutError()) and not is_transient(ValueError())


def test_waits_as_long_as_google_asks_on_429():
    from sql_generation.llm_client import retry_hint_seconds

    class Quota(Exception):
        code = 429

    msg = "429 RESOURCE_EXHAUSTED ... Please retry in 44.8s. 'retryDelay': '44s'"
    assert retry_hint_seconds(Quota(msg)) == 44.8
    assert retry_hint_seconds(Quota("no hint here")) is None

    calls, sleeps = [], []

    def fn():
        calls.append(1)
        if len(calls) == 1:
            raise Quota(msg)
        return "ok"

    assert call_with_retry(fn, tries=3, base_delay=1, sleep=sleeps.append) == "ok"
    assert sleeps == [45.8]  # 44.8 + 1s margin, not the 1s default backoff


def test_model_comes_from_env(monkeypatch):
    import sys
    import types

    from sql_generation import llm_client

    fake_types = types.ModuleType("google.genai.types")
    fake = types.ModuleType("google.genai")
    fake.Client = lambda api_key: object()
    fake.types = fake_types
    monkeypatch.setitem(sys.modules, "google.genai", fake)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    google = types.ModuleType("google")
    google.genai = fake
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setenv("GEMINI_API_KEY", "x" * 20)
    monkeypatch.setenv("GEMINI_MODEL", "my-model")
    assert llm_client.GeminiClient().model == "my-model"
    monkeypatch.delenv("GEMINI_MODEL")
    assert llm_client.GeminiClient().model == llm_client.DEFAULT_MODEL
