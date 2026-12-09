"""Keyword retrieval over paragraph-sized passages, with original line references."""
from pathlib import Path
import re

from app.relevance import concept_terms, question_scope
from app.state import Source
from app.topics import FOCUS_TERMS, detect_topics, keywords, question_focus, words


def document_retrieval(query: str, *, directory: Path, limit: int = 5) -> list[Source]:
    if not directory.is_dir():
        return []

    query_words = keywords(query)
    focus = question_focus(query)
    focus_terms = FOCUS_TERMS.get(focus, frozenset())
    topics = set(detect_topics(query))
    scope = set(question_scope(query, topics))
    results = []
    for file in sorted(directory.iterdir()):
        if file.suffix.lower() not in {".md", ".txt"} or not file.is_file():
            continue
        try:
            lines = file.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            # A removed, inaccessible or non-UTF-8 document cannot supply evidence.
            continue
        if not lines:
            continue
        title = lines[0].lstrip("# ").strip() if lines[0].startswith("# ") else file.stem.replace("-", " ")
        file_topics = set(detect_topics(title))
        if topics and file_topics and not file_topics & topics:
            continue

        start = 0
        for end, line in enumerate([*lines, ""]):
            if line.strip():
                continue
            passage = " ".join(part.strip() for part in lines[start:end] if not part.startswith("#"))
            reference = f"{file.name}:L{start + 1}"
            if end > start + 1:
                reference += f"–L{end}"
            start = end + 1
            if not passage or len(passage) < 45:
                continue
            overlap = query_words & keywords(passage)
            detail_hits = scope & concept_terms(passage)
            topic_match = bool(topics & file_topics)
            if not topic_match and not (scope and scope <= detail_hits) and (
                not overlap or (len(overlap) < 2 and not overlap & keywords(title))
            ):
                continue
            aspect = len(words(passage) & focus_terms)
            score = min(0.98, (
                (0.50 if topic_match else 0.18) + 0.29 * len(overlap) / max(1, len(query_words))
                + 0.04 * min(aspect, 4) + 0.21 * len(detail_hits) / max(1, len(scope))
            ))
            snippet = re.sub(r"\s+", " ", passage)[:300]
            results.append(Source(
                title=title, url=None, reference=reference, tool="document_retrieval", origin="local_document",
                snippet=snippet, content=passage, score=round(score, 3),
            ))
    return sorted(results, key=lambda result: -result["score"])[:limit]
