# Research Desk design write-up

## A. Architecture

~~~mermaid
flowchart LR
    UI[Browser or CLI] --> API[FastAPI or CLI runtime]
    API --> G[LangGraph]
    G --> P[Planner]
    P --> W[Researcher]
    W --> E[Evaluator]
    E --> R[Responder]
    E -->|Revised query| W
    G --> SQLite[(SqliteSaver)]
    W --> Tools[Search, document retrieval, summarizer]
~~~

[Full graph and conditional branches](architecture.md)

## B. Design decisions and trade-offs

**Workflow.** Intent resolution, retrieval and evidence evaluation have distinct failure modes. Separate nodes make the decisions visible to a reviewer and allow conditional edges to skip redundant retrieval on follow-ups or repeat research with a different query. An explicit terminal error node keeps validation and exhausted retries visible in the conversation. The graph has both a researcher attempt limit and a recursion limit.

**Tools and grounding.** A registry injects all tool dependencies, which lets the same graph run against the offline corpus, live web search, or a deliberately failing test tool. The document reader searches paragraphs using weighted keyword overlap and topic aliases, and retains the original file and line range. Offline web entries paraphrase named public publications. The note tool deduplicates results. The responder uses evidence sentences directly and creates citation numbers after selecting them. This preserves traceability at the cost of some fluency and nuanced synthesis.

**State and persistence.** The state distinguishes current topic, current plan, retrieved evidence, and conversational messages. The message reducer accumulates turns, and each assistant message records its own citation set and trace. SqliteSaver provides thread recovery after service restart without a separate database service. Exit durability avoids storing an entire growing conversation after every node transition. A process-local lock serializes operations on the same thread. SQLite and this lock model suit a local, single-worker demo.

**Provider behavior.** Keyless operation makes the demo reproducible. OpenAI can suggest a search rewrite and rank candidate findings, and Tavily can supply current web excerpts. Structured model output is validated. Any arbitrary prose supplied by the model is outside the answer path. After a provider failure the browser can still show a rules-based answer or a friendly lack-of-evidence message.

## C. Future work

- Add hybrid lexical and embedding retrieval, with corpus-specific evaluation for paraphrases and mixed-language queries.
- Measure relevance, source diversity, and support for comparison claims against a curated benchmark.
- Add authentication, per-user ownership and history pagination before a shared deployment.
- Support streaming cancellation with explicit checkpoint rollback, and improve local corpus browsing with clickable line references.

## D. A challenge encountered during implementation

The first electric-vehicle follow-up retrieved suitable material, but its disadvantages list included “reduce scheduled maintenance costs.” The note selector had treated any appearance of “costs” or “risk” as evidence of a disadvantage. The cybersecurity cost comparison showed the same issue.

I changed the selector to require a specific cost or risk signal after discounting phrases about reducing or addressing the issue. I also lowered the priority of stand-alone sentences that depend on a preceding pronoun and filtered near-duplicate findings. The restart test now asks the disadvantages question on a new runtime, verifies the electric-vehicle topic and the direct Planner-to-Responder route, and checks that the response includes a purchase-price drawback and a charging constraint.
