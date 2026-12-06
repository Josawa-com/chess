"""Durable per-session checkpoints for safe recovery and reporting."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from chess_ai.game.game_models import GamePhase, GameSessionRecord, SessionStatus


class Checkpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    position_id: str | None
    fen: str | None
    ply: int
    phase: GamePhase
    status: SessionStatus
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    record: dict[str, object] = Field(default_factory=dict)


class CheckpointManager:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._lock = threading.RLock()

    def save(self, record: GameSessionRecord) -> Path:
        checkpoint = Checkpoint(
            session_id=record.session_id,
            position_id=record.position_id,
            fen=record.current_fen,
            ply=record.ply,
            phase=record.phase,
            status=record.status,
            updated_at=datetime.now(UTC),
            record=record.model_dump(mode="json"),
        )
        path = self._directory / f"{record.session_id}.json"
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text(
                checkpoint.model_dump_json(indent=2),
                encoding="utf-8",
            )
            temporary.replace(path)
        return path

    def load(self, session_id: str) -> Checkpoint | None:
        path = self._directory / f"{session_id}.json"
        if not path.is_file():
            return None
        try:
            return Checkpoint.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def latest(self) -> Checkpoint | None:
        if not self._directory.is_dir():
            return None
        paths = sorted(
            self._directory.glob("*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
        for path in paths:
            try:
                return Checkpoint.model_validate_json(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
        return None
