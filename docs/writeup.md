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

**Workflow.** Intent resolution, retrieval and evidence evaluation have distinct failure modes. Separate nodes make the decisions visible to a reviewer and allow conditional edges to reuse evidence, request clarification, or retry with a revised query. The graph has both a researcher attempt limit and a recursion limit.

**Tools and grounding.** A registry injects all tool dependencies, which lets the same graph run against the offline corpus, live web search, or a deliberately failing test tool. The document reader searches paragraphs using weighted keyword overlap and topic aliases, and retains the original file and line range. Offline web entries paraphrase named public publications. The note tool deduplicates results. The responder uses evidence sentences directly and creates citation numbers after selecting them. This preserves traceability at the cost of some fluency and nuanced synthesis.

**State and persistence.** Each turn has a proposed research topic. Only a grounded response updates the saved successful topic and evidence pool. This gives later follow-ups a reliable reference after a failed query. Each message records its own citations and trace. SqliteSaver provides thread recovery after restart. Exit durability avoids storing an entire growing conversation after every node transition. A process-local lock serializes operations on the same thread, which suits a local, single-worker demo.

**Provider behavior.** Keyless operation makes the demo reproducible. OpenAI can suggest a search rewrite and rank candidate findings, and Tavily can supply current web excerpts. Structured model output is validated. Any arbitrary prose supplied by the model is outside the answer path. After a provider failure the browser can still show a rules-based answer or a friendly lack-of-evidence message.

## C. Future work

- Add hybrid lexical and embedding retrieval, with corpus-specific evaluation for paraphrases and mixed-language queries.
- Measure relevance, source diversity, and support for comparison claims against a curated benchmark.
- Add authentication, per-user ownership and history pagination before a shared deployment.
- Support streaming cancellation with explicit checkpoint rollback, and improve local corpus browsing with clickable line references.

## D. A challenge encountered during implementation

In manual testing, a follow-up about children’s thinking returned general classroom benefits. Several unrelated questions without evidence then overwrote the education topic, so the same follow-up later lost its reference. A separate test about cybersecurity costs at TAR UMT returned general business costs without evidence about that institution.

I separated the proposed topic from the last successful answer and made evaluation and citation selection share a question-scope check. This lets a broad similarity match help retrieve passages while the evaluator still checks the requested population, outcome, or institution. I added a verified high-school math study for independent learning and kept its conclusions within the study’s measured outcome. The regression suite reproduces the manual sequence and checks topic recovery, citation accuracy, and explicit clarification when a reference is unclear.
