"""Deduplicate retrieved passages and select verbatim, query-relevant notes."""
import re

from app.state import Source
from app.topics import FOCUS_TERMS, keywords, words

RISK_SIGNAL = re.compile(
    r"\b(higher|increase[sd]?|shortage|barriers?|challenges?|limitations?|drawbacks?|"
    r"difficult|costly|expensive|take longer|may exceed|concerns?|risks? (?:of|includes?)|"
    r"lost revenue|penalties|operational friction|"
    r"costs?.{0,40}(?:includes?|arises?|vary|varies|exceeds?|increases?)|requires?)\b", re.I,
)
MITIGATION = re.compile(
    r"\b(reduce[sd]?|lower[sd]?|avoid[sd]?|limit[sd]?|address(?:es)?|prioriti[sz]e[sd]?)\b.{0,65}"
    r"\b(risks?|costs?|impacts?|barriers?|challenges?|resources)\b", re.I,
)
CONTEXT_DEPENDENT = re.compile(r"^(They|Their|These|This|It|Its|Such)\b", re.I)
METHODOLOGY = re.compile(r"\b(?:can|should) (?:compare|estimate|measure)\b", re.I)


def summarize(results: list[Source]) -> list[Source]:
    unique: dict[tuple[str | None, str | None, str], Source] = {}
    for result in sorted(results, key=lambda source: -source["score"]):
        identity = (result["url"], result["reference"], result["tool"])
        unique.setdefault(identity, result)
    return list(unique.values())


def evidence_notes(
    sources: list[Source], query: str, focus: str, limit: int = 4,
) -> list[tuple[Source, str]]:
    query_words = keywords(query)
    aspects = FOCUS_TERMS.get(focus, frozenset())
    candidates = []
    for source in sources:
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])|\n+", source["content"])
        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 38 or len(sentence) > 650:
                continue
            tokens = words(sentence)
            if aspects and not tokens & aspects:
                continue
            if focus == "risks" and not RISK_SIGNAL.search(MITIGATION.sub("", sentence)):
                continue
            context_penalty = 0.9 if CONTEXT_DEPENDENT.search(sentence) or METHODOLOGY.search(sentence) else 0.0
            relevance = (
                0.6 * len(tokens & aspects) + 0.35 * len(tokens & query_words)
                + source["score"] - context_penalty
            )
            candidates.append((relevance, source, sentence))
    selected = []
    seen_terms: list[set[str]] = []
    seen_sources: set[tuple[str | None, str | None]] = set()
    for _, source, sentence in sorted(candidates, key=lambda item: -item[0]):
        key = (source["url"], source["reference"])
        terms = keywords(sentence)
        if key in seen_sources or any(
            len(terms & previous) / max(1, min(len(terms), len(previous))) >= 0.65
            for previous in seen_terms
        ):
            continue
        selected.append((source, sentence))
        seen_sources.add(key)
        seen_terms.append(terms)
        if len(selected) == limit:
            break
    return selected
