"""Persisted last observed board state for CLI reconciliation."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from chess_ai.chess.board_observation import BoardObservation
from chess_ai.chess.observation_reconciler import ReconciliationResult


@dataclass(slots=True)
class StoredBoardState:
    observation: BoardObservation
    reconciliation: ReconciliationResult | None = None
    updated_at: datetime | None = None


class BoardStateStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def save(
        self,
        observation: BoardObservation,
        reconciliation: ReconciliationResult | None = None,
    ) -> None:
        with self._lock:
            payload = {
                "observation": observation.model_dump(mode="json"),
                "reconciliation": (
                    reconciliation.model_dump(mode="json") if reconciliation else None
                ),
                "updated_at": datetime.now(UTC).isoformat(),
            }
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(self._path)

    def load(self) -> StoredBoardState | None:
        with self._lock:
            if not self._path.is_file():
                return None
            try:
                payload = json.loads(self._path.read_text(encoding="utf-8"))
                observation = BoardObservation.model_validate(payload["observation"])
                reconciliation = (
                    ReconciliationResult.model_validate(payload["reconciliation"])
                    if payload.get("reconciliation")
                    else None
                )
                updated_at = (
                    datetime.fromisoformat(payload["updated_at"])
                    if payload.get("updated_at")
                    else None
                )
                return StoredBoardState(
                    observation=observation,
                    reconciliation=reconciliation,
                    updated_at=updated_at,
                )
            except (OSError, ValueError, KeyError, TypeError):
                return None

    def clear(self) -> None:
        with self._lock:
            self._path.unlink(missing_ok=True)
