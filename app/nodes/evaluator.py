"""Check relevance, minimum evidence, and the perspectives requested."""
from app.state import ResearchState
from app.tools.summarizer import evidence_notes
from app.topics import detect_topics


def evaluate(state: ResearchState) -> dict:
    sources = [source for source in state["retrieved_sources"] if source["score"] >= 0.34]
    plan = state["research_plan"]
    query = state["user_input"]
    focus = plan["focus"]
    notes = evidence_notes(sources, query, focus)
    sufficient = len(notes) >= 2 or bool(notes and notes[0][0]["score"] >= 0.72)
    if plan["needs_both"]:
        sufficient = all(evidence_notes(sources, query, aspect, limit=1) for aspect in ("benefits", "risks"))
    topics = detect_topics(state["current_topic"])
    if sufficient and len(topics) >= 2:
        sufficient = all(evidence_notes(
            [source for source in sources if topic in detect_topics(source["title"] + " " + source["content"])],
            query, focus, limit=1,
        ) for topic in topics)
    return {"sufficient": sufficient}
