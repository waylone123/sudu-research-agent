import json
from pathlib import Path

import httpx
import pytest

from app.tools.doc_retrieval import document_retrieval
from app.tools.summarizer import summarize
from app.tools.web_search import mock_search, web_search
from app.topics import TOPICS


@pytest.mark.parametrize("topic", TOPICS)
def test_each_topic_has_real_references_and_local_evidence(topic, settings):
    web = mock_search(topic, settings.mock_file)
    docs = document_retrieval(topic, directory=settings.docs_dir)
    assert len(web) >= 2
    assert all(item["url"].startswith("https://") and item["origin"] == "mock_web" for item in web)
    assert docs and all(item["reference"] and 0 <= item["score"] <= 1 for item in docs)
    assert summarize(web + [web[0]]) == web


def test_document_reference_points_to_original_text(tmp_path):
    path = tmp_path / "deployment.txt"
    path.write_text("\nDeployment checklists improve release coordination and help teams manage rollback steps.\n", encoding="utf-8")
    (tmp_path / "corrupt.md").write_bytes(b"\xff\xff")
    results = document_retrieval("deployment checklists", directory=tmp_path)
    assert len(results) == 1
    assert results[0]["reference"].startswith("deployment.txt:L2")
    assert results[0]["content"] in path.read_text(encoding="utf-8")
    path.unlink()
    assert document_retrieval("deployment checklists", directory=tmp_path) == []
    assert document_retrieval("deployment checklists", directory=tmp_path / "missing") == []


def test_offline_corpus_schema_and_document_lengths(settings):
    database = json.loads(settings.mock_file.read_text(encoding="utf-8"))
    assert set(TOPICS) <= {tag for item in database for tag in item["tags"]}
    assert all({"title", "url", "snippet", "content", "tags"} <= item.keys() for item in database)
    files = list(Path(settings.docs_dir).glob("*.md"))
    assert 6 <= len(files) <= 10
    assert all(300 <= len(file.read_text(encoding="utf-8").split()) <= 600 for file in files)


def test_unknown_search(settings):
    assert web_search("zephyrian quasar bread recipes", mock_file=settings.mock_file) == []
    assert document_retrieval("zephyrian quasar bread recipes", directory=settings.docs_dir) == []


def test_tavily_success_and_fallback(settings, monkeypatch):
    def successful(url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer test-key"
        return httpx.Response(200, request=httpx.Request("POST", url), json={"results": [{
            "title": "Electric Vehicles", "url": "https://afdc.energy.gov/fuels/electricity-benefits",
            "content": "Battery electric vehicles have no tailpipe emissions.", "score": 0.9,
        }]})

    monkeypatch.setattr(httpx, "post", successful)
    assert web_search("electric vehicles", mock_file=settings.mock_file, api_key="test-key")[0]["origin"] == "tavily"

    def failed(*_args, **_kwargs):
        raise httpx.ConnectError("Provider unavailable")

    monkeypatch.setattr(httpx, "post", failed)
    assert web_search("electric vehicles", mock_file=settings.mock_file, api_key="test-key")[0]["origin"] == "mock_web"
