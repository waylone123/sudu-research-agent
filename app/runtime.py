"""Run turns against the durable graph and maintain the workspace thread index."""
from collections.abc import Callable
from datetime import datetime, timezone
import re
import sqlite3
from threading import Lock

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.config import Settings
from app.graph import GRAPH_RECURSION_LIMIT, build_graph


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def message_payload(message) -> dict:
    payload = {"role": "assistant" if isinstance(message, AIMessage) else "user", "content": message.content}
    if isinstance(message, AIMessage):
        payload.update(message.additional_kwargs)
    return payload


class ResearchRuntime:
    """One connection per server process, with serialized mutations per thread."""

    def __init__(self, settings: Settings, registry: dict | None = None):
        self.settings = settings
        settings.state_db.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(settings.state_db, check_same_thread=False, timeout=15)
        self.connection.row_factory = sqlite3.Row
        self.saver = SqliteSaver(self.connection)
        self.graph = build_graph(settings, self.saver, registry)
        # A bounded pool of locks covers same-thread chat, rename and delete races.
        self.locks = [Lock() for _ in range(64)]
        with self.saver.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS workspace_threads (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.connection.close()

    def lock(self, thread: str):
        return self.locks[hash(thread) % len(self.locks)]

    @staticmethod
    def config(thread: str) -> dict:
        return {"configurable": {"thread_id": thread}, "recursion_limit": GRAPH_RECURSION_LIMIT}

    def turn(self, thread: str, message: str, emit: Callable[[dict], None] | None = None) -> dict:
        config = self.config(thread)
        with self.lock(thread):
            # Exit durability avoids persisting the same growing message history once per node.
            for event in self.graph.stream(
                {"user_input": message, "trace": []}, config, stream_mode="custom", durability="exit"
            ):
                if emit:
                    emit(event)
            state = self.graph.get_state(config).values
            last = state["messages"][-1]
            metadata = last.additional_kwargs
            result = {"answer": last.content, **metadata}
            now = timestamp()
            title = (state.get("current_topic") or " ".join(message.split()) or "Untitled research")[:100]
            if state.get("intent") == "invalid" and not state.get("current_topic"):
                title = "Untitled research"
            with self.saver.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO workspace_threads (id, title, topic, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = CASE WHEN workspace_threads.title = 'Untitled research'
                                     THEN excluded.title ELSE workspace_threads.title END,
                        topic = excluded.topic, updated_at = excluded.updated_at
                """, (thread, title, state.get("current_topic", ""), now, now))
        if emit:
            # These chunks are grounded final Markdown. Streaming tool events happen during execution.
            for chunk in re.findall(r"(?:\S+\s*|\s+){1,5}", result["answer"]):
                emit({"type": "token", "text": chunk})
            emit({"type": "done", **result})
        return result

    def history(self, thread: str) -> dict:
        with self.lock(thread):
            state = self.graph.get_state(self.config(thread)).values
            messages = [message_payload(item) for item in state.get("messages", []) if isinstance(item, (HumanMessage, AIMessage))]
            return {"thread_id": thread, "topic": state.get("current_topic", ""), "messages": messages}

    def threads(self) -> list[dict]:
        with self.saver.cursor() as cursor:
            cursor.execute("SELECT * FROM workspace_threads ORDER BY updated_at DESC, id")
            return [dict(item) for item in cursor.fetchall()]

    def rename(self, thread: str, title: str) -> bool:
        with self.lock(thread), self.saver.cursor() as cursor:
            cursor.execute("UPDATE workspace_threads SET title = ? WHERE id = ?", (title, thread))
            return bool(cursor.rowcount)

    def delete(self, thread: str) -> None:
        with self.lock(thread):
            self.saver.delete_thread(thread)
            with self.saver.cursor() as cursor:
                cursor.execute("DELETE FROM workspace_threads WHERE id = ?", (thread,))
