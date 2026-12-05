"""SQLite persistence through the Python standard library.

Phase 1 creates only the schema needed for lifecycle/event evidence. Game
history and analysis tables arrive with the chess phases, not before.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chess_ai.core.event_bus import Event
from chess_ai.core.logging import get_logger
from chess_ai.errors import StorageError

log = get_logger("storage.sqlite")

_SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS event_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT NOT NULL,
    event TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_event_log_occurred_at
    ON event_log(occurred_at);
"""


@dataclass(frozen=True, slots=True)
class StoredEvent:
    id: int
    occurred_at: str
    event: str
    payload: Mapping[str, Any]


class Database:
    """Small async SQLite wrapper with one short-lived connection per operation."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._initialized = False
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def initialized(self) -> bool:
        return self._initialized

    async def initialize(self) -> None:
        try:
            await asyncio.to_thread(self._initialize_sync)
        except StorageError:
            raise
        except Exception as exc:
            raise StorageError(
                "database initialization failed",
                details={"path": str(self._path)},
            ) from exc
        self._initialized = True
        log.info(
            "database initialized",
            extra={"event": "database.initialized", "data": {"path": str(self._path)}},
        )

    def _initialize_sync(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self._path) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("PRAGMA foreign_keys=ON")
                connection.executescript(_SCHEMA)
                connection.execute(
                    "INSERT OR IGNORE INTO schema_meta(key, value) VALUES(?, ?)",
                    ("schema_version", str(_SCHEMA_VERSION)),
                )
                connection.commit()

    async def close(self) -> None:
        # Connections are short-lived; this exists for a symmetric lifecycle API.
        self._initialized = False
        await asyncio.sleep(0)

    async def health_check(self) -> bool:
        if not self._initialized:
            return False
        try:
            return await asyncio.to_thread(self._health_sync)
        except Exception as exc:
            log.error(
                "database health check failed",
                extra={"event": "database.health_failed", "data": {"error": str(exc)}},
            )
            return False

    def _health_sync(self) -> bool:
        with self._lock, sqlite3.connect(self._path) as connection:
            row = connection.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()
            return row is not None and int(row[0]) == _SCHEMA_VERSION

    async def append_event(self, event: Event) -> int:
        if not self._initialized:
            return 0
        try:
            return await asyncio.to_thread(self._append_event_sync, event)
        except Exception as exc:
            log.error(
                "event persistence failed",
                extra={"event": "database.event_write_failed", "data": {"error": str(exc)}},
            )
            return 0

    def _append_event_sync(self, event: Event) -> int:
        payload = json.dumps(dict(event.payload), ensure_ascii=False, default=str)
        occurred_at = event.timestamp.astimezone(UTC).isoformat()
        with self._lock, sqlite3.connect(self._path) as connection:
            cursor = connection.execute(
                "INSERT INTO event_log(occurred_at, event, payload_json) VALUES(?, ?, ?)",
                (occurred_at, event.name, payload),
            )
            connection.commit()
            return int(cursor.lastrowid or 0)

    async def count_events(self) -> int:
        if not self._initialized:
            return 0
        return int(await asyncio.to_thread(self._count_events_sync))

    def _count_events_sync(self) -> int:
        with self._lock, sqlite3.connect(self._path) as connection:
            row = connection.execute("SELECT COUNT(*) FROM event_log").fetchone()
            return int(row[0]) if row else 0

    async def recent_events(self, limit: int = 20) -> list[StoredEvent]:
        if not self._initialized:
            return []
        safe_limit = max(1, min(limit, 500))
        return await asyncio.to_thread(self._recent_events_sync, safe_limit)

    def _recent_events_sync(self, limit: int) -> list[StoredEvent]:
        with self._lock, sqlite3.connect(self._path) as connection:
            rows = connection.execute(
                "SELECT id, occurred_at, event, payload_json "
                "FROM event_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        result: list[StoredEvent] = []
        for row in rows:
            try:
                payload = json.loads(row[3])
            except (TypeError, ValueError):
                payload = {}
            result.append(
                StoredEvent(
                    id=int(row[0]),
                    occurred_at=str(row[1]),
                    event=str(row[2]),
                    payload=payload if isinstance(payload, dict) else {},
                )
            )
        return result

    @staticmethod
    def utc_now() -> datetime:
        return datetime.now(UTC)
