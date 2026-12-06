"""Mutable in-memory context for one game session."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from chess_ai.engine.analysis_models import AnalysisBundle
from chess_ai.execution.execution_models import ExecutionResult
from chess_ai.game.game_models import (
    CycleMetrics,
    ExecutionAttempt,
    GameSessionRecord,
    GameTermination,
    MoveDecision,
    SessionConfig,
    SessionStatus,
)
from chess_ai.game.state_machine import GameStateMachine


@dataclass(slots=True)
class GameContext:
    config: SessionConfig
    record: GameSessionRecord
    state: GameStateMachine = field(default_factory=GameStateMachine)
    player_color: str | None = None
    monitor: object | None = None
    calibration_id: str | None = None
    analysis_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    execution_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    executed_positions: set[str] = field(default_factory=set)
    attempts: dict[str, ExecutionAttempt] = field(default_factory=dict)
    paused: bool = False
    stop_requested: bool = False
    emergency_requested: bool = False
    last_analysis: AnalysisBundle | None = None
    last_decision: MoveDecision | None = None
    last_execution: ExecutionResult | None = None
    last_event: str = ""
    last_error: str = ""
    pending_control: str | None = None

    @property
    def session_id(self) -> str:
        return self.record.session_id

    @property
    def current_position_id(self) -> str | None:
        return self.record.position_id

    @property
    def current_fen(self) -> str | None:
        return self.record.current_fen

    def touch(self) -> None:
        self.record.updated_at = datetime.now(UTC)
        self.record.phase = self.state.phase
        self.record.status = self._status()
        self.record.cycle_count = self.record.cycle_count
        self.record.last_error = self.last_error
        self.record.last_event = self.last_event

    def _status(self) -> SessionStatus:
        from chess_ai.game.game_models import GamePhase

        if self.state.phase is GamePhase.STOPPED:
            return SessionStatus.STOPPED
        if self.state.phase is GamePhase.GAME_FINISHED:
            return SessionStatus.FINISHED
        if self.state.phase is GamePhase.ERROR:
            return SessionStatus.ERROR
        if self.state.phase in {GamePhase.STOPPING}:
            return SessionStatus.STOPPING
        if self.state.phase is GamePhase.PAUSED or self.paused:
            return SessionStatus.PAUSED
        if self.state.phase is GamePhase.IDLE:
            return SessionStatus.IDLE
        return SessionStatus.RUNNING

    def request_pause(self, reason: str) -> None:
        self.paused = True
        self.last_event = f"pause: {reason}"
        self.touch()

    def request_resume(self) -> None:
        self.paused = False
        self.last_event = "resume"
        self.touch()

    def request_stop(self, reason: str) -> None:
        self.stop_requested = True
        self.last_event = f"stop: {reason}"
        self.touch()

    def finish(self, termination: GameTermination, detail: str = "") -> None:
        self.record.termination = termination
        self.record.termination_detail = detail
        self.record.status = SessionStatus.FINISHED
        self.last_event = f"finished: {termination.value}"
        self.touch()

    def note_cycle(self, metrics: CycleMetrics) -> None:
        self.record.cycle_count += 1
        self.record.metrics = (*self.record.metrics[-49:], metrics)
        self.touch()

    def register_attempt(self, attempt: ExecutionAttempt) -> None:
        if attempt.idempotency_key in self.attempts:
            existing = self.attempts[attempt.idempotency_key]
            if existing.status in {"EXECUTING", "SUCCESS", "UNCERTAIN"}:
                return
        self.attempts[attempt.idempotency_key] = attempt

    def can_start_execution(self, position_id: str, idempotency_key: str) -> bool:
        if position_id in self.executed_positions:
            return False
        existing = self.attempts.get(idempotency_key)
        return existing is None or existing.status in {"FAILED", "REJECTED"}


def new_session_record(config: SessionConfig) -> GameSessionRecord:
    return GameSessionRecord(
        session_id=f"game_{uuid4().hex[:12]}",
        mode=config.mode,
        target_id=config.target_id,
        origin=config.origin,
        tab_id=config.tab_id or "",
        requested_color=config.player_color,
    )
