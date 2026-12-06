"""Single active session per target, using a local lock file."""

from __future__ import annotations

import ctypes
import os
import threading
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from chess_ai.errors import SessionConflictError


class ActiveSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    target_id: str
    pid: int
    acquired_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SessionRegistry:
    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._lock_path = data_dir / "session.lock"
        self._active_path = data_dir / "active-session.json"
        self._lock = threading.RLock()

    @property
    def lock_path(self) -> Path:
        return self._lock_path

    @property
    def active_path(self) -> Path:
        return self._active_path

    def acquire(self, *, target_id: str, session_id: str) -> ActiveSession:
        with self._lock:
            self._data_dir.mkdir(parents=True, exist_ok=True)
            existing = self._read_lock()
            if existing is not None:
                if existing.session_id == session_id:
                    return existing
                if _pid_alive(existing.pid):
                    raise SessionConflictError(
                        "another active session owns this browser target",
                        details={
                            "target_id": existing.target_id,
                            "session_id": existing.session_id,
                            "pid": existing.pid,
                        },
                    )
                self._lock_path.unlink(missing_ok=True)
            entry = ActiveSession(
                session_id=session_id,
                target_id=target_id,
                pid=os.getpid(),
            )
            try:
                descriptor = os.open(
                    self._lock_path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                )
            except FileExistsError as exc:
                current = self._read_lock()
                raise SessionConflictError(
                    "another session acquired the target lock concurrently",
                    details={
                        "session_id": current.session_id if current else "unknown"
                    },
                ) from exc
            try:
                os.write(descriptor, entry.model_dump_json().encode("utf-8"))
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            self._write_active(entry)
            return entry

    def release(self, session_id: str) -> bool:
        with self._lock:
            entry = self._read_lock()
            if entry is None or entry.session_id != session_id:
                return False
            self._lock_path.unlink(missing_ok=True)
            active = self._read_active()
            if active is not None and active.session_id == session_id:
                self._active_path.unlink(missing_ok=True)
            return True

    def active(self) -> ActiveSession | None:
        entry = self._read_active()
        if entry is None:
            return None
        if not _pid_alive(entry.pid):
            self._active_path.unlink(missing_ok=True)
            return None
        return entry

    def _read_lock(self) -> ActiveSession | None:
        return _read_model(self._lock_path, ActiveSession)

    def _read_active(self) -> ActiveSession | None:
        return _read_model(self._active_path, ActiveSession)

    def _write_active(self, entry: ActiveSession) -> None:
        temporary = self._active_path.with_suffix(self._active_path.suffix + ".tmp")
        temporary.write_text(entry.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(self._active_path)


def _read_model(path: Path, model: type[ActiveSession]) -> ActiveSession | None:
    if not path.is_file():
        return None
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x101000, False, int(pid))
        if not handle:
            return False
        try:
            return int(kernel32.WaitForSingleObject(handle, 0)) == 0x00000102
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True
