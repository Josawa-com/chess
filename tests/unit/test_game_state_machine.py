"""Explicit game state-machine transition tests."""

from __future__ import annotations

import pytest

from chess_ai.errors import InvalidGameTransition
from chess_ai.game.game_models import GamePhase
from chess_ai.game.state_machine import GameStateMachine

FULL_FLOW = [
    GamePhase.INITIALIZING,
    GamePhase.CONNECTING_BROWSER,
    GamePhase.DETECTING_BOARD,
    GamePhase.DETECTING_COLOR,
    GamePhase.OBSERVING_POSITION,
    GamePhase.RECONCILING_POSITION,
    GamePhase.ANALYZING,
    GamePhase.VALIDATING_MOVE,
    GamePhase.AWAITING_EXECUTION_AUTHORIZATION,
    GamePhase.EXECUTING,
    GamePhase.VERIFYING_EXECUTION,
    GamePhase.WAITING_FOR_OPPONENT,
    GamePhase.OBSERVING_POSITION,
    GamePhase.RECONCILING_POSITION,
    GamePhase.GAME_FINISHED,
    GamePhase.STOPPING,
    GamePhase.STOPPED,
]


def test_full_game_flow_is_explicit() -> None:
    machine = GameStateMachine()
    assert machine.phase is GamePhase.IDLE
    for target in FULL_FLOW:
        machine.transition(target, f"to {target.value}")
    assert machine.phase is GamePhase.STOPPED
    assert len(machine.history) == len(FULL_FLOW)


def test_illegal_shortcut_to_execution_is_rejected() -> None:
    machine = GameStateMachine()
    with pytest.raises(InvalidGameTransition):
        machine.transition(GamePhase.EXECUTING, "bypass")
    assert machine.phase is GamePhase.IDLE


def test_analysis_must_precede_execution() -> None:
    machine = GameStateMachine()
    for target in (
        GamePhase.INITIALIZING,
        GamePhase.CONNECTING_BROWSER,
        GamePhase.DETECTING_BOARD,
        GamePhase.DETECTING_COLOR,
        GamePhase.OBSERVING_POSITION,
        GamePhase.RECONCILING_POSITION,
    ):
        machine.transition(target)
    with pytest.raises(InvalidGameTransition):
        machine.transition(GamePhase.EXECUTING, "skip analysis")
    with pytest.raises(InvalidGameTransition):
        machine.transition(GamePhase.AWAITING_EXECUTION_AUTHORIZATION, "skip analysis")


def test_stop_path_always_goes_through_stopping() -> None:
    machine = GameStateMachine()
    machine.transition(GamePhase.INITIALIZING)
    transitions = machine.stop("test")
    assert [item.target for item in transitions] == [
        GamePhase.STOPPING,
        GamePhase.STOPPED,
    ]


def test_failure_enters_error_then_stopping() -> None:
    machine = GameStateMachine()
    machine.transition(GamePhase.INITIALIZING)
    machine.fail("boom")
    assert machine.phase is GamePhase.ERROR
    machine.stop("shutdown")
    assert machine.phase is GamePhase.STOPPED


def test_no_transition_from_stopped_to_execution() -> None:
    machine = GameStateMachine()
    machine.stop("test")
    with pytest.raises(InvalidGameTransition):
        machine.transition(GamePhase.EXECUTING)
    machine.transition(GamePhase.IDLE, "new session")
    assert machine.phase is GamePhase.IDLE
