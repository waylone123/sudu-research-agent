# Research Desk

Research Desk is a source-grounded research assistant for the SuDu AI internship pre-task. Ask a question, follow the LangGraph workflow in the browser, and open each finding’s citation. The bundled web summaries and documents support a complete demo with no API keys.

### Quick Start (Windows)

1. Install Python 3.10 or newer.
2. On GitHub, click **Code → Download ZIP**, then extract the entire ZIP.
3. Double-click **[start.bat](start.bat)** in the extracted folder. It installs the dependencies, starts Research Desk, and opens the app in your browser.

The first setup needs internet access to install dependencies. You can try the app in offline mode without an API key.

## Run locally

Install Python 3.10 or newer. For a review, use Python 3.10 or 3.12. Clean installs and the automated suite were tested on Linux x86-64 with Python **3.10.22** and **3.12.14**. On GitHub, select **Code → Download ZIP** and extract the entire archive, or clone the repository. The first dependency install needs access to PyPI. The app can then answer from its bundled sources in **Rules mode** without API keys.

### Windows

1. Install Python from [python.org](https://www.python.org/downloads/windows/). In the installer, make Python available on PATH or install the Python launcher.
2. Open the extracted folder containing README.md and double-click **start.bat**. It detects a compatible Python via `python` or `py`, creates or reuses `.venv`, and installs the pinned dependencies.
3. The script opens [http://127.0.0.1:8000](http://127.0.0.1:8000) in your default browser once FastAPI is listening. Keep the command window open while using the app. Press **Ctrl+C** to stop it.

For a manual start in PowerShell from the project folder, use these commands. On systems with only the Python launcher, replace `python` in the first command with `py -3`.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.launcher
~~~

### macOS and Linux

Open a terminal in the extracted project folder and run the following. If needed, use `python3.12` in the first command to select a compatible interpreter. On Debian or Ubuntu, install the matching python3-venv package if Python reports that venv is unavailable.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.launcher
~~~

The launcher opens [http://127.0.0.1:8000](http://127.0.0.1:8000) after startup. If the browser does not open automatically, use the URL printed in your terminal. Keep the terminal open during the demo and press **Ctrl+C** to stop.

**Troubleshooting**

- If Python is unavailable in the terminal, check `python --version`, `py -3 --version` on Windows, or `python3 --version` on macOS and Linux.
- If an old `.venv` was copied from another machine or uses the wrong interpreter, rename it and rerun setup to build a new one.
- If port 8000 is occupied, add `--port 8010` to the manual launcher command to open a different port.
- For a server-only start, run `python -m uvicorn app.main:app` with the project's virtual-environment Python.

### Optional provider settings

Copy .env.example to .env. Restart the server after editing it.

| Setting | Behavior |
|---|---|
| GEMINI_API_KEY | Enables Gemini for search phrase suggestions and evidence ordering. When set, Gemini takes precedence over OpenAI. API errors or unusable responses fall back to rules. |
| GEMINI_MODEL | Defaults to gemini-3.1-flash-lite. Choose an available Gemini text model that supports JSON output. |
| OPENAI_API_KEY | Enables OpenAI search-phrase suggestions with successful follow-up context, plus evidence ordering. An unavailable provider or malformed model output falls back to deterministic rules. |
| OPENAI_MODEL | Defaults to gpt-4o-mini. Use a Chat Completions model that supports JSON object mode. |
| TAVILY_API_KEY | Enables Tavily web search. Missing credentials, empty results, and provider errors fall back to bundled web summaries. |
| RESEARCH_STATE_DB | Changes the SQLite location. Defaults to data/state.db. Leave this path unchanged across restarts to recover sessions. |
| RESEARCH_DOCS_DIR and RESEARCH_MOCK_FILE | Override the document directory and mock database for a custom corpus. Relative overrides resolve from the process’s working directory. |

The badge in the upper right shows the configured rules or LLM mode. Chat warnings identify model fallback. The source cards and tool details identify offline, Tavily, and document evidence. Keep keys in the server environment or the ignored .env file.

Rules mode can use live Tavily search. Look for a Tavily source card or a Tavily entry in the web_search tool results to confirm live results arrived. The health endpoint reports the configured provider. A turn warns when configured live search falls back to the offline collection.

To use Gemini, create a key in Google AI Studio, set GEMINI_API_KEY in your local .env, and restart the app. The LLM mode badge indicates that a model key is configured. Check your project's free-tier eligibility and quota before running the demo. Tavily can be configured separately for live web search. [Google AI Studio API keys](https://aistudio.google.com/api-keys) · [Gemini pricing and free tiers](https://ai.google.dev/gemini-api/docs/pricing)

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

For a follow-up that needs fresh evidence, ask “What are the risks of AI in education?” followed by “Will this affect how children thinking?” The agent retrieves evidence on critical thinking and independent learning. A high-school math study supports the finding about unaided performance. Its results are limited to the measured math performance. Ask an unrelated question such as “Chicken burger” and then repeat the follow-up to see the agent recover the last successful research topic. [High-school math study](https://pmc.ncbi.nlm.nih.gov/articles/PMC12232635/)

The corpus covers AI in education, renewable energy, cybersecurity, electric vehicles, remote work, blockchain, climate change, and healthcare AI. Each offline web result is an editorial paraphrase associated with a linked publication. Local research notes are original explanatory documents with line references. Citations show what the agent actually retrieved. Scores are retrieval heuristics on a 0–1 scale.

## How it works

FastAPI sends a question and thread ID into a compiled Python LangGraph. Planner distinguishes the proposed research topic from the last successful topic. It resets turn-local fields, resolves informal follow-ups, and asks for clarification when a reference has no clear subject. Researcher runs the registered web search, document retrieval and summarizer tools. Evaluator and Responder use the same evidence checks, including requested details and comparison angles. Responder cites evidence sentences and updates the successful topic only after it can answer. Error handler records explanations for validation, clarification, insufficient evidence, and tool failures. Both chat endpoints use the same graph and SQLite checkpointer. [Architecture and branch diagram](docs/architecture.md)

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

- **clarification_needed** asks the user to identify the subject or detail before research.
- **no_results** means the available sources lacked evidence for the question after bounded retrieval.
- **tool_failure** means the research tools failed to complete a usable retrieval.

The topic field identifies the last successful research topic. A failed turn can display its attempted subject in the trace while keeping the successful topic for the next turn.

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

Pytest covers conditional branches, the reported follow-up sequences, existing checkpoints, citation grounding, persistence, tool exceptions, provider fallback, API validation and SSE. The default suite uses the actual bundled tools and simulates provider responses. With credentials configured, run the opt-in smoke tests to call Gemini, OpenAI, and Tavily directly. Each provider test skips when its key is absent.

~~~sh
RESEARCH_LIVE_TESTS=1 python -m pytest -q -rs tests/test_live_providers.py
~~~

[Demo script](docs/demo_script.md)

## Repository layout

~~~text
app/
  main.py        FastAPI, session routes and SSE
  launcher.py    Local Uvicorn startup and browser opening
  graph.py       LangGraph routing and streaming instrumentation
  state.py       Typed state and message reducer
  memory.py      Successful research context and legacy checkpoint recovery
  relevance.py   Question scope and evidence vocabulary
  runtime.py     SQLite checkpoint and session lifecycle
  nodes/         Planner, researcher, evaluator, responder and error handler
  tools/         Registry, web search, document retrieval and summarizer
  static/        Browser client and locally bundled Inter font
data/
  docs/          Eight English research notes
  mock_web.json  Seventeen offline web summaries
docs/            Architecture, write-up and demo script
tests/           Workflow, tool and API tests
~~~

## Common questions

- **Can I demo without a key?** Yes. Leave both provider keys empty to use the bundled corpus and deterministic workflow.
- **What if there is no evidence?** Ask a related question, try an example topic, or add UTF-8 .md or .txt documents to data/docs that cover the missing detail. The agent reads the directory on each retrieval. A configured Tavily key extends web coverage.
- **Where is my history?** The browser remembers the selected thread ID. SQLite stores messages, citations, topic and activity. Use the same database after restarting. The database and .env are excluded from Git.
- **Who can access sessions?** This is a single-user local demo. Anyone with access to the app can enumerate its sessions. Running it as a shared service would require authentication and per-user ownership.
- **How much can it generalize?** Offline mode uses English-first matching with topic aliases, common paraphrases, and limited typo tolerance. It can ask for clarification or decline a specific claim even within a supported topic, such as cybersecurity costs at a named institution. Provider mode expands search and helps rewrite questions, while citations still depend on what the retrieved excerpts establish.
