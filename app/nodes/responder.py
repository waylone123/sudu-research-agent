"""Build Markdown findings exclusively from retrieved, numbered evidence."""
import re

from langchain_core.messages import AIMessage

from app.llm import FALLBACK_WARNING, LanguageModel, ModelUnavailable
from app.state import ResearchState, Source
from app.tools.summarizer import planned_notes, summarize


def markdown_text(value: str) -> str:
    # Escape Markdown control characters from query and evidence. The browser also renders via text nodes.
    return re.sub(r"([\\`*_{}\[\]<>])", r"\\\1", value)


def respond(state: ResearchState, model: LanguageModel) -> dict:
    if state["intent"] == "conversation":
        answer = state["final_answer"]
        metadata = {"sources": [], "topic": state["current_topic"], "warnings": [], "error": None}
        return {"messages": [AIMessage(content=answer, additional_kwargs=metadata)]}

    topic = state["research_topic"]
    question = state["user_input"]
    plan = state["research_plan"]
    sources = state["retrieved_sources"]
    selected: list[Source] = []
    citation_numbers: dict[tuple[str, str | None, str | None], int] = {}
    warnings = list(state.get("warnings", []))
    if state.get("reuse_evidence"):
        introduction = "Using the sources from this conversation."
    else:
        introduction = f"Here’s what the retrieved evidence says about **{markdown_text(topic)}**."
    body = [introduction, "", "## Key Findings"]

    groups = planned_notes(sources, question, topic, plan)
    # The model can order preselected findings. Only literal evidence and programmatic citations are rendered.
    orderings = [list(range(len(notes))) for _, notes in groups]
    if model.enabled and FALLBACK_WARNING not in warnings:
        try:
            payload = [
                {"heading": heading, "findings": [sentence for _, sentence in notes]}
                for heading, notes in groups
            ]
            output = model.json_object(
                "Given the question and groups of quotes, rank each group's quotes by usefulness. "
                "Return a JSON object with 'orderings', one zero-based index list per group. Include each index exactly once.",
                {"question": question, "groups": payload},
            )
            proposed = output.get("orderings")
            if not isinstance(proposed, list) or len(proposed) != len(orderings):
                raise ModelUnavailable
            for expected, group in zip(orderings, proposed):
                if not isinstance(group, list) or any(type(index) is not int for index in group) or sorted(group) != expected:
                    raise ModelUnavailable
            orderings = proposed
        except ModelUnavailable:
            if FALLBACK_WARNING not in warnings:
                warnings.append(FALLBACK_WARNING)

    for (heading, notes), indices in zip(groups, orderings):
        if heading:
            body.extend(["", f"### {heading}"])
        for index in indices:
            source, sentence = notes[index]
            identity = (source["tool"], source["url"], source["reference"])
            if identity not in citation_numbers:
                selected.append(source)
                citation_numbers[identity] = len(selected)
            body.append(f"- {markdown_text(sentence)} [{citation_numbers[identity]}]")

    answer = "\n".join(body)
    citations = [
        {key: source[key] for key in ("title", "url", "reference", "tool", "origin", "score", "snippet")}
        for source in selected
    ]
    metadata = {"sources": citations, "topic": topic, "warnings": warnings, "error": None}
    previous = state["memory"]
    prior_sources = previous["sources"] if previous["topic"] == topic else []
    memory = {"topic": topic, "question": question, "sources": summarize([*sources, *prior_sources])[:24]}
    return {
        "final_answer": answer, "warnings": warnings, "current_topic": topic, "memory": memory,
        "messages": [AIMessage(content=answer, additional_kwargs=metadata)],
    }
