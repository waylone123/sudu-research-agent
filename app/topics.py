"""Topic aliases and evidence vocabulary for the offline corpus."""
from difflib import get_close_matches
from functools import lru_cache
import re

TOPICS = {
    "AI in education": (
        "ai in education", "ai and education", "ai for education", "educational ai", "ai tutors", "ai tutoring",
        "ai in schools", "ai tools in schools", "ai in the classroom", "ai in classrooms",
        "ai for teachers", "chatgpt in education", "chatgpt in schools",
        "artificial intelligence in education", "artificial intelligence in schools",
    ),
    "renewable energy": ("renewable energy", "renewables", "solar power", "wind power", "clean energy"),
    "cybersecurity": ("cybersecurity", "cyber security", "information security", "ransomware", "cyber risk"),
    "electric vehicles": ("electric vehicles", "electric vehicle", "electric cars", "electric car", "evs", "ev"),
    "remote work": ("remote work", "working from home", "work from home", "hybrid work", "telework", "telecommuting"),
    "blockchain": ("blockchain", "distributed ledger", "smart contracts", "smart contract"),
    "climate change": ("climate change", "global warming", "climate adaptation", "climate risks"),
    "healthcare AI": (
        "healthcare ai", "ai in healthcare", "medical ai", "clinical ai", "ai in medicine", "ai for healthcare",
        "ai in health care", "ai in hospitals", "ai for doctors", "artificial intelligence in healthcare",
    ),
}

FOCUS_TERMS = {
    "benefits": frozenset("benefit benefits advantage advantages improve improves improved reduce reduces reduced savings efficiency opportunity opportunities useful strength strengths upside upsides pros positive faster flexibility gains".split()),
    "risks": frozenset("risk risks cost costs costly limitation limitations challenge challenges disadvantage disadvantages drawback drawbacks tradeoff tradeoffs concern concerns downside downsides cons negative expensive higher shortage bias difficult barriers burden losses penalties friction downtime weakness weaknesses".split()),
}
BENEFIT_ANGLES = {"pros", "benefit", "benefits", "advantage", "advantages", "strengths"}
RISK_ANGLES = {"cons", "cost", "costs", "risk", "risks", "disadvantage", "disadvantages", "drawbacks", "weaknesses"}
QUERY_WORDS = {
    token for aliases in TOPICS.values() for alias in aliases for token in alias.split()
    if len(token) >= 6
} | {"advantage", "advantages", "disadvantage", "disadvantages", "benefits", "important"}
STOP_WORDS = frozenset(
    "a an and are as at be by can could do does for from had has have how i in is it its me of on or our should that the their them these this those to up use was we were what when where which who why will with would you your research overview evidence about impacts impact explain tell describe compare versus pros cons please more".split()
)


def words(value: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", value.casefold()))


def keywords(value: str) -> set[str]:
    return {word for word in words(value) - STOP_WORDS if len(word) > 1}


@lru_cache(maxsize=512)
def correct_word(word: str) -> str:
    if len(word) < 6 or word in QUERY_WORDS:
        return word
    candidates = [term for term in QUERY_WORDS if term[:2] == word[:2] and abs(len(term) - len(word)) <= 1]
    matches = get_close_matches(word, candidates, n=2, cutoff=0.85)
    return matches[0] if len(matches) == 1 else word


def normalized_query(text: str) -> str:
    return " ".join(correct_word(word) for word in re.findall(r"[^\W_]+", text.casefold()))


def detect_topics(text: str) -> list[str]:
    normalized = normalized_query(text)
    spans = []
    for topic, aliases in TOPICS.items():
        positions = [match.start() for alias in aliases if (match := re.search(rf"\b{re.escape(alias)}\b", normalized))]
        if positions:
            spans.append((min(positions), topic))
    return [topic for _, topic in sorted(spans)]


def question_focus(text: str) -> str:
    tokens = set(normalized_query(text).split())
    paired_angles = tokens & BENEFIT_ANGLES and tokens & RISK_ANGLES and tokens & {"and", "or"}
    if tokens & {"compare", "versus", "vs", "tradeoffs", "tradeoff"} or paired_angles:
        return "comparison"
    if tokens & FOCUS_TERMS["risks"]:
        return "risks"
    if tokens & (FOCUS_TERMS["benefits"] | {"important", "importance", "matters"}):
        return "benefits"
    return "overview"
