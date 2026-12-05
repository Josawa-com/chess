"""Cross-process observer control and last-known statistics."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class ObserverControlState:
    running: bool = False
    stop_requested: bool = False
    pid: int | None = None
    tab_id: str | None = None
    started_at: datetime | None = None
    updated_at: datetime | None = None
    stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "stop_requested": self.stop_requested,
            "pid": self.pid,
            "tab_id": self.tab_id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "stats": dict(self.stats),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ObserverControlState:
        return cls(
            running=bool(payload.get("running", False)),
            stop_requested=bool(payload.get("stop_requested", False)),
            pid=_int_or_none(payload.get("pid")),
            tab_id=str(payload.get("tab_id")) if payload.get("tab_id") else None,
            started_at=_dt(payload.get("started_at")),
            updated_at=_dt(payload.get("updated_at")),
            stats=dict(payload["stats"]) if isinstance(payload.get("stats"), dict) else {},
        )


class ObserverControl:
    """Persist stop requests and stats for ``browser observe --stop/--stats``."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> ObserverControlState | None:
        with self._lock:
            if not self._path.is_file():
                return None
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                return ObserverControlState.from_dict(raw) if isinstance(raw, dict) else None
            except (OSError, ValueError, TypeError):
                return None

    def save(self, state: ObserverControlState) -> None:
        with self._lock:
            state.updated_at = datetime.now(UTC)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(state.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(self._path)

    def start(self, *, tab_id: str, stats: dict[str, Any] | None = None) -> ObserverControlState:
        state = ObserverControlState(
            running=True,
            stop_requested=False,
            pid=os.getpid(),
            tab_id=tab_id,
            started_at=datetime.now(UTC),
            stats=stats or {},
        )
        self.save(state)
        return state

    def update_stats(self, stats: dict[str, Any], *, running: bool = True) -> ObserverControlState:
        state = self.load() or ObserverControlState()
        state.running = running
        state.pid = os.getpid()
        state.stats = stats
        self.save(state)
        return state

    def request_stop(self) -> ObserverControlState:
        state = self.load() or ObserverControlState()
        state.stop_requested = True
        self.save(state)
        return state

    def is_stop_requested(self) -> bool:
        state = self.load()
        return bool(state and state.stop_requested)

    def mark_stopped(self, *, stats: dict[str, Any] | None = None) -> ObserverControlState:
        state = self.load() or ObserverControlState()
        state.running = False
        state.stop_requested = False
        if stats is not None:
            state.stats = stats
        self.save(state)
        return state


def _int_or_none(value: object) -> int | None:
    try:
        return int(str(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def _dt(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None
