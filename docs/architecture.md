# Architecture

FastAPI provides JSON chat and Server-Sent Events over HTTP. Both entry points invoke the same compiled LangGraph. The browser consumes activity events and final Markdown, and can read stored conversations independently of the stream.

~~~mermaid
flowchart TD
    Start([New turn]) --> P[Planner]
    P -->|Invalid or context missing| H[Error Handler]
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
| Planner | Validates input, appends a human message, resets turn-local fields, and sets intent, topic, plan, tool names, and search queries. Generic follow-ups use the checkpointed topic and test whether saved passages cover the requested perspective. |
| Researcher | Dispatches all calls through the registry. Records parameters, hit count, result origin and elapsed time. Preserves retrieved evidence across attempts, switches search phrases on retry, and reports complete failure if no evidence is available. |
| Evaluator | Checks both minimum relevance and coverage. A trade-off query needs separate benefit and risk evidence. Cross-topic comparison needs relevant evidence for each recognized subject. |
| Responder | Quotes ranked evidence sentences and allocates citation numbers during formatting. Optional OpenAI ranking operates on candidate indices, keeping evidence text and citation construction in Python. |
| Error handler | Emits a friendly structured error message and adds it to the thread’s history. |

ResearchState uses a TypedDict. Only messages uses add_messages because each turn adds a human and assistant message. State fields for the active turn are replaced explicitly. A short-lived stream writer emits node start/end and tool events while the graph runs. The responder or error handler stores terminal trace and citations in the assistant message metadata so old answers retain their own activity and source context.

The retry bound allows three researcher attempts including the initial attempt. A separate LangGraph recursion limit of 14 provides a second guard. SqliteSaver uses per-thread configuration and exit durability, so a completed turn writes the full state once. API mutations sharing one thread are serialized within a server process. The database also holds a small table for session titles and timestamps. History itself comes from the graph checkpoint.
