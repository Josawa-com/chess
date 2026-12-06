"""SQLite persistence through the Python standard library.

Phase 1 creates only the schema needed for lifecycle/event evidence. Game
history and analysis tables arrive with the chess phases, not before.
"""

from __future__ import annotations

import asyncio
import contextlib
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

_SCHEMA_VERSION = 2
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

CREATE TABLE IF NOT EXISTS game_sessions (
    session_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL,
    target TEXT NOT NULL,
    player_color TEXT NOT NULL,
    mode TEXT NOT NULL,
    current_fen TEXT,
    current_position_id TEXT,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_game_sessions_updated_at
    ON game_sessions(updated_at);

CREATE TABLE IF NOT EXISTS game_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_game_events_session
    ON game_events(session_id, id);

CREATE TABLE IF NOT EXISTS game_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    ply INTEGER NOT NULL,
    occurred_at TEXT NOT NULL,
    move_uci TEXT NOT NULL,
    move_san TEXT NOT NULL,
    position_id TEXT NOT NULL,
    result TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_game_moves_session
    ON game_moves(session_id, ply);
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
            with contextlib.closing(sqlite3.connect(self._path)) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("PRAGMA foreign_keys=ON")
                connection.executescript(_SCHEMA)
                connection.execute(
                    "INSERT INTO schema_meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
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
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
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
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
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
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            row = connection.execute("SELECT COUNT(*) FROM event_log").fetchone()
            return int(row[0]) if row else 0

    async def recent_events(self, limit: int = 20) -> list[StoredEvent]:
        if not self._initialized:
            return []
        safe_limit = max(1, min(limit, 500))
        return await asyncio.to_thread(self._recent_events_sync, safe_limit)

    def _recent_events_sync(self, limit: int) -> list[StoredEvent]:
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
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

    async def status(self) -> DatabaseStatus:
        return await asyncio.to_thread(self._status_sync)

    def _status_sync(self) -> DatabaseStatus:
        exists = self._path.is_file()
        size = self._path.stat().st_size if exists else 0
        if not exists:
            return DatabaseStatus(
                path=self._path,
                exists=False,
                size_bytes=0,
                schema_version=None,
                integrity="missing",
                ok=False,
                tables={},
            )
        try:
            with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
                schema_row = connection.execute(
                    "SELECT value FROM schema_meta WHERE key = 'schema_version'"
                ).fetchone()
                integrity_row = connection.execute("PRAGMA integrity_check").fetchone()
                integrity = str(integrity_row[0]) if integrity_row else "unknown"
                tables: dict[str, int] = {}
                for table in (
                    "event_log",
                    "game_sessions",
                    "game_events",
                    "game_moves",
                ):
                    try:
                        count = connection.execute(
                            f"SELECT COUNT(*) FROM {table}"
                        ).fetchone()
                        tables[table] = int(count[0]) if count else 0
                    except sqlite3.Error:
                        tables[table] = -1
            version = int(schema_row[0]) if schema_row else None
            return DatabaseStatus(
                path=self._path,
                exists=True,
                size_bytes=size,
                schema_version=version,
                integrity=integrity,
                ok=integrity == "ok" and version == _SCHEMA_VERSION,
                tables=tables,
            )
        except sqlite3.Error as exc:
            log.error(
                "database status failed",
                extra={"event": "database.status_failed", "data": {"error": str(exc)}},
            )
            return DatabaseStatus(
                path=self._path,
                exists=True,
                size_bytes=size,
                schema_version=None,
                integrity=f"error: {exc}",
                ok=False,
                tables={},
            )

    async def verify(self) -> DatabaseStatus:
        return await self.status()

    async def backup(self, destination: Path) -> Path:
        try:
            return await asyncio.to_thread(self._backup_sync, destination)
        except Exception as exc:
            raise StorageError(
                "database backup failed",
                details={"path": str(self._path), "destination": str(destination)},
            ) from exc

    def _backup_sync(self, destination: Path) -> Path:
        destination = destination.expanduser()
        if not self._path.is_file():
            raise StorageError("database does not exist", details={"path": str(self._path)})
        if destination.resolve() == self._path.resolve():
            raise StorageError("backup destination must differ from the live database")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        with (
            self._lock,
            contextlib.closing(sqlite3.connect(self._path)) as source,
            contextlib.closing(sqlite3.connect(temporary)) as target,
        ):
            source.backup(target)
            target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            target.commit()
        check = sqlite3.connect(temporary)
        try:
            row = check.execute("PRAGMA integrity_check").fetchone()
            if not row or str(row[0]) != "ok":
                raise StorageError("backup integrity check failed")
        finally:
            check.close()
        temporary.replace(destination)
        return destination

    @staticmethod
    def utc_now() -> datetime:
        return datetime.now(UTC)

    async def save_session(
        self,
        session_id: str,
        payload: Mapping[str, Any],
        *,
        started_at: datetime,
        updated_at: datetime,
        status: str,
        target: str,
        player_color: str,
        mode: str,
        current_fen: str | None,
        current_position_id: str | None,
    ) -> None:
        if not self._initialized:
            return
        try:
            await asyncio.to_thread(
                self._save_session_sync,
                session_id,
                payload,
                started_at,
                updated_at,
                status,
                target,
                player_color,
                mode,
                current_fen,
                current_position_id,
            )
        except Exception as exc:
            log.error(
                "session persistence failed",
                extra={
                    "event": "database.session_write_failed",
                    "data": {"session_id": session_id, "error": str(exc)},
                },
            )

    def _save_session_sync(
        self,
        session_id: str,
        payload: Mapping[str, Any],
        started_at: datetime,
        updated_at: datetime,
        status: str,
        target: str,
        player_color: str,
        mode: str,
        current_fen: str | None,
        current_position_id: str | None,
    ) -> None:
        data = json.dumps(dict(payload), ensure_ascii=False, default=str)
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            connection.execute(
                "INSERT INTO game_sessions("
                "session_id, started_at, updated_at, status, target, player_color, "
                "mode, current_fen, current_position_id, payload_json"
                ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(session_id) DO UPDATE SET "
                "updated_at=excluded.updated_at, status=excluded.status, "
                "current_fen=excluded.current_fen, "
                "current_position_id=excluded.current_position_id, "
                "payload_json=excluded.payload_json",
                (
                    session_id,
                    started_at.astimezone(UTC).isoformat(),
                    updated_at.astimezone(UTC).isoformat(),
                    status,
                    target,
                    player_color,
                    mode,
                    current_fen,
                    current_position_id,
                    data,
                ),
            )
            connection.commit()

    async def load_session(self, session_id: str) -> dict[str, Any] | None:
        if not self._initialized:
            return None
        return await asyncio.to_thread(self._load_session_sync, session_id)

    def _load_session_sync(self, session_id: str) -> dict[str, Any] | None:
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            row = connection.execute(
                "SELECT payload_json FROM game_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return _json_object(row[0]) if row else None

    async def latest_session(self) -> dict[str, Any] | None:
        if not self._initialized:
            return None
        return await asyncio.to_thread(self._latest_session_sync)

    def _latest_session_sync(self) -> dict[str, Any] | None:
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            row = connection.execute(
                "SELECT payload_json FROM game_sessions "
                "ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        return _json_object(row[0]) if row else None

    async def append_game_event(
        self,
        session_id: str,
        event_type: str,
        payload: Mapping[str, Any],
    ) -> int:
        if not self._initialized:
            return 0
        try:
            return await asyncio.to_thread(
                self._append_game_event_sync,
                session_id,
                event_type,
                payload,
            )
        except Exception as exc:
            log.error(
                "game event persistence failed",
                extra={
                    "event": "database.game_event_write_failed",
                    "data": {"session_id": session_id, "error": str(exc)},
                },
            )
            return 0

    def _append_game_event_sync(
        self,
        session_id: str,
        event_type: str,
        payload: Mapping[str, Any],
    ) -> int:
        data = json.dumps(dict(payload), ensure_ascii=False, default=str)
        occurred_at = datetime.now(UTC).isoformat()
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            cursor = connection.execute(
                "INSERT INTO game_events(session_id, occurred_at, event_type, payload_json) "
                "VALUES(?, ?, ?, ?)",
                (session_id, occurred_at, event_type, data),
            )
            connection.commit()
            return int(cursor.lastrowid or 0)

    async def session_events(
        self,
        session_id: str,
        *,
        limit: int = 500,
    ) -> list[StoredGameEvent]:
        if not self._initialized:
            return []
        safe_limit = max(1, min(limit, 5000))
        return await asyncio.to_thread(self._session_events_sync, session_id, safe_limit)

    def _session_events_sync(
        self,
        session_id: str,
        limit: int,
    ) -> list[StoredGameEvent]:
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT id, occurred_at, event_type, payload_json FROM game_events "
                "WHERE session_id = ? ORDER BY id ASC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [
            StoredGameEvent(
                id=int(row[0]),
                occurred_at=str(row[1]),
                event_type=str(row[2]),
                payload=_json_object(row[3]),
            )
            for row in rows
        ]

    async def append_game_move(
        self,
        session_id: str,
        *,
        ply: int,
        move_uci: str,
        move_san: str,
        position_id: str,
        result: str,
        payload: Mapping[str, Any],
    ) -> int:
        if not self._initialized:
            return 0
        try:
            return await asyncio.to_thread(
                self._append_game_move_sync,
                session_id,
                ply,
                move_uci,
                move_san,
                position_id,
                result,
                payload,
            )
        except Exception as exc:
            log.error(
                "game move persistence failed",
                extra={
                    "event": "database.game_move_write_failed",
                    "data": {"session_id": session_id, "error": str(exc)},
                },
            )
            return 0

    def _append_game_move_sync(
        self,
        session_id: str,
        ply: int,
        move_uci: str,
        move_san: str,
        position_id: str,
        result: str,
        payload: Mapping[str, Any],
    ) -> int:
        data = json.dumps(dict(payload), ensure_ascii=False, default=str)
        occurred_at = datetime.now(UTC).isoformat()
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            cursor = connection.execute(
                "INSERT INTO game_moves("
                "session_id, ply, occurred_at, move_uci, move_san, "
                "position_id, result, payload_json"
                ") VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    int(ply),
                    occurred_at,
                    move_uci,
                    move_san,
                    position_id,
                    result,
                    data,
                ),
            )
            connection.commit()
            return int(cursor.lastrowid or 0)

    async def session_moves(
        self,
        session_id: str,
        *,
        limit: int = 1000,
    ) -> list[StoredGameMove]:
        if not self._initialized:
            return []
        safe_limit = max(1, min(limit, 5000))
        return await asyncio.to_thread(self._session_moves_sync, session_id, safe_limit)

    def _session_moves_sync(self, session_id: str, limit: int) -> list[StoredGameMove]:
        with self._lock, contextlib.closing(sqlite3.connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT id, occurred_at, ply, move_uci, move_san, position_id, result, "
                "payload_json FROM game_moves WHERE session_id = ? "
                "ORDER BY ply ASC, id ASC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [
            StoredGameMove(
                id=int(row[0]),
                occurred_at=str(row[1]),
                ply=int(row[2]),
                move_uci=str(row[3]),
                move_san=str(row[4]),
                position_id=str(row[5]),
                result=str(row[6]),
                payload=_json_object(row[7]),
            )
            for row in rows
        ]


@dataclass(frozen=True, slots=True)
class DatabaseStatus:
    path: Path
    exists: bool
    size_bytes: int
    schema_version: int | None
    integrity: str
    ok: bool
    tables: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class StoredGameEvent:
    id: int
    occurred_at: str
    event_type: str
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class StoredGameMove:
    id: int
    occurred_at: str
    ply: int
    move_uci: str
    move_san: str
    position_id: str
    result: str
    payload: Mapping[str, Any]


def _json_object(value: object) -> dict[str, Any]:
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}
