"""Build and instrument the same conditional graph for HTTP, SSE and the CLI."""
from functools import partial
from time import perf_counter

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from app.config import Settings
from app.llm import LanguageModel
from app.nodes.error_handler import handle_error
from app.nodes.evaluator import evaluate
from app.nodes.planner import plan_research
from app.nodes.researcher import MAX_RETRIES, research
from app.nodes.responder import respond
from app.state import ResearchState
from app.tools.registry import build_registry

GRAPH_RECURSION_LIMIT = 14


def after_planner(state: ResearchState) -> str:
    if state["intent"] == "invalid":
        return "invalid"
    if state["intent"] == "ambiguous":
        return "clarify"
    if state["intent"] == "conversation":
        return "reply"
    if state["intent"] == "follow_up" and state["reuse_evidence"]:
        return "reuse"
    return "research"


def after_researcher(state: ResearchState) -> str:
    if not state["last_research_failed"]:
        return "evaluate"
    # retry_count holds attempts started. Three attempts allow two retries.
    return "retry" if state["retry_count"] <= MAX_RETRIES else "failed"


def after_evaluator(state: ResearchState) -> str:
    if state["sufficient"]:
        return "answer"
    return "retry" if state["retry_count"] <= MAX_RETRIES else "no evidence"


def instrument(name, node):
    def run(state: ResearchState) -> dict:
        writer = get_stream_writer()
        first = {"node": name, "attempt": state.get("retry_count", 0) + 1 if name == "researcher" else None}
        writer({"type": "node_start", **first, "status": "running"})
        started = perf_counter()
        update = node(state)
        entry = {
            **first, "status": "failed" if (
                name == "error_handler" or update.get("error") or update.get("last_research_failed")
            ) else "completed",
            "duration_ms": round((perf_counter() - started) * 1000, 2),
            "tools": update.pop("_trace_calls", []),
        }
        if name == "planner":
            entry["topic"] = update["research_topic"] or update["current_topic"]
            entry["intent"] = update["intent"]
            entry["questions"] = update["research_plan"].get("questions", [])
            entry["reused_evidence"] = update["reuse_evidence"]
        if name == "evaluator":
            entry["sufficient"] = update["sufficient"]
            entry["hits"] = len(state["retrieved_sources"])
        trace = [*state.get("trace", []), entry]
        if name in {"responder", "error_handler"}:
            message = update["messages"][0]
            update["messages"] = [message.model_copy(
                update={"additional_kwargs": {**message.additional_kwargs, "trace": trace}}
            )]
        writer({"type": "node_end", **entry})
        return {**update, "trace": trace}

    return run


def build_graph(settings: Settings, checkpointer=None, registry=None):
    model = LanguageModel(settings)
    registry = build_registry(settings) if registry is None else registry
    builder = StateGraph(ResearchState)
    for name, node in {
        "planner": partial(plan_research, model=model),
        "researcher": partial(research, registry=registry, live_search=bool(settings.tavily_key)),
        "evaluator": evaluate,
        "responder": partial(respond, model=model),
        "error_handler": partial(handle_error, live_search=bool(settings.tavily_key)),
    }.items():
        builder.add_node(name, instrument(name, node))
    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", after_planner, {
        "invalid": "error_handler", "clarify": "error_handler", "reply": "responder",
        "reuse": "responder", "research": "researcher",
    })
    builder.add_conditional_edges("researcher", after_researcher, {
        "evaluate": "evaluator", "retry": "researcher", "failed": "error_handler",
    })
    builder.add_conditional_edges("evaluator", after_evaluator, {
        "answer": "responder", "retry": "researcher", "no evidence": "error_handler",
    })
    builder.add_edge("responder", END)
    builder.add_edge("error_handler", END)
    return builder.compile(checkpointer=checkpointer, name="Research Assistant Agent")
