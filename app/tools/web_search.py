"""Search Tavily when configured, otherwise rank the built-in web summaries."""
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.relevance import concept_terms, question_scope
from app.state import Source
from app.topics import detect_topics, keywords


def mock_search(query: str, path: Path, limit: int = 4) -> list[Source]:
    if not path.is_file():
        return []
    query_words = keywords(query)
    topics = set(detect_topics(query))
    scope = set(question_scope(query, topics))
    results = []
    for item in json.loads(path.read_text(encoding="utf-8")):
        tags = set(item["tags"])
        if topics and not topics & tags:
            continue
        title_terms = keywords(item["title"])
        text = item["title"] + " " + item["content"]
        overlap = query_words & keywords(text)
        detail_hits = scope & concept_terms(text)
        if not topics and not (scope and scope <= detail_hits) and (
            not overlap or (len(overlap) < 2 and not overlap & title_terms)
        ):
            continue
        score = min(0.98, (
            (0.58 if topics & tags else 0.20) + 0.32 * len(overlap) / max(1, len(query_words))
            + 0.20 * len(detail_hits) / max(1, len(scope))
        ))
        results.append(Source(
            title=item["title"], url=item["url"], reference=None, tool="web_search",
            origin="mock_web", snippet=item["snippet"], content=item["content"], score=round(score, 3),
        ))
    return sorted(results, key=lambda result: -result["score"])[:limit]


def web_search(query: str, *, mock_file: Path, api_key: str = "", limit: int = 4) -> list[Source]:
    if api_key:
        try:
            response = httpx.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"query": query, "max_results": limit, "search_depth": "basic"},
                timeout=7.0,
            )
            response.raise_for_status()
            results = []
            for item in response.json()["results"]:
                if not isinstance(item, dict):
                    continue
                title, url, content = (item.get(field) for field in ("title", "url", "content"))
                if not all(isinstance(value, str) and value.strip() for value in (title, url, content)):
                    continue
                try:
                    parsed = urlsplit(url)
                    score = float(item.get("score", 0.4))
                except (ValueError, TypeError):
                    continue
                if parsed.scheme not in {"https", "http"} or not parsed.hostname or not math.isfinite(score):
                    continue
                results.append(Source(
                    title=title, url=url, reference=None, tool="web_search",
                    origin="tavily", snippet=content[:300], content=content,
                    score=round(max(0.0, min(1.0, score)), 3),
                ))
            if results:
                return results[:limit]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            # Keep the demo usable if external search is unavailable. The origin field records the fallback.
            pass
    return mock_search(query, mock_file, limit)
