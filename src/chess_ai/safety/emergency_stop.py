"""Persistent, fail-closed emergency-stop latch.

The latch is a JSON file under the data directory so a later long-running
application and a short ``chess-ai stop`` command can share it. Malformed or
unreadable latch files are treated as engaged.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from chess_ai.core.logging import get_logger
from chess_ai.errors import EmergencyStopActiveError

log = get_logger("safety.emergency_stop")


@dataclass(frozen=True, slots=True)
class EmergencyStopStatus:
    engaged: bool
    reason: str | None = None
    engaged_at: datetime | None = None
    path: Path | None = None
    fail_closed: bool = False
    details: dict[str, object] = field(default_factory=dict)


class EmergencyStop:
    """A cross-process latch with explicit engage/clear operations."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def status(self) -> EmergencyStopStatus:
        with self._lock:
            if not self._path.exists():
                return EmergencyStopStatus(engaged=False, path=self._path)
            try:
                payload = json.loads(self._path.read_text(encoding="utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("latch payload is not an object")
                engaged = bool(payload.get("engaged", True))
                reason = payload.get("reason")
                engaged_at_raw = payload.get("engaged_at")
                engaged_at = (
                    datetime.fromisoformat(str(engaged_at_raw)) if engaged_at_raw else None
                )
                return EmergencyStopStatus(
                    engaged=engaged,
                    reason=str(reason) if reason else None,
                    engaged_at=engaged_at,
                    path=self._path,
                )
            except (OSError, ValueError, TypeError) as exc:
                log.error(
                    "emergency latch could not be read; treating as engaged",
                    extra={"event": "emergency.latch_invalid", "data": {"error": str(exc)}},
                )
                return EmergencyStopStatus(
                    engaged=True,
                    reason="invalid_emergency_latch",
                    path=self._path,
                    fail_closed=True,
                    details={"error": str(exc)},
                )

    def engage(self, reason: str = "requested") -> bool:
        """Engage the latch. Returns True only for a new engagement."""
        clean_reason = reason.strip()[:200] or "requested"
        with self._lock:
            current = self.status()
            if current.engaged:
                # Never overwrite the original safety reason while engaged.
                return False
            payload = {
                "engaged": True,
                "reason": clean_reason,
                "engaged_at": datetime.now(UTC).isoformat(),
                "pid": os.getpid(),
            }
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(self._path)
            log.warning(
                "emergency stop engaged",
                extra={"event": "emergency.engaged", "data": {"reason": clean_reason}},
            )
            return True

    def clear(self) -> bool:
        """Clear the latch. Returns True if it was engaged."""
        with self._lock:
            was_engaged = self.status().engaged
            try:
                self._path.unlink(missing_ok=True)
            except OSError as exc:
                log.error(
                    "emergency latch could not be removed",
                    extra={"event": "emergency.clear_failed", "data": {"error": str(exc)}},
                )
                raise EmergencyStopActiveError(
                    "emergency-stop latch could not be cleared",
                    details={"path": str(self._path)},
                ) from exc
            if was_engaged:
                log.info("emergency stop cleared", extra={"event": "emergency.cleared"})
            return was_engaged

    def assert_clear(self) -> None:
        status = self.status()
        if status.engaged:
            raise EmergencyStopActiveError(
                "emergency stop is engaged; execution is blocked",
                details={"reason": status.reason or "unknown", "fail_closed": status.fail_closed},
            )
