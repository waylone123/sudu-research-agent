"""Exercise the real graph and bundled tools through the reported conversations."""
from dataclasses import replace
import json
import re

import httpx
from langchain_core.messages import AIMessage, HumanMessage
import pytest

from app.runtime import ResearchRuntime

EDUCATION = "What are the risks of AI in education?"
CHILDREN = "Will this affect how children thinking?"
BUSINESS = "Research the impact of cybersecurity on businesses and compare it with its costs."
CITATION = re.compile(r"^- (.+) \[(\d+)\]$", re.M)


def test_reported_sequence_keeps_successful_topic_and_retrieves_specific_evidence(settings):
    with ResearchRuntime(settings) as runtime:
        initial = runtime.turn("demo", EDUCATION)
        assert initial["error"] is None
        assert all(source["origin"] in {"mock_web", "local_document"} for source in initial["sources"])

        first = runtime.turn("demo", CHILDREN)
        assert first["topic"] == "AI in education"
        assert "critical thinking" in first["answer"] and "solving problems independently" in first["answer"]
        assert first["error"] is None
        assert "researcher" in [node["node"] for node in first["trace"]]
        original_memory = runtime.graph.get_state(runtime.config("demo")).values["memory"]

        for question in (
            "Chicken burger",
            "Learn how to make chicken burger",
            "Learn how to make chicken burger with AI",
        ):
            failed = runtime.turn("demo", question)
            assert failed["topic"] == "AI in education"
            assert failed["error"]["code"] == "no_results"
            assert failed["sources"] == []
            assert "offline library" in failed["answer"]
            state = runtime.graph.get_state(runtime.config("demo")).values
            assert state["memory"] == original_memory
            assert state["retry_count"] == 3

        broad = runtime.turn("demo", "Learn how to make AI")
        assert broad["error"]["code"] == "clarification_needed"
        assert "What kind of AI system" in broad["answer"]
        assert runtime.graph.get_state(runtime.config("demo")).values["retry_count"] == 0

        for question in ("Advantage of using AI", "Advantage"):
            benefits = runtime.turn("demo", question)
            assert benefits["topic"] == "AI in education" and benefits["error"] is None
            assert CITATION.search(benefits["answer"])
            assert "reduce opportunities" not in benefits["answer"]
            assert "fewer opportunities" not in benefits["answer"]

        events = []
        recovered = runtime.turn("demo", CHILDREN, events.append)
        state = runtime.graph.get_state(runtime.config("demo")).values
        assert recovered["error"] is None and recovered["topic"] == "AI in education"
        assert state["retry_count"] == 1 and not state["last_research_failed"]
        actual_tools = {
            event["tool"]: event["hits"] for event in events
            if event["type"] == "tool_call" and event["status"] == "completed"
        }
        assert all(actual_tools[name] > 0 for name in ("web_search", "document_retrieval", "summarizer"))
        assert len(runtime.history("demo")["messages"]) == 18
        assert any(source["url"] == "https://pmc.ncbi.nlm.nih.gov/articles/PMC12232635/" for source in recovered["sources"])
        findings = CITATION.findall(recovered["answer"])
        assert findings
        for finding, number in findings:
            citation = recovered["sources"][int(number) - 1]
            assert any(
                source["url"] == citation["url"] and source["reference"] == citation["reference"]
                and finding in source["content"] for source in state["retrieved_sources"]
            )


@pytest.mark.parametrize("question", [
    "Does AI in education change children's eyesight?",
    "What are the costs of intellectual property litigation when using AI in education?",
    "How does AI in education affect critical thinking in preschoolers?",
])
def test_related_topic_with_missing_detail_has_no_generic_citations(settings, question):
    with ResearchRuntime(settings) as runtime:
        assert runtime.turn("unknown-detail", EDUCATION)["error"] is None
        result = runtime.turn("unknown-detail", question)
        assert result["error"]["code"] == "no_results"
        assert result["sources"] == [] and result["topic"] == "AI in education"
        assert "don’t establish that detail" in result["answer"]


@pytest.mark.parametrize("question,expected", [
    ("What are the risks of AI in schools for kids' critical thinking?", "performed worse"),
    ("How can AI in education improve children's reasoning?", "practice critical thinking"),
])
def test_similar_questions_keep_the_requested_angle(settings, question, expected):
    with ResearchRuntime(settings) as runtime:
        result = runtime.turn("angle", question)
        assert result["error"] is None and expected in result["answer"]
        assert result["sources"]


