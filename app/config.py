"""Environment-backed settings shared by the web app and the CLI."""
from dataclasses import dataclass, field
from pathlib import Path
import os

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    docs_dir: Path = ROOT / "data/docs"
    mock_file: Path = ROOT / "data/mock_web.json"
    state_db: Path = ROOT / "data/state.db"
    tavily_key: str = field(default="", repr=False)
    openai_key: str = field(default="", repr=False)
    openai_model: str = "gpt-4o-mini"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            docs_dir=Path(os.getenv("RESEARCH_DOCS_DIR", str(ROOT / "data/docs"))),
            mock_file=Path(os.getenv("RESEARCH_MOCK_FILE", str(ROOT / "data/mock_web.json"))),
            state_db=Path(os.getenv("RESEARCH_STATE_DB", str(ROOT / "data/state.db"))),
            tavily_key=os.getenv("TAVILY_API_KEY", "").strip(),
            openai_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        )

    @property
    def mode(self) -> str:
        return "llm" if self.openai_key else "rules"
