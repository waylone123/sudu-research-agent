"""Turn workflow failures into a readable, checkpointed chat response."""
from langchain_core.messages import AIMessage

from app.state import ResearchState

NO_RESULTS = {
    "code": "no_results",
    "message": "I couldn’t find enough relevant evidence for this question. Try a more specific topic or one of the example questions.",
}


def handle_error(state: ResearchState) -> dict:
    error = state.get("error") or NO_RESULTS
    answer = error["message"]
    metadata = {"sources": [], "topic": state.get("current_topic", ""), "warnings": state.get("warnings", []), "error": error}
    return {"error": error, "final_answer": answer, "messages": [AIMessage(content=answer, additional_kwargs=metadata)]}
