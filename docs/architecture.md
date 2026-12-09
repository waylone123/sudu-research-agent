# Architecture

FastAPI provides JSON chat and Server-Sent Events over HTTP. Both entry points invoke the same compiled LangGraph. The browser consumes activity events and final Markdown, and can read stored conversations independently of the stream.

~~~mermaid
flowchart TD
    Start([New turn]) --> P[Planner]
    P -->|Invalid input or clarification needed| H[Error Handler]
    P -->|Acknowledgment or capability question| R[Responder]
    P -->|Follow-up with enough existing evidence| R[Responder]
    P -->|New research or evidence needed| W[Researcher]
    W -->|Tool success or usable evidence| E[Evaluator]
    W -->|Tools failed and retries remain| W
    W -->|Tools failed and retries exhausted| H
    E -->|Relevant evidence covers the requested perspectives| R
    E -->|Insufficient evidence and retries remain| W
    E -->|Insufficient evidence and retries exhausted| H
    R --> End([Return answer and citations])
    H --> End
    W -.-> T[Tool registry]
    T -.-> S[Web search]
    T -.-> D[Document retrieval]
    T -.-> N[Summarizer]
    End -.-> C[(SQLite checkpoint per thread)]
~~~

## Data flow

| Stage | State and behavior |
|---|---|
| Planner | Validates input, appends a human message, resets turn-local fields, and sets intent, proposed topic, question scope, and search queries. A broad follow-up can reuse the successful evidence pool. An unclear referent prompts clarification. |
| Researcher | Dispatches tools through the registry. Records parameters, hit count, result origin and elapsed time. Merges results across attempts and changes query phrasing while preserving the question's scope. |
| Evaluator | Checks minimum relevance and question coverage. Specific questions need supporting evidence sentences that address the requested concepts. Trade-offs need benefit and risk evidence, and cross-topic comparisons need support for each subject. |
| Responder | Uses the same evidence selection as Evaluator, quotes passages and allocates citations. It advances the successful topic and evidence pool after a grounded research answer. Optional OpenAI ranking operates on candidate indices. |
| Error handler | Records clarification, insufficient evidence, validation, or tool errors in the thread history. The successful topic and evidence remain available. |

ResearchState uses a TypedDict. Only messages uses add_messages because each turn adds a human and assistant message. State fields for the active turn are replaced explicitly. A short-lived stream writer emits node start/end and tool events while the graph runs. The responder or error handler stores terminal trace and citations in the assistant message metadata so old answers retain their own activity and source context.

The proposed research_topic can change on any turn. The current_topic and saved memory represent the latest grounded research answer. On older checkpoints, history recovers the latest cited successful answer and retrieves fresh sources if an unsuccessful turn overwrote the old evidence pool.

The retry bound allows three researcher attempts including the initial attempt. A separate LangGraph recursion limit of 14 provides a second guard. SqliteSaver uses per-thread configuration and exit durability, so a completed turn writes the full state once. API mutations sharing one thread are serialized within a server process. The database also holds a small table for session titles and timestamps. History itself comes from the graph checkpoint.
