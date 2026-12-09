"""Search Tavily when configured, otherwise rank the built-in web summaries."""
import json
from pathlib import Path

import httpx

from app.state import Source
from app.topics import detect_topics, keywords


def mock_search(query: str, path: Path, limit: int = 4) -> list[Source]:
    if not path.is_file():
        return []
    query_words = keywords(query)
    topics = set(detect_topics(query))
    results = []
    for item in json.loads(path.read_text(encoding="utf-8")):
        tags = set(item["tags"])
        if topics and not topics & tags:
            continue
        title_terms = keywords(item["title"])
        overlap = query_words & keywords(item["title"] + " " + item["content"])
        if not topics and (not overlap or (len(overlap) < 2 and not overlap & title_terms)):
            continue
        score = min(0.98, (0.58 if topics & tags else 0.20) + 0.32 * len(overlap) / max(1, len(query_words)))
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
            results = [
                Source(
                    title=item["title"], url=item["url"], reference=None, tool="web_search",
                    origin="tavily", snippet=item["content"][:300], content=item["content"],
                    score=round(max(0.0, min(1.0, float(item.get("score", 0.4)))), 3),
                )
                for item in response.json()["results"]
                if item.get("content") and item.get("title") and item.get("url", "").startswith(("https://", "http://"))
            ]
            if results:
                return results
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            # Keep the demo usable if external search is unavailable. The origin field records the fallback.
            pass
    return mock_search(query, mock_file, limit)
