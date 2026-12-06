"""Explicit, loopback-only execution authorization and audit."""

from __future__ import annotations

import json
import threading
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from uuid import uuid4

from chess_ai.chess.board_observation import BoardObservation
from chess_ai.core.config import ExecutionSettings
from chess_ai.execution.execution_models import AuthorizationDecision
from chess_ai.execution.mouse_models import (
    ExecutionAuthorization,
    ExecutionTarget,
)
from chess_ai.perception.calibration_models import CalibrationValidation
from chess_ai.safety.execution_guard import ExecutionGuard

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class ExecutionRateLimiter:
    def __init__(self, max_actions_per_minute: int) -> None:
        self._max = max_actions_per_minute
        self._events: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self, now: float) -> bool:
        with self._lock:
            cutoff = now - 60.0
            while self._events and self._events[0] < cutoff:
                self._events.popleft()
            if len(self._events) >= self._max:
                return False
            self._events.append(now)
            return True


class ExecutionAuthorizer:
    def __init__(
        self,
        settings: ExecutionSettings,
        guard: ExecutionGuard,
        *,
        rate_limiter: ExecutionRateLimiter | None = None,
    ) -> None:
        self._settings = settings
        self._guard = guard
        self._limiter = rate_limiter or ExecutionRateLimiter(
            settings.max_actions_per_minute
        )

    def authorize(
        self,
        *,
        target: ExecutionTarget,
        authorization: ExecutionAuthorization,
        calibration_id: str,
        calibration_validation: CalibrationValidation,
        observation: BoardObservation,
        current_origin: str,
        current_tab_id: str,
        requested_fen: str,
        process_id: int | None = None,
        now: datetime | None = None,
    ) -> AuthorizationDecision:
        moment = now or datetime.now(UTC)
        scope = _scope(target.origin)
        if self._settings.mouse_execution_mode != "enabled":
            return AuthorizationDecision(
                allowed=False,
                code="execution_disabled",
                reason="mouse execution mode is not enabled",
                origin_scope=scope,
            )
        decision = self._guard.evaluate("move executor")
        if not decision.allowed:
            return AuthorizationDecision(
                allowed=False,
                code=decision.code,
                reason=decision.reason,
                origin_scope=scope,
            )
        if scope != "local" or not _origin_allowed(
            target.origin, self._settings.allowed_origins
        ):
            return AuthorizationDecision(
                allowed=False,
                code="remote_origin_observe_only",
                reason="execution is allowed only for configured loopback origins",
                origin_scope=scope,
            )
        if current_origin != target.origin:
            return AuthorizationDecision(
                allowed=False,
                code="origin_changed",
                reason="current page origin does not match the authorized target",
                origin_scope=scope,
            )
        if current_tab_id != target.tab_id or authorization.tab_id != target.tab_id:
            return AuthorizationDecision(
                allowed=False,
                code="tab_changed",
                reason="target tab changed or authorization belongs to another tab",
                origin_scope=scope,
            )
        if not authorization.is_valid_at(moment):
            return AuthorizationDecision(
                allowed=False,
                code="authorization_expired",
                reason="execution authorization is expired or empty",
                origin_scope=scope,
            )
        if authorization.target_id != target.target_id:
            return AuthorizationDecision(
                allowed=False,
                code="authorization_mismatch",
                reason="authorization does not match the target",
                origin_scope=scope,
            )
        if (
            process_id is not None
            and target.process_id is not None
            and process_id != target.process_id
        ):
            return AuthorizationDecision(
                allowed=False,
                code="process_changed",
                reason="browser process changed since authorization",
                origin_scope=scope,
            )
        if observation.calibration_id != calibration_id:
            return AuthorizationDecision(
                allowed=False,
                code="calibration_mismatch",
                reason="board observation is not tied to the authorized calibration",
                origin_scope=scope,
            )
        if not calibration_validation.valid:
            return AuthorizationDecision(
                allowed=False,
                code="calibration_stale",
                reason=", ".join(calibration_validation.reasons) or "calibration invalid",
                origin_scope=scope,
            )
        if (
            observation.observation_completeness.value != "COMPLETE"
            or not observation.analysis_ready
            or not observation.current_fen
        ):
            return AuthorizationDecision(
                allowed=False,
                code="observation_not_verified",
                reason="board observation is incomplete, low confidence, or desynchronized",
                origin_scope=scope,
            )
        if requested_fen != observation.current_fen:
            return AuthorizationDecision(
                allowed=False,
                code="position_changed",
                reason="board position changed since analysis",
                origin_scope=scope,
            )
        if not self._limiter.allow(moment.timestamp()):
            return AuthorizationDecision(
                allowed=False,
                code="rate_limited",
                reason="execution rate limit exceeded",
                origin_scope=scope,
            )
        return AuthorizationDecision(
            allowed=True,
            code="allowed",
            reason="explicit local authorization accepted",
            origin_scope=scope,
        )


class ExecutionAuditor:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self._path

    def record(self, payload: dict[str, object]) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            entry = {"timestamp": datetime.now(UTC).isoformat(), **payload}
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")


def issue_local_authorization(
    target: ExecutionTarget,
    *,
    ttl_seconds: float = 60.0,
    authorized_by: str = "cli-local-fixture",
    reason: str = "explicit local fixture execution",
) -> ExecutionAuthorization:
    now = datetime.now(UTC)
    return ExecutionAuthorization(
        authorization_id=f"auth_{uuid4().hex[:12]}",
        target_id=target.target_id,
        origin=target.origin,
        tab_id=target.tab_id,
        authorized_by=authorized_by,
        reason=reason,
        issued_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
        local_only=True,
    )


def _scope(origin: str) -> Literal["local", "remote", "unknown"]:
    host = (urlparse(origin).hostname or "").lower()
    if host in _LOOPBACK_HOSTS:
        return "local"
    if host:
        return "remote"
    return "unknown"


def _origin_allowed(origin: str, configured: tuple[str, ...]) -> bool:
    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        return False
    if not configured:
        return True
    for item in configured:
        candidate = urlparse(item)
        if (
            candidate.scheme == parsed.scheme
            and (candidate.hostname or "").lower() == host
            and (candidate.port is None or candidate.port == parsed.port)
        ):
            return True
    return False
