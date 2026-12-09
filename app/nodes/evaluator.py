"""Check relevance, minimum evidence, and the perspectives requested."""
from app.state import ResearchState
from app.tools.summarizer import enough_evidence, planned_notes


def evaluate(state: ResearchState) -> dict:
    plan = state["research_plan"]
    groups = planned_notes(state["retrieved_sources"], state["user_input"], state["research_topic"], plan)
    return {"sufficient": enough_evidence(groups, plan)}
