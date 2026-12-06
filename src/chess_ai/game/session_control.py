"""Cross-process pause/resume/stop control without global input hooks."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from chess_ai.game.game_models import ControlAction


class ControlSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: ControlAction
    session_id: str
    reason: str = ""
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SessionControl:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def request(
        self,
        action: ControlAction,
        *,
        session_id: str,
        reason: str = "",
    ) -> ControlSignal:
        signal = ControlSignal(
            action=action,
            session_id=session_id,
            reason=reason,
            requested_at=datetime.now(UTC),
        )
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                signal.model_dump_json(indent=2),
                encoding="utf-8",
            )
            temporary.replace(self._path)
        return signal

    def load(self) -> ControlSignal | None:
        with self._lock:
            if not self._path.is_file():
                return None
            try:
                return ControlSignal.model_validate_json(
                    self._path.read_text(encoding="utf-8")
                )
            except (OSError, ValueError):
                return None

    def pending(self, session_id: str) -> ControlSignal | None:
        signal = self.load()
        if signal is None or signal.session_id not in {session_id, "*"}:
            return None
        return signal

    def clear(self) -> None:
        with self._lock:
            self._path.unlink(missing_ok=True)
