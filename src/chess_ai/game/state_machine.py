"""Explicit, validated Phase 5 game state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from chess_ai.errors import InvalidGameTransition
from chess_ai.game.game_models import GamePhase

_TRANSITIONS: dict[GamePhase, frozenset[GamePhase]] = {
    GamePhase.IDLE: frozenset(
        {GamePhase.INITIALIZING, GamePhase.STOPPING, GamePhase.ERROR}
    ),
    GamePhase.INITIALIZING: frozenset(
        {
            GamePhase.CONNECTING_BROWSER,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.CONNECTING_BROWSER: frozenset(
        {GamePhase.DETECTING_BOARD, GamePhase.STOPPING, GamePhase.ERROR}
    ),
    GamePhase.DETECTING_BOARD: frozenset(
        {
            GamePhase.DETECTING_COLOR,
            GamePhase.OBSERVING_POSITION,
            GamePhase.RECOVERING,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.DETECTING_COLOR: frozenset(
        {
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.RECONCILING_POSITION,
            GamePhase.OBSERVING_POSITION,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.WAITING_FOR_OPPONENT: frozenset(
        {
            GamePhase.OBSERVING_POSITION,
            GamePhase.GAME_FINISHED,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.OBSERVING_POSITION: frozenset(
        {
            GamePhase.RECONCILING_POSITION,
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.RECOVERING,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.RECONCILING_POSITION: frozenset(
        {
            GamePhase.ANALYZING,
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.GAME_FINISHED,
            GamePhase.RECOVERING,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.ANALYZING: frozenset(
        {
            GamePhase.VALIDATING_MOVE,
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.RECOVERING,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.VALIDATING_MOVE: frozenset(
        {
            GamePhase.AWAITING_EXECUTION_AUTHORIZATION,
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.RECOVERING,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.AWAITING_EXECUTION_AUTHORIZATION: frozenset(
        {
            GamePhase.EXECUTING,
            GamePhase.RECOVERING,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.EXECUTING: frozenset(
        {
            GamePhase.VERIFYING_EXECUTION,
            GamePhase.RECOVERING,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.VERIFYING_EXECUTION: frozenset(
        {
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.GAME_FINISHED,
            GamePhase.RECOVERING,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.RECOVERING: frozenset(
        {
            GamePhase.OBSERVING_POSITION,
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.PAUSED,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.PAUSED: frozenset(
        {
            GamePhase.OBSERVING_POSITION,
            GamePhase.WAITING_FOR_OPPONENT,
            GamePhase.STOPPING,
            GamePhase.ERROR,
        }
    ),
    GamePhase.GAME_FINISHED: frozenset({GamePhase.STOPPING}),
    GamePhase.ERROR: frozenset({GamePhase.STOPPING}),
    GamePhase.STOPPING: frozenset({GamePhase.STOPPED}),
    GamePhase.STOPPED: frozenset({GamePhase.IDLE}),
}


@dataclass(frozen=True, slots=True)
class StateTransition:
    source: GamePhase
    target: GamePhase
    reason: str
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class GameStateMachine:
    """No transition is accepted unless it is in the explicit map."""

    def __init__(self) -> None:
        self._phase = GamePhase.IDLE
        self._history: list[StateTransition] = []

    @property
    def phase(self) -> GamePhase:
        return self._phase

    @property
    def history(self) -> tuple[StateTransition, ...]:
        return tuple(self._history)

    def allowed(self, target: GamePhase) -> bool:
        return target in _TRANSITIONS.get(self._phase, frozenset())

    def allowed_targets(self) -> frozenset[GamePhase]:
        return _TRANSITIONS.get(self._phase, frozenset())

    def transition(self, target: GamePhase, reason: str = "") -> StateTransition:
        if target is self._phase:
            return StateTransition(self._phase, target, reason or "no-op")
        if not self.allowed(target):
            raise InvalidGameTransition(
                f"illegal phase transition {self._phase.value} -> {target.value}",
                details={
                    "source": self._phase.value,
                    "target": target.value,
                    "allowed": sorted(item.value for item in self.allowed_targets()),
                    "reason": reason,
                },
            )
        transition = StateTransition(self._phase, target, reason)
        self._history.append(transition)
        self._phase = target
        return transition

    def fail(self, reason: str) -> StateTransition:
        if self._phase is GamePhase.ERROR:
            return StateTransition(self._phase, GamePhase.ERROR, reason)
        if self.allowed(GamePhase.ERROR):
            return self.transition(GamePhase.ERROR, reason)
        if self.allowed(GamePhase.STOPPING):
            self.transition(GamePhase.STOPPING, f"failure: {reason}")
            self.transition(GamePhase.STOPPED, "failure stopped")
            return StateTransition(self._phase, GamePhase.STOPPED, reason)
        raise InvalidGameTransition(
            f"cannot fail from {self._phase.value}",
            details={"source": self._phase.value, "reason": reason},
        )

    def stop(self, reason: str = "requested") -> tuple[StateTransition, ...]:
        if self._phase in {GamePhase.STOPPED, GamePhase.STOPPING}:
            return ()
        if not self.allowed(GamePhase.STOPPING):
            raise InvalidGameTransition(
                f"cannot stop from {self._phase.value}",
                details={"source": self._phase.value, "reason": reason},
            )
        return (
            self.transition(GamePhase.STOPPING, reason),
            self.transition(GamePhase.STOPPED, "stopped"),
        )
