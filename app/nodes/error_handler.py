"""Turn workflow failures into a readable, checkpointed chat response."""
from langchain_core.messages import AIMessage

from app.state import ResearchState
from app.topics import detect_topics


def handle_error(state: ResearchState, *, live_search: bool) -> dict:
    error = state.get("error")
    if error is None:
        topic = state.get("research_topic", "")
        message = "I couldn’t find enough relevant evidence for this question."
        if not live_search and not detect_topics(topic):
            message += " The offline library covers a limited set of topics. Try AI in education, electric vehicles, or another example."
        elif state["research_plan"].get("scope"):
            message += f" The sources I found don’t establish that detail about {topic}. Try a related question or add a source that addresses it."
        else:
            message += " Try rephrasing the question or adding a source that addresses it."
        if state.get("current_topic") and state["current_topic"] != topic:
            message += f" You can still ask a follow-up about {state['current_topic']}."
        error = {"code": "no_results", "message": message}
    answer = error["message"]
    metadata = {"sources": [], "topic": state.get("current_topic", ""), "warnings": state.get("warnings", []), "error": error}
    return {"error": error, "final_answer": answer, "messages": [AIMessage(content=answer, additional_kwargs=metadata)]}
