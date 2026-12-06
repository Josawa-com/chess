"""Bounded recovery decisions; never retry forever."""

from __future__ import annotations

from chess_ai.game.game_models import (
    Interference,
    InterferenceSeverity,
    PositionStatus,
    RecoveryAction,
)


class RecoveryManager:
    def __init__(self, max_retries: int = 3) -> None:
        self._max = max(0, max_retries)
        self._attempts = 0

    @property
    def attempts(self) -> int:
        return self._attempts

    def reset(self) -> None:
        self._attempts = 0

    def record_failure(self, reason: str = "") -> None:
        del reason
        self._attempts += 1

    def decide(
        self,
        *,
        interferences: tuple[Interference, ...] = (),
        position_status: PositionStatus = PositionStatus.VALID,
        error: str | None = None,
    ) -> RecoveryAction:
        if any(item.severity is InterferenceSeverity.STOP for item in interferences):
            return RecoveryAction.STOP
        if error:
            self.record_failure(error)
            if self._attempts > self._max:
                return RecoveryAction.STOP
            return RecoveryAction.PAUSE
        if any(item.severity is InterferenceSeverity.PAUSE for item in interferences):
            self.record_failure("interference")
            if self._attempts > self._max:
                return RecoveryAction.STOP
            return RecoveryAction.PAUSE
        if position_status in {
            PositionStatus.POSITION_DESYNC,
            PositionStatus.INCOMPLETE,
            PositionStatus.LOW_CONFIDENCE,
            PositionStatus.STALE,
            PositionStatus.UNKNOWN,
        }:
            self.record_failure("position")
            if self._attempts > self._max:
                return RecoveryAction.STOP
            return RecoveryAction.RESYNC
        return RecoveryAction.CONTINUE
