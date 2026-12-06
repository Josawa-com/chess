"""Persist the last execution result for `execution verify`."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from chess_ai.execution.execution_models import ExecutionResult


class ExecutionStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    def save(
        self,
        result: ExecutionResult,
        *,
        calibration_id: str,
        tab_id: str,
        origin: str,
    ) -> None:
        with self._lock:
            payload = {
                "result": result.model_dump(mode="json"),
                "calibration_id": calibration_id,
                "tab_id": tab_id,
                "origin": origin,
            }
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            temporary.replace(self._path)

    def load(self) -> dict[str, object] | None:
        with self._lock:
            if not self._path.is_file():
                return None
            try:
                payload = json.loads(self._path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            if not isinstance(payload, dict):
                return None
            result = payload.get("result")
            if not isinstance(result, dict):
                return None
            try:
                ExecutionResult.model_validate(result)
            except ValueError:
                return None
            return payload
