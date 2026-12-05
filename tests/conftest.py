"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.core.config import Settings


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    return Settings()
