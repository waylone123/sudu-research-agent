from dataclasses import replace
import re

import httpx
import pytest

from app.config import Settings
from app.graph import after_evaluator, after_planner, after_researcher
from app.llm import LanguageModel
from app.nodes.planner import plan_research
from app.runtime import ResearchRuntime
from app.tools.registry import build_registry

EV = "What are the benefits of electric vehicles?"
FOLLOW_UP = "What are their disadvantages?"


@pytest.mark.parametrize(
    "question,previous,intent,topic",
    [
        (EV, "", "new_research", "electric vehicles"),
        (FOLLOW_UP, "electric vehicles", "follow_up", "electric vehicles"),
        ("What about blockchain?", "electric vehicles", "new_research", "blockchain"),
        ("Explain supply chain resilience", "", "new_research", "supply chain resilience"),
        ("", "", "invalid", ""),
        ("\ufffd\ufffdabc", "", "invalid", ""),
        ("\x00wind", "", "invalid", ""),
        ("?? $$ !!", "", "invalid", ""),
        ("AI", "", "invalid", ""),
        (FOLLOW_UP, "", "ambiguous", ""),
    ],
)
def test_planner_intent(question, previous, intent, topic):
    result = plan_research(
        {"user_input": question, "memory": {"topic": previous, "question": "", "sources": []}},
        LanguageModel(Settings()),
    )
    assert result["intent"] == intent
    assert result["research_topic"] == topic
    assert result["current_topic"] == previous
    if intent == "follow_up":
        assert all(topic in query for query in result["research_plan"]["queries"])
        assert result["reuse_evidence"] is False


@pytest.mark.parametrize(
    "router,state,expected",
    [
        (after_planner, {"intent": "invalid"}, "invalid"),
        (after_planner, {"intent": "ambiguous"}, "clarify"),
        (after_planner, {"intent": "conversation"}, "reply"),
        (after_planner, {"intent": "follow_up", "reuse_evidence": True}, "reuse"),
        (after_planner, {"intent": "follow_up", "reuse_evidence": False}, "research"),
        (after_planner, {"intent": "new_research"}, "research"),
        (after_researcher, {"last_research_failed": False}, "evaluate"),
        (after_researcher, {"last_research_failed": True, "retry_count": 2}, "retry"),
        (after_researcher, {"last_research_failed": True, "retry_count": 3}, "failed"),
        (after_evaluator, {"sufficient": True}, "answer"),
        (after_evaluator, {"sufficient": False, "retry_count": 2}, "retry"),
        (after_evaluator, {"sufficient": False, "retry_count": 3}, "no evidence"),
    ],
)
def test_every_conditional_route(router, state, expected):
    assert router(state) == expected


def test_success_has_only_retrieved_citations_and_live_events(settings):
    events = []
    with ResearchRuntime(settings) as runtime:
        result = runtime.turn("ev", EV, events.append)
        state = runtime.graph.get_state(runtime.config("ev")).values
    assert result["error"] is None
    assert [entry["node"] for entry in result["trace"]] == ["planner", "researcher", "evaluator", "responder"]
    evidence = state["retrieved_sources"]
    findings = re.findall(r"^- (.+) \[(\d+)\]$", result["answer"], flags=re.M)
    assert findings and len(result["sources"]) == len(findings)
    for sentence, number in findings:
        cited = result["sources"][int(number) - 1]
        assert any(
            item["title"] == cited["title"] and item["url"] == cited["url"]
            and item["reference"] == cited["reference"] and sentence in item["content"]
            for item in evidence
        )
    assert {event["type"] for event in events} == {"node_start", "node_end", "tool_call", "token", "done"}
    assert events[-1]["type"] == "done"
    assert "".join(event["text"] for event in events if event["type"] == "token") == result["answer"]
    assert {event["tool"] for event in events if event["type"] == "tool_call"} == {
        "web_search", "document_retrieval", "summarizer",
    }


def test_persistence_across_runtime_instances_and_thread_isolation(settings):
    with ResearchRuntime(settings) as runtime:
        first = runtime.turn("ev", EV)
        assert first["error"] is None
        assert runtime.rename("ev", "My EV notes")
        runtime.turn("other", "What are the advantages of remote work?")
    with ResearchRuntime(settings) as runtime:
        assert runtime.history("ev")["messages"][1]["content"] == first["answer"]
        assert runtime.history("other")["topic"] == "remote work"
        assert {item["id"]: item["title"] for item in runtime.threads()}["ev"] == "My EV notes"
        second = runtime.turn("ev", FOLLOW_UP)
        assert second["topic"] == "electric vehicles"
        assert second["error"] is None
        assert [entry["node"] for entry in second["trace"]] == ["planner", "responder"]
        assert "purchase price" in second["answer"]
        assert "charging" in second["answer"]
        assert len(runtime.history("ev")["messages"]) == 4
        runtime.delete("ev")
    with ResearchRuntime(settings) as runtime:
        assert runtime.history("ev")["messages"] == []
        assert [item["id"] for item in runtime.threads()] == ["other"]


