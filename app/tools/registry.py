"""Build the single tool dispatch table for a configured graph."""
from functools import partial

from app.config import Settings
from app.tools.doc_retrieval import document_retrieval
from app.tools.summarizer import summarize
from app.tools.web_search import web_search


def build_registry(settings: Settings) -> dict:
    return {
        "web_search": partial(web_search, mock_file=settings.mock_file, api_key=settings.tavily_key),
        "document_retrieval": partial(document_retrieval, directory=settings.docs_dir),
        "summarizer": summarize,
    }
