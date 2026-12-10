"""Opt-in provider smoke tests. The normal assessment run is fully offline."""
from dataclasses import replace
import os

import pytest

from app.config import Settings
from app.llm import LanguageModel, ModelUnavailable
from app.tools.web_search import web_search

pytestmark = pytest.mark.skipif(
    os.getenv("RESEARCH_LIVE_TESTS") != "1", reason="Set RESEARCH_LIVE_TESTS=1 to call configured providers."
)


def test_openai_live():
    settings = Settings.from_env()
    if not settings.openai_key:
        pytest.skip("OPENAI_API_KEY is not configured")
    try:
        result = LanguageModel(replace(settings, gemini_key="")).json_object(
            "Return a JSON object with a queries array containing a single search phrase.",
            {"question": "What helps students learn independently when they use AI tutors?"},
        )
    except ModelUnavailable:
        pytest.fail("OpenAI did not return a usable JSON response. Check the configured model and credentials.")
    assert isinstance(result.get("queries"), list) and result["queries"]


def test_gemini_live():
    settings = Settings.from_env()
    if not settings.gemini_key:
        pytest.skip("GEMINI_API_KEY is not configured")
    try:
        result = LanguageModel(settings).json_object(
            "Return a JSON object with a queries array containing a single search phrase.",
            {"question": "What helps students learn independently when they use AI tutors?"},
        )
    except ModelUnavailable:
        pytest.fail("Gemini did not return a usable JSON response. Check the configured model and credentials.")
    assert isinstance(result.get("queries"), list) and result["queries"]


def test_tavily_live():
    settings = Settings.from_env()
    if not settings.tavily_key:
        pytest.skip("TAVILY_API_KEY is not configured")
    results = web_search(
        "How does wildfire smoke affect asthma? EPA", mock_file=settings.mock_file, api_key=settings.tavily_key,
    )
    assert any(item["origin"] == "tavily" and item["url"] for item in results), "Tavily returned no usable live sources."
