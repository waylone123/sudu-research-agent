"""Topic aliases and evidence vocabulary for the offline corpus."""
import re

TOPICS = {
    "AI in education": ("ai in education", "ai and education", "educational ai", "ai tutors", "ai tutoring", "artificial intelligence in education", "classrooms"),
    "renewable energy": ("renewable energy", "renewables", "solar power", "wind power", "clean energy"),
    "cybersecurity": ("cybersecurity", "cyber security", "information security", "ransomware", "cyber risk"),
    "electric vehicles": ("electric vehicles", "electric vehicle", "electric cars", "electric car", "evs", "ev"),
    "remote work": ("remote work", "working from home", "work from home", "hybrid work", "telework", "telecommuting"),
    "blockchain": ("blockchain", "distributed ledger", "smart contracts", "smart contract"),
    "climate change": ("climate change", "global warming", "climate adaptation", "climate risks"),
    "healthcare AI": ("healthcare ai", "ai in healthcare", "medical ai", "clinical ai", "ai in medicine", "ai for healthcare"),
}

FOCUS_TERMS = {
    "benefits": frozenset("benefit benefits advantage advantages improve improves improved reduce reduces reduced savings efficiency opportunity opportunities useful strengths upside faster flexibility gains".split()),
    "risks": frozenset("risk risks cost costs costly limitation limitations challenge challenges disadvantage disadvantages drawback drawbacks tradeoff tradeoffs concern concerns downside expensive higher shortage bias difficult barriers burden losses penalties friction downtime".split()),
}
STOP_WORDS = frozenset(
    "a an and are as at be by can could do does for from had has have how i in is it its me of on or our should that the their them these this those to up use was we were what when where which who why will with would you your research overview evidence about impacts impact explain tell describe compare versus pros cons please more".split()
)


def words(value: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", value.casefold()))


def keywords(value: str) -> set[str]:
    return {word for word in words(value) - STOP_WORDS if len(word) > 1}


def detect_topics(text: str) -> list[str]:
    normalized = " ".join(re.findall(r"[^\W_]+", text.casefold()))
    spans = []
    for topic, aliases in TOPICS.items():
        positions = [match.start() for alias in aliases if (match := re.search(rf"\b{re.escape(alias)}\b", normalized))]
        if positions:
            spans.append((min(positions), topic))
    return [topic for _, topic in sorted(spans)]


def question_focus(text: str) -> str:
    tokens = words(text)
    if tokens & {"compare", "versus", "vs", "tradeoffs", "tradeoff"} or {"pros", "cons"} <= tokens:
        return "comparison"
    if tokens & FOCUS_TERMS["risks"]:
        return "risks"
    if tokens & FOCUS_TERMS["benefits"]:
        return "benefits"
    return "overview"