def test_pasted_cybersecurity_transcript(settings):
    with ResearchRuntime(settings) as runtime:
        assert runtime.turn("pasted", BUSINESS)["error"] is None
        vague = runtime.turn("pasted", "how to make this happen")
        assert vague["error"]["code"] == "clarification_needed"
        assert "Name the outcome" in vague["answer"]
        acknowledgment = runtime.turn("pasted", "isee")
        assert acknowledgment["error"] is None and not acknowledgment["sources"]
        important = runtime.turn("pasted", "why cybersecurity important")
        assert important["error"] is None and "restore important systems" in important["answer"]
        for text in (
            "how to use this to make a chicken burger",
            "tarumt computer science cybersecurity",
            "Research the impact of cybersecurity on TAR UMT and compare it with its costs.",
        ):
            answer = runtime.turn("pasted", text)
            assert answer["error"]["code"] == "no_results" and answer["sources"] == []
            assert answer["topic"] == "cybersecurity"
        typo = runtime.turn("pasted", "cyber securuty and hacker")
        assert typo["error"] is None and "account compromise" in typo["answer"]
        language = runtime.turn("pasted", "华语可以吗")
        assert language["error"] is None and "离线检索主要支持英文" in language["answer"]
        assert runtime.history("pasted")["topic"] == "cybersecurity"


@pytest.mark.parametrize("question", ["Advantage", "What are their drawbacks?", "Advantage of using AI"])
def test_ambiguous_without_reliable_referent_asks_instead_of_searching(settings, question):
    with ResearchRuntime(settings) as runtime:
        result = runtime.turn("new", question)
        assert result["error"]["code"] == "clarification_needed"
        assert result["topic"] == "" and result["sources"] == []
        assert [node["node"] for node in result["trace"]] == ["planner", "error_handler"]


def test_mixed_topic_followup_prompts_for_disambiguation(settings):
    with ResearchRuntime(settings) as runtime:
        comparison = runtime.turn("compare", "Compare AI in education and healthcare AI")
        assert comparison["error"] is None
        follow_up = runtime.turn("compare", "Advantage")
        assert follow_up["error"]["code"] == "clarification_needed"
        assert "AI in education or healthcare AI" in follow_up["answer"]


def test_followup_tracks_successful_switch_and_survives_restart(settings):
    with ResearchRuntime(settings) as runtime:
        assert runtime.turn("switch", EDUCATION)["error"] is None
        assert runtime.turn("switch", "Chicken burger")["error"]["code"] == "no_results"
        ev = runtime.turn("switch", "What are the benefits of electric vehicles?")
        assert ev["error"] is None and ev["topic"] == "electric vehicles"
        assert ev["trace"][1]["attempt"] == 1
        assert runtime.turn("switch", "Learn how to make chicken burger")["error"]["code"] == "no_results"
    with ResearchRuntime(settings) as runtime:
        assert runtime.history("switch")["topic"] == "electric vehicles"
        assert len(runtime.history("switch")["messages"]) == 8
        ev_risks = runtime.turn("switch", "What about their disadvantages?")
        assert ev_risks["error"] is None and ev_risks["topic"] == "electric vehicles"
        assert "purchase price" in ev_risks["answer"]
        back = runtime.turn("switch", "What are the risks of AI tools in schools?")
        assert back["error"] is None and back["topic"] == "AI in education"
        assert runtime.turn("switch", CHILDREN)["error"] is None


def test_old_checkpoint_with_overwritten_topic_recovers_from_successful_history(settings):
    with ResearchRuntime(settings) as runtime:
        config = runtime.config("legacy")
        runtime.graph.update_state(config, {
            "current_topic": "Chicken burger",
            "retrieved_sources": [],
            "messages": [
                HumanMessage(content=EDUCATION),
                AIMessage(content="Archived cited answer", additional_kwargs={
                    "topic": "AI in education", "error": None, "sources": [{"title": "Archived source"}],
                }),
                HumanMessage(content="Chicken burger"),
                AIMessage(content="Archived error", additional_kwargs={
                    "topic": "Chicken burger", "error": {"code": "no_results"}, "sources": [],
                }),
            ],
        }, as_node="error_handler")
    with ResearchRuntime(settings) as runtime:
        assert runtime.history("legacy")["topic"] == "AI in education"
        recovered = runtime.turn("legacy", CHILDREN)
        assert recovered["error"] is None and recovered["topic"] == "AI in education"
        assert "solving problems independently" in recovered["answer"]
        assert len(runtime.history("legacy")["messages"]) == 6


def test_recover_immediately_after_tool_failure(settings):
    from app.tools.registry import build_registry

    registry = build_registry(settings)
    originals = dict(registry)

    def unavailable(_):
        raise RuntimeError("temporary provider failure")

    with ResearchRuntime(settings, registry) as runtime:
        assert runtime.turn("tool-outage", EDUCATION)["error"] is None
        registry.update(web_search=unavailable, document_retrieval=unavailable)
        failed = runtime.turn("tool-outage", "How does renewable energy affect electricity grids?")
        assert failed["error"]["code"] == "tool_failure"
        assert failed["topic"] == "AI in education"
        registry.update(originals)
        recovered = runtime.turn("tool-outage", CHILDREN)
        assert recovered["error"] is None and recovered["topic"] == "AI in education"
        assert next(step for step in recovered["trace"] if step["node"] == "researcher")["attempt"] == 1


