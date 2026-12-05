"""Explicit application lifecycle state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from chess_ai.errors import InvalidStateTransition


class AppState(StrEnum):
    INITIALIZING = "initializing"
    READY = "ready"
    ERROR = "error"
    STOPPING = "stopping"
    STOPPED = "stopped"


_ALLOWED: dict[AppState, frozenset[AppState]] = {
    AppState.INITIALIZING: frozenset({AppState.READY, AppState.ERROR, AppState.STOPPING}),
    AppState.READY: frozenset({AppState.STOPPING, AppState.ERROR}),
    AppState.ERROR: frozenset({AppState.STOPPING, AppState.INITIALIZING}),
    AppState.STOPPING: frozenset({AppState.STOPPED, AppState.ERROR}),
    AppState.STOPPED: frozenset({AppState.INITIALIZING}),
}


@dataclass(frozen=True, slots=True)
class StateChange:
    previous: AppState
    current: AppState
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


class LifecycleStateMachine:
    """Owns state transitions and records a compact audit history."""

    def __init__(self, initial: AppState = AppState.INITIALIZING) -> None:
        self._state = initial
        self._last_error: str | None = None
        self._history: list[StateChange] = []

    @property
    def state(self) -> AppState:
        return self._state

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def history(self) -> tuple[StateChange, ...]:
        return tuple(self._history)

    def transition(self, target: AppState) -> StateChange:
        if target not in _ALLOWED[self._state]:
            raise InvalidStateTransition(
                f"cannot transition from {self._state.value} to {target.value}",
                details={"from": self._state.value, "to": target.value},
            )
        change = StateChange(previous=self._state, current=target)
        self._state = target
        self._history.append(change)
        return change

    def fail(self, error: str) -> StateChange:
        self._last_error = error
        return self.transition(AppState.ERROR)

    def clear_error(self) -> None:
        self._last_error = None
