"""Read durable successful research, including checkpoints from the initial release."""
from langchain_core.messages import AIMessage, HumanMessage

from app.state import ResearchMemory, ResearchState


def successful_research(state: ResearchState) -> ResearchMemory:
    if "memory" in state:
        return state["memory"]

    messages = state.get("messages", [])
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if not isinstance(message, AIMessage):
            continue
        metadata = message.additional_kwargs
        if metadata.get("error") is not None or not metadata.get("topic") or not metadata.get("sources"):
            continue
        topic = metadata["topic"]
        # A legacy failed turn could have replaced the corpus pool. Recover the topic
        # from the successful message and run retrieval again if the pool is untrustworthy.
        sources = state.get("retrieved_sources", []) if index == len(messages) - 1 and state.get("current_topic") == topic else []
        question = next(
            (prior.content for prior in reversed(messages[:index]) if isinstance(prior, HumanMessage)),
            "",
        )
        return {"topic": topic, "question": question, "sources": sources}

    return {"topic": "", "question": "", "sources": []}
