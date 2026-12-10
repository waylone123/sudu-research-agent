"""Gemini adapter and end-to-end rules fallback tests."""
from dataclasses import replace
import json

import httpx
import pytest

from app.config import DEFAULT_GEMINI_MODEL, Settings
from app.llm import FALLBACK_WARNING
from app.runtime import ResearchRuntime

QUESTION = "What are the benefits of electric vehicles?"


def test_settings_load_gemini_without_an_openai_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", " fake-gemini-key ")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    config = Settings.from_env()
    assert config.gemini_key == "fake-gemini-key"
    assert config.gemini_model == DEFAULT_GEMINI_MODEL
    assert config.mode == "llm" and "fake-gemini-key" not in repr(config)


def test_gemini_rewrites_queries_and_ranks_grounded_findings(settings, monkeypatch):
    calls = []

    def generate(endpoint, **kwargs):
        assert endpoint == "https://generativelanguage.googleapis.com/v1beta/models/custom-flash-lite:generateContent"
        assert kwargs["headers"] == {"x-goog-api-key": "fake-gemini-key"}
        assert kwargs["json"]["generationConfig"]["responseMimeType"] == "application/json"
        assert kwargs["json"]["systemInstruction"]["parts"][0]["text"]
        payload = json.loads(kwargs["json"]["contents"][0]["parts"][0]["text"])
        calls.append(payload)
        if "groups" in payload:
            result = {"orderings": [list(reversed(range(len(group["findings"])))) for group in payload["groups"]]}
        else:
            result = {"queries": ["electric vehicles reduced emissions"]}
        return httpx.Response(200, request=httpx.Request("POST", endpoint), json={"candidates": [
            {"content": {"parts": [{"thought": True, "text": "ignored"}, {"text": json.dumps(result)}]}},
        ]})

    monkeypatch.setattr(httpx, "post", generate)
    with ResearchRuntime(replace(settings, gemini_key="fake-gemini-key", gemini_model="models/custom-flash-lite",
                                 openai_key="unused-openai-key")) as runtime:
        result = runtime.turn("gemini-demo", QUESTION)
    assert result["error"] is None and result["warnings"] == []
    assert len(calls) == 2
    assert result["sources"]
    assert all(quote in result["answer"] for quote in calls[1]["groups"][0]["findings"])
    assert "reduced emissions" in str(result["trace"])


@pytest.mark.parametrize(("status", "payload"), [
    (429, {"error": {"message": "private provider detail"}}),
    (200, {"candidates": [{"content": {"parts": [{"text": "not valid JSON"}]}}]}),
    (200, {"promptFeedback": {"blockReason": "SAFETY"}}),
])
def test_gemini_failures_use_rules_and_bundled_sources(settings, monkeypatch, status, payload):
    def generate(endpoint, **_):
        return httpx.Response(status, request=httpx.Request("POST", endpoint), json=payload)

    monkeypatch.setattr(httpx, "post", generate)
    with ResearchRuntime(replace(settings, gemini_key="fake-gemini-key")) as runtime:
        result = runtime.turn("gemini-fallback", QUESTION)
    assert result["error"] is None and result["sources"]
    assert result["warnings"] == [FALLBACK_WARNING]
    assert "private provider detail" not in str(result)
