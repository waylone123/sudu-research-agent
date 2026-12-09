# Demo script

[Download the demo video (MP4, English captions)](https://github.com/waylone123/sudu-research-agent/releases/download/demo-v1/SuDu-Research-Desk-Demo-English.mp4) · 1 minute 15 seconds

Allow about four minutes. Start Uvicorn from the repository root with both API keys empty, then open [http://localhost:8000](http://localhost:8000).

1. **Show multi-step research.** Click **Cybersecurity** or submit “Research the impact of cybersecurity on businesses and compare it with its costs.” Open **Research plan** in Agent Activity to show the benefit and cost subquestions. Expand web_search, document_retrieval and summarizer entries to show parameters, hit counts and elapsed times. Open a numbered citation and show its source card.
2. **Show follow-up context.** Click **New research**, then **Electric vehicles**. Submit “What are their disadvantages?” in that same session. Point out that the active topic is still electric vehicles, the answer cites purchase and charging drawbacks, and Planner can reuse the first turn’s evidence. The skipped nodes are marked in the activity panel.
3. **Show specific evidence and error recovery.** Start a new session and ask “What are the risks of AI in education?” Then ask “Will this affect how children thinking?” Open the citation for the high-school math study. Submit “Chicken burger” to show the offline coverage message, then ask the children's thinking question again. The agent still uses the successful education topic. Use **Retry** to edit a question after an error.
4. **Show restart recovery.** Open the electric-vehicle session. Stop Uvicorn and run uvicorn app.main:app again from the same directory. Refresh the page. Both questions, their citations, and the last trace reappear. The current thread ID is in localStorage and the history comes from the SQLite checkpointer.
5. **Close with the architecture.** Use **View workflow** to show the conditional routes. Export the conversation to Markdown or copy the last answer with its numbered sources.