def test_empty_input_reaches_error_handler(settings):
    with ResearchRuntime(settings) as runtime:
        result = runtime.turn("invalid", "  ")
    assert result["error"]["code"] == "invalid_input"
    assert [entry["node"] for entry in result["trace"]] == ["planner", "error_handler"]


def test_no_results_and_missing_corpus_are_bounded(settings, tmp_path):
    missing = replace(settings, docs_dir=tmp_path / "missing-dir", mock_file=tmp_path / "missing.json")
    with ResearchRuntime(missing) as runtime:
        result = runtime.turn("ev", EV)
    assert result["error"]["code"] == "no_results"
    assert result["sources"] == []
    attempts = [entry for entry in result["trace"] if entry["node"] == "researcher"]
    assert [entry["attempt"] for entry in attempts] == [1, 2, 3]
    assert len({entry["tools"][0]["params"]["query"] for entry in attempts}) == 3
    assert result["trace"][-1]["node"] == "error_handler"


def test_tool_exceptions_reach_friendly_error_after_two_retries(settings):
    def broken(_):
        raise OSError("nightly tool outage")

    registry = build_registry(settings)
    registry.update(web_search=broken, document_retrieval=broken)
    with ResearchRuntime(settings, registry) as runtime:
        result = runtime.turn("ev", EV)
    assert result["error"]["code"] == "tool_failure"
    assert "nightly tool outage" not in result["answer"]
    assert [event["node"] for event in result["trace"]] == [
        "planner", "researcher", "researcher", "researcher", "error_handler",
    ]


def test_one_tool_can_fail_and_answer_uses_remaining_evidence(settings):
    def broken(_):
        raise OSError("search unavailable")

    registry = build_registry(settings)
    registry["web_search"] = broken
    with ResearchRuntime(settings, registry) as runtime:
        result = runtime.turn("ev", EV)
    assert result["error"] is None
    assert result["warnings"]
    assert {source["tool"] for source in result["sources"]} == {"document_retrieval"}


def test_openai_failure_falls_back_to_same_graph(settings, monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise httpx.ConnectError("Provider unavailable")

    monkeypatch.setattr(httpx, "post", unavailable)
    with ResearchRuntime(replace(settings, openai_key="test-key")) as runtime:
        result = runtime.turn("ev", EV)
    assert result["error"] is None
    assert len(result["warnings"]) == 1
    assert "rules mode" in result["warnings"][0]
    assert result["sources"]


def test_openai_success_keeps_verified_citations(settings, monkeypatch):
    requests = []

    def model(url, **kwargs):
        import json
        payload = json.loads(kwargs["json"]["messages"][1]["content"])
        requests.append(payload)
        response = (
            {"orderings": [list(reversed(range(len(group["findings"])))) for group in payload["groups"]]}
            if "groups" in payload else {"queries": ["electric vehicles reduced emissions"]}
        )
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "choices": [{"message": {"content": json.dumps(response)}}],
        })

    monkeypatch.setattr(httpx, "post", model)
    with ResearchRuntime(replace(settings, openai_key="test-key")) as runtime:
        result = runtime.turn("ev", EV)
    assert result["error"] is None and not result["warnings"]
    assert len(requests) == 2
    for quote in requests[1]["groups"][0]["findings"]:
        assert quote in result["answer"]


def test_comparison_has_distinct_cited_benefit_and_cost_evidence(settings):
    question = "Research the impact of cybersecurity on businesses and compare it with its costs"
    with ResearchRuntime(settings) as runtime:
        result = runtime.turn("business", question)
    assert result["error"] is None
    benefits, costs = result["answer"].split("### Costs and limitations")
    assert "### Benefits and impact" in benefits and "restore" in benefits
    assert "staff time" in costs or "recovery work" in costs
    assert re.search(r"\[\d+\]", costs)


def test_a_retrieval_retry_can_recover_with_a_new_query(settings):
    registry = build_registry(settings)
    original = registry["web_search"]
    queries = []

    def stale_first_call(query):
        queries.append(query)
        return [] if len(queries) == 1 else original(query)

    registry.update(web_search=stale_first_call, document_retrieval=lambda _: [])
    with ResearchRuntime(settings, registry) as runtime:
        result = runtime.turn("retry", EV)
    assert result["error"] is None
    assert len(set(queries)) == 2
    assert [entry["sufficient"] for entry in result["trace"] if entry["node"] == "evaluator"] == [False, True]
