"""Build Markdown findings exclusively from retrieved, numbered evidence."""
import re

from langchain_core.messages import AIMessage

from app.llm import FALLBACK_WARNING, LanguageModel, ModelUnavailable
from app.state import ResearchState, Source
from app.tools.summarizer import evidence_notes
from app.topics import detect_topics


def markdown_text(value: str) -> str:
    # Escape Markdown control characters from query and evidence. The browser also renders via text nodes.
    return re.sub(r"([\\`*_{}\[\]<>])", r"\\\1", value)


def respond(state: ResearchState, model: LanguageModel) -> dict:
    topic = state["current_topic"]
    question = state["user_input"]
    plan = state["research_plan"]
    sources = [source for source in state["retrieved_sources"] if source["score"] >= 0.34]
    sections = (
        [("Benefits and impact", "benefits"), ("Costs and limitations", "risks")]
        if plan["needs_both"] else [(None, plan["focus"])]
    )
    selected: list[Source] = []
    warnings = list(state.get("warnings", []))
    if state.get("reuse_evidence"):
        introduction = "Using the sources from this conversation."
    else:
        introduction = f"Here’s what the retrieved evidence says about **{markdown_text(topic)}**."
    body = [introduction, "", "## Key Findings"]

    groups = []
    for index, (heading, focus) in enumerate(sections):
        limit = 2 if heading else 4
        evidence_query = plan["questions"][index] if plan["needs_both"] else question
        topics = detect_topics(topic)
        if len(topics) >= 2:
            for name in topics:
                matches = [
                    source for source in sources
                    if name in detect_topics(source["title"] + " " + source["content"])
                ]
                groups.append((name, evidence_notes(matches, evidence_query, focus, limit=2)))
        else:
            groups.append((heading, evidence_notes(sources, evidence_query, focus, limit=limit)))
    # The model can order preselected findings. Only literal evidence and programmatic citations are rendered.
    orderings = [list(range(len(notes))) for _, notes in groups]
    if model.enabled:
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
            if source not in selected:
                selected.append(source)
            body.append(f"- {markdown_text(sentence)} [{selected.index(source) + 1}]")

    answer = "\n".join(body)
    citations = [
        {key: source[key] for key in ("title", "url", "reference", "tool", "origin", "score", "snippet")}
        for source in selected
    ]
    metadata = {"sources": citations, "topic": topic, "warnings": warnings, "error": None}
    return {"final_answer": answer, "warnings": warnings,
            "messages": [AIMessage(content=answer, additional_kwargs=metadata)]}
