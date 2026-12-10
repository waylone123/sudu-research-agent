"""Deduplicate retrieved passages and select verbatim, query-relevant notes."""
from itertools import pairwise
import re

from app.relevance import concept_terms
from app.state import ResearchPlan, Source
from app.topics import FOCUS_TERMS, detect_topics, keywords, words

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
METHODOLOGY = re.compile(r"\b(?:(?:can|should) (?:compare|estimate|measure)|useful pilot)\b", re.I)
HARM_SIGNAL = re.compile(
    r"\b(?:harm(?:s|ed)?|perform(?:s|ed)? worse|undermine(?:s|d)?|erode(?:s|d)?|"
    r"(?:fewer|reduce[sd]?|diminish(?:es)?) (?:the )?opportunit(?:y|ies))\b", re.I,
)
BENEFIT_SIGNAL = re.compile(r"\b(?:gives?|offers?)\b.{0,50}\b(?:a way|an opportunity) to\b", re.I)
OBSERVED_OUTCOME = re.compile(r"\b(?:experiment|trial|observed|performed worse|improved)\b", re.I)


def summarize(results: list[Source]) -> list[Source]:
    unique = {}
    for result in sorted(results, key=lambda source: -source["score"]):
        # Live searches can retrieve different excerpts from the same URL on retry.
        excerpt = result["content"] if result["origin"] == "tavily" else None
        identity = (result["url"], result["reference"], result["tool"], excerpt)
        unique.setdefault(identity, result)
    return list(unique.values())


def evidence_passages(source: Source, required: set[str]) -> list[str]:
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])|\n+", source["content"])
        if sentence.strip()
    ]
    if source["origin"] == "tavily" and required:
        # A web excerpt can name the subject in one sentence and report the
        # result in the next. Cite the contiguous pair to retain the context.
        pairs = []
        for first, second in pairwise(sentences):
            first_terms, second_terms = concept_terms(first), concept_terms(second)
            if required <= (first_terms | second_terms) and not (
                required <= first_terms or required <= second_terms
            ):
                pairs.append(f"{first} {second}")
        return sentences + pairs
    return sentences


def evidence_notes(
    sources: list[Source], query: str, focus: str, limit: int = 4, scope: tuple[str, ...] = (),
) -> list[tuple[Source, str]]:
    query_words = keywords(query)
    required = set(scope)
    aspects = FOCUS_TERMS.get(focus, frozenset())
    candidates = []
    for source in sources:
        for sentence in evidence_passages(source, required):
            if len(sentence) < 38 or len(sentence) > 650:
                continue
            if required and not required <= concept_terms(sentence):
                continue
            tokens = words(sentence)
            if focus in {"benefits", "risks"}:
                remaining = MITIGATION.sub("", sentence)
                harm = HARM_SIGNAL.search(remaining)
                if focus == "benefits" and (harm or not (tokens & aspects or BENEFIT_SIGNAL.search(sentence))):
                    continue
                if focus == "risks" and not (harm or (tokens & aspects and RISK_SIGNAL.search(remaining))):
                    continue
            context_penalty = 0.9 if CONTEXT_DEPENDENT.search(sentence) or METHODOLOGY.search(sentence) else 0.0
            outcome_bonus = 0.65 if required and OBSERVED_OUTCOME.search(sentence) else 0.0
            relevance = (
                0.6 * len(tokens & aspects) + 0.35 * len(tokens & query_words)
                + source["score"] + outcome_bonus - context_penalty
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


def planned_notes(
    sources: list[Source], question: str, topic: str, plan: ResearchPlan,
) -> list[tuple[str | None, list[tuple[Source, str]]]]:
    """Use the same scope and perspective checks for routing and final citations."""
    pool = [source for source in sources if source["score"] >= 0.34]
    scope = tuple(plan["scope"])
    if plan["needs_both"]:
        return [
            (heading, evidence_notes(pool, plan["questions"][index], focus, limit=2, scope=scope))
            for index, (heading, focus) in enumerate((
                ("Benefits and impact", "benefits"), ("Costs and limitations", "risks"),
            ))
        ]
    topics = detect_topics(topic)
    if len(topics) >= 2:
        groups = []
        for name in topics:
            matches = [
                source for source in pool
                if name in detect_topics(source["title"] + " " + source["content"])
            ]
            groups.append((name, evidence_notes(matches, question, plan["focus"], limit=2, scope=scope)))
        return groups
    return [(None, evidence_notes(pool, question, plan["focus"], scope=scope))]


def enough_evidence(groups: list[tuple[str | None, list[tuple[Source, str]]]], plan: ResearchPlan) -> bool:
    if plan["scope"] or len(groups) > 1:
        # A directly matching passage can answer a narrow question. For comparisons,
        # require a supported finding in each requested section.
        return all(notes for _, notes in groups)
    notes = groups[0][1]
    return len(notes) >= 2 or bool(notes and notes[0][0]["score"] >= 0.72)
