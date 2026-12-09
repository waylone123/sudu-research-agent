# Research Desk

Research Desk is a source-grounded research assistant for the SuDu AI internship pre-task. Ask a question, follow the LangGraph workflow in the browser, and open each finding’s citation. The bundled web summaries and documents support a complete demo with no API keys.

## Run locally

Use Python 3.10 or newer. The pinned installation and test suite were verified on Linux with Python 3.10.

~~~sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app
~~~

On Windows PowerShell, activate the environment with .venv\Scripts\Activate.ps1. Open [http://localhost:8000](http://localhost:8000) in a browser. Uvicorn starts one worker by default.

### Optional provider settings

Copy .env.example to .env. Restart the server after editing it.

| Setting | Behavior |
|---|---|
| OPENAI_API_KEY | Enables OpenAI search-phrase suggestions and evidence ordering. An unavailable provider or malformed model output falls back to deterministic rules. |
| OPENAI_MODEL | Defaults to gpt-4o-mini. Use a Chat Completions model that supports JSON object mode. |
| TAVILY_API_KEY | Enables Tavily web search. Missing credentials, empty results, and provider errors fall back to bundled web summaries. |
| RESEARCH_STATE_DB | Changes the SQLite location. Defaults to data/state.db. Leave this path unchanged across restarts to recover sessions. |
| RESEARCH_DOCS_DIR and RESEARCH_MOCK_FILE | Override the document directory and mock database for a custom corpus. Relative overrides resolve from the process’s working directory. |

The badge in the upper right shows the configured rules or LLM mode. Chat warnings identify model fallback. The source cards and tool details identify offline, Tavily, and document evidence.

## Demo

1. Click **Electric vehicles** or ask “What are the benefits of electric vehicles?”
2. Ask “What are their disadvantages?” in the same session. Planner resolves “their” to electric vehicles and reuses relevant evidence when it already has enough.
3. Try “Research the impact of cybersecurity on businesses and compare it with its costs” for a query with two research angles. Expand the tool entries in **Agent Activity** to see parameters and hit counts.
4. Refresh to restore the current session from localStorage and SQLite. Use the session’s menu to rename or delete it, or use the header’s export button to download Markdown.

An abbreviated exchange in rules mode:

> **You** — What are the benefits of electric vehicles?  
> **Research Desk** — Battery electric vehicles have no tailpipe emissions, which can reduce local exhaust pollution. [1]
>
> **You** — What are their disadvantages?  
> **Research Desk** — An electric vehicle’s purchase price can be higher than that of a comparable combustion vehicle, even when operating costs are lower. [1]

The first [1] links to the U.S. Department of Energy entry. The follow-up numbers its own sources, starting with the IEA’s Global EV Outlook 2024.

The corpus covers AI in education, renewable energy, cybersecurity, electric vehicles, remote work, blockchain, climate change, and healthcare AI. Each offline web result is an editorial paraphrase associated with a linked publication. Local research notes are original explanatory documents with line references. Citations show what the agent actually retrieved. Scores are retrieval heuristics on a 0–1 scale.

## How it works

FastAPI sends a question and thread ID into a compiled Python LangGraph. Planner classifies the turn and builds a search plan. Researcher runs the registered web search, document retrieval and summarizer tools. Evaluator checks relevance and requested perspectives, allowing at most two retries. Responder selects verbatim evidence sentences and numbers their sources. Error handler saves readable validation and retrieval errors. Both chat endpoints use the same graph and SQLite checkpointer. [Architecture and branch diagram](docs/architecture.md)

The UI is a native HTML, CSS and JavaScript client with a responsive activity panel, citation navigation, light and dark themes, session management, copy and export. The Stop button ends live viewing. The server completes and saves the turn so it can be recovered by reopening the session.

## API

| Method and route | Request or response |
|---|---|
| POST /api/chat | JSON thread_id and message. Returns answer, sources, topic, trace, warnings and error. |
| POST /api/chat/stream | Same body. SSE events include node_start, tool_call, node_end, token and done. |
| GET /api/history/{thread_id} | Returns conversation messages and their per-answer citations and trace. |
| GET /api/threads | Lists session titles, topics and timestamps. |
| PATCH /api/threads/{thread_id} | Renames a session using a JSON title of up to 100 characters. |
| DELETE /api/threads/{thread_id} | Deletes the session and its LangGraph checkpoints. |
| GET /api/graph | Returns Mermaid text generated from the compiled graph. |
| GET /api/health | Reports readiness and configured providers. |

Thread IDs use 1–64 ASCII letters, digits, dashes, or underscores and begin with a letter or digit. Messages are limited to 2,000 characters. Workflow errors use an error object with code and message in the normal response or SSE done event. Invalid request bodies return HTTP 422 using the same error shape. Swagger UI is available at /docs.

## Test and verify

~~~sh
python -m pytest -q
python -m app.cli --thread-id ev-demo "What are the benefits of electric vehicles?"
python -m app.cli --thread-id ev-demo "What are their disadvantages?"
curl -s http://localhost:8000/api/health
curl -sN http://localhost:8000/api/chat/stream \
  -H 'Content-Type: application/json' \
  -d '{"thread_id":"curl-demo","message":"What are the benefits of renewable energy?"}'
~~~

Pytest covers every conditional branch, source grounding, persistence, tool exceptions, model fallback, API validation and SSE. Provider tests simulate provider responses and failures. [Demo script](docs/demo_script.md)

## Repository layout

~~~text
app/
  main.py        FastAPI, session routes and SSE
  graph.py       LangGraph routing and streaming instrumentation
  state.py       Typed state and message reducer
  runtime.py     SQLite checkpoint and session lifecycle
  nodes/         Planner, researcher, evaluator, responder and error handler
  tools/         Registry, web search, document retrieval and summarizer
  static/        Browser client and locally bundled Inter font
data/
  docs/          Eight English research notes
  mock_web.json  Sixteen offline web summaries
docs/            Architecture, write-up and demo script
tests/           Workflow, tool and API tests
~~~

## Common questions

- **Can I demo without a key?** Yes. Leave both provider keys empty to use the bundled corpus and deterministic workflow.
- **What if there is no evidence?** Use a more specific phrase, try an example topic, or add UTF-8 .md or .txt documents to data/docs. The agent reads the directory on each retrieval. A configured Tavily key extends web coverage.
- **Where is my history?** The browser remembers the selected thread ID. SQLite stores messages, citations, topic and activity. Use the same database after restarting. The database and .env are excluded from Git.
- **Who can access sessions?** This is a single-user local demo. Anyone with access to the app can enumerate its sessions. Running it as a shared service would require authentication and per-user ownership.
- **How much can it generalize?** The rules and offline search are English-first and keyword-based. The finite corpus works best for its eight topics. Evidence ordering and access to web results improve with providers configured, within the limits of retrieved excerpts.