def test_openai_receives_successful_context_and_rewrites_informal_followup(settings, monkeypatch):
    planner_calls = []

    def provider(url, **kwargs):
        assert url == "https://api.openai.com/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer test-key"
        request = kwargs["json"]
        assert request["response_format"] == {"type": "json_object"}
        payload = json.loads(request["messages"][1]["content"])
        if "groups" in payload:
            result = {"orderings": [list(range(len(group["findings"]))) for group in payload["groups"]]}
        else:
            planner_calls.append(payload)
            result = {"queries": ["AI tutoring child critical thinking independent learning"]}
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "choices": [{"message": {"content": json.dumps(result)}}],
        })

    monkeypatch.setattr(httpx, "post", provider)
    with ResearchRuntime(replace(settings, openai_key="test-key")) as runtime:
        assert runtime.turn("llm", EDUCATION)["error"] is None
        assert runtime.turn("llm", "Chicken burger")["error"]["code"] == "no_results"
        followup = runtime.turn("llm", CHILDREN)
        assert followup["error"] is None and not followup["warnings"]
        assert planner_calls[-1]["previous_question"] == EDUCATION
        assert planner_calls[-1]["topic"] == "AI in education"
        calls = [tool["params"].get("query", "") for node in followup["trace"] for tool in node["tools"]]
        assert any("critical thinking" in query for query in calls)
        unsupported = runtime.turn("llm", "Does AI in education change children's eyesight?")
        assert unsupported["error"]["code"] == "no_results" and not unsupported["sources"]


def test_tavily_can_ground_an_answer_outside_the_offline_corpus(settings, monkeypatch):
    question = "How does wildfire smoke affect asthma?"
    url = "https://www.epa.gov/wildfire-smoke-course"
    sentence = "Wildfire smoke can aggravate asthma and increase respiratory symptoms."

    def search(endpoint, **kwargs):
        assert endpoint == "https://api.tavily.com/search"
        assert kwargs["headers"]["Authorization"] == "Bearer test-key"
        assert "wildfire" in kwargs["json"]["query"]
        return httpx.Response(200, request=httpx.Request("POST", endpoint), json={"results": [
            {"title": "Malformed result", "content": "Unusable record", "url": None},
            {"title": "Wildfire smoke and health", "url": url, "content": sentence, "score": 0.86},
        ]})

    with ResearchRuntime(settings) as runtime:
        assert runtime.turn("offline", question)["error"]["code"] == "no_results"
    monkeypatch.setattr(httpx, "post", search)
    with ResearchRuntime(replace(settings, tavily_key="test-key")) as runtime:
        result = runtime.turn("live", question)
        assert result["error"] is None
        assert f"{sentence} [1]" in result["answer"]
        assert [(item["origin"], item["url"]) for item in result["sources"]] == [("tavily", url)]


@pytest.mark.parametrize("question,title,passage", [
    (
        "How do I make a chicken burger?",
        "Chicken burgers",
        "Shape the seasoned ground chicken into evenly sized patties. "
        "Cook each burger until it reaches a safe internal temperature.",
    ),
    (
        "How does wildfire smoke affect asthma?",
        "Wildfire smoke and health",
        "Wildfire smoke contains fine particles that can reach deep into the lungs. "
        "These particles can trigger asthma symptoms and make breathing more difficult.",
    ),
])
def test_tavily_cites_contiguous_context_for_questions_outside_corpus(settings, monkeypatch, question, title, passage):
    url = "https://example.org/research-source"

    def search(endpoint, **_):
        return httpx.Response(200, request=httpx.Request("POST", endpoint), json={"results": [
            {"title": title, "url": url, "content": passage, "score": 0.86},
        ]})

    monkeypatch.setattr(httpx, "post", search)
    with ResearchRuntime(replace(settings, tavily_key="test-key")) as runtime:
        result = runtime.turn("live-context", question)
    assert result["error"] is None and not result["warnings"]
    assert f"{passage} [1]" in result["answer"]
    assert [(item["origin"], item["url"]) for item in result["sources"]] == [("tavily", url)]


def test_tavily_fallback_explains_missing_online_evidence(settings, monkeypatch):
    def rejected(endpoint, **_):
        return httpx.Response(401, request=httpx.Request("POST", endpoint), text="raw provider error")

    monkeypatch.setattr(httpx, "post", rejected)
    with ResearchRuntime(replace(settings, tavily_key="test-key")) as runtime:
        result = runtime.turn("fallback", "How do I make a chicken burger?")
    assert result["error"]["code"] == "no_results"
    assert len(result["warnings"]) == 1 and "offline collection" in result["warnings"][0]
    assert "raw provider error" not in str(result)
