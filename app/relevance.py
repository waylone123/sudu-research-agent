"""Normalize question details independently of the broad topic and answer angle."""
import re
from collections.abc import Iterable

from app.topics import STOP_WORDS, TOPICS, normalized_query

# Collapse equivalent search concepts without treating every word about a topic as evidence.
CONCEPTS = {
    "student": ("children", "child", "kids", "kid", "pupil", "pupils", "schoolchildren", "student", "students", "learner", "learners", "adolescent", "adolescents"),
    "reasoning": (
        "critical thinking", "thinking skills", "critical reasoning", "reasoning skills",
        "independent thinking", "independent learning", "independent problem solving", "problem solving",
        "think independently", "think for themselves", "reason independently",
        "solve problems independently", "solving problems independently",
        "recalling and applying concepts independently", "cognitive skills", "cognition", "reasoning", "thinking", "think",
    ),
    "development": ("cognitive development", "brain development", "neurodevelopment"),
    "grid": ("electricity grid", "electricity grids", "power grid", "power grids", "power system", "power systems", "electricity system", "electricity systems", "grid", "grids"),
    "charging": ("charging station", "charging stations", "charge point", "charge points", "charging", "charger", "chargers", "recharge"),
    "privacy": ("data protection", "privacy"),
    "airquality": ("air pollution", "air quality", "exhaust pollution"),
    "intrusion": ("hacker", "hackers", "unauthorized access", "account compromise", "compromised account", "account takeover"),
}
FORM_TO_CONCEPT = {form: concept for concept, forms in CONCEPTS.items() for form in forms}
CONCEPT_PATTERN = re.compile(
    r"\b(?:" + "|".join(map(re.escape, sorted(FORM_TO_CONCEPT, key=len, reverse=True))) + r")\b"
)
QUESTION_FILLER = frozenset(
    "affect affects affecting effect effects influence influences impact impact on using usage used works work working "
    "benefit advantage disadvantage risk cost limitation drawback challenge downside upside pro con strength weakness tradeoff tradeoffs "
    "good bad better best improve improving improved improvement positive negative main key actual specifically example examples "
    "learn of explain show "
    "help give want need know difference versus vs followup former latter same question consider topic "
    "possible much often ever also then there any something general do did why biggest further deeper "
    "important importance matter happen happening".split()
)


def normalized(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("sses", "ches", "shes", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is", "ics")):
        return word[:-1]
    return word


def concept_terms(text: str) -> set[str]:
    value = CONCEPT_PATTERN.sub(lambda match: FORM_TO_CONCEPT[match[0]], normalized(text))
    return {singular(word) for word in value.split() if word not in STOP_WORDS and len(word) > 1}


def question_scope(question: str, topics: Iterable[str] = ()) -> list[str]:
    """Keep requested outcomes or constraints after removing the named subject and question framing."""
    text = normalized_query(question)
    text = re.sub(r"^how (?:do|can|should) (?:i|we|you) (?:make|build|create|train|develop)\b", " ", text)
    text = re.sub(r"\bto (?:make|build|create|train|develop)\b", " ", text)
    text = re.sub(r"^(?:please )?(?:make|build|create|train|develop)\b", " ", text)
    topics = tuple(topics)
    for topic in topics:
        aliases = TOPICS.get(topic, (normalized(topic),))
        for alias in sorted(aliases, key=len, reverse=True):
            text = re.sub(rf"\b{re.escape(alias)}\b", " ", text)

    filler = QUESTION_FILLER
    if "cybersecurity" in topics:
        # The bundled overview already studies cybersecurity in a business setting.
        filler = filler | {"business"}
    if set(topics) & {"AI in education", "healthcare AI", "AI"}:
        filler = filler | {"ai", "artificial", "intelligence"}

    return sorted(concept_terms(text) - filler)
