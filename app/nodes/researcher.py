"""Dispatch planned tools, stream their progress, and merge evidence across attempts."""
from time import perf_counter

from langgraph.config import get_stream_writer

from app.state import ResearchState
from app.topics import detect_topics, keywords

MAX_RETRIES = 2
TOOL_ERROR = {"code": "tool_failure", "message": "The research tools could not finish. Try this question again."}
WEB_FALLBACK = "Tavily returned no usable results for at least one search. The agent checked the offline collection instead. If this keeps happening, check your API key, quota, and connection."


def research(state: ResearchState, registry: dict, *, live_search: bool = False) -> dict:
    writer = get_stream_writer()
    attempt = state.get("retry_count", 0)
    topic = state["research_topic"]
    plan = state["research_plan"]
    trace_calls: list[dict] = []
    warnings = list(state.get("warnings", []))
    collected = {tool: list(items) for tool, items in state.get("tool_results", {}).items()}
    successes = 0
    failures = 0

    def call_tool(name, value, arguments):
        nonlocal successes, failures
        call_id = f"{attempt}-{len(trace_calls)}"
        event = {"type": "tool_call", "node": "researcher", "tool": name, "id": call_id, "params": arguments}
        writer({**event, "status": "running"})
        started = perf_counter()
        try:
            found = registry[name](value)
        except Exception:
            failures += 1
            found = None
        else:
            if name != "summarizer":
                successes += 1
        finished = {
            **event, "status": "failed" if found is None else "completed",
            "hits": len(found) if found is not None else 0,
            "duration_ms": round((perf_counter() - started) * 1000, 2),
            "origins": sorted({source["origin"] for source in found or []}),
        }
        if name == "web_search" and live_search and found is not None and "tavily" not in finished["origins"]:
            if WEB_FALLBACK not in warnings:
                warnings.append(WEB_FALLBACK)
        trace_calls.append(finished)
        writer(finished)
        return found

    if attempt == 0:
        queries = plan["queries"]
    elif plan["scope"]:
        # Search alternative wording for the same detail; never broaden a scoped
        # question to generic findings about the surrounding topic.
        known_topic = topic if detect_topics(topic) else ""
        detail = " ".join(plan["scope"])
        queries = [
            f"{known_topic} {detail} {plan['focus']}".strip()
            if attempt == 1 else f"{known_topic} {state['user_input']} evidence".strip()
        ]
    elif attempt == 1:
        queries = [f"{topic} {plan['focus']} evidence"] if detect_topics(topic) else [" ".join(sorted(keywords(topic)))]
    else:
        queries = [f"{topic} tradeoffs costs benefits"] if detect_topics(topic) else [topic]

    for query in dict.fromkeys(queries):
        if not query:
            continue
        for name in plan["tools"]:
            if name == "summarizer":
                continue
            found = call_tool(name, query, {"query": query})
            if found:
                collected.setdefault(name, []).extend(found)

    all_results = [result for results in collected.values() for result in results]
    ranked = call_tool("summarizer", all_results, {"result_count": len(all_results)})
    # Preserve already collected evidence if just the note tool fails.
    sources = ranked if ranked is not None else all_results
    failed = bool(failures and not successes and not sources)
    if failures and sources:
        warning = "A research tool was unavailable. The answer uses the evidence that was retrieved."
        if warning not in warnings:
            warnings.append(warning)
    return {
        "tool_results": collected, "retrieved_sources": sources, "retry_count": attempt + 1,
        "error": TOOL_ERROR if failed else None, "last_research_failed": failed,
        "warnings": warnings, "_trace_calls": trace_calls,
    }
