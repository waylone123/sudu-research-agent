"""Tests use the bundled corpus and isolate all threads in temporary databases."""
import pytest

from app.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(state_db=tmp_path / "state.db")
