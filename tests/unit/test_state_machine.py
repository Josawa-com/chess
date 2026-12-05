"""Lifecycle state-machine tests."""

from __future__ import annotations

import pytest

from chess_ai.core.state_machine import AppState, LifecycleStateMachine
from chess_ai.errors import InvalidStateTransition


def test_happy_path_transitions() -> None:
    machine = LifecycleStateMachine()
    machine.transition(AppState.READY)
    machine.transition(AppState.STOPPING)
    machine.transition(AppState.STOPPED)
    assert machine.state is AppState.STOPPED
    assert [change.current for change in machine.history] == [
        AppState.READY,
        AppState.STOPPING,
        AppState.STOPPED,
    ]


def test_restart_requires_initializing() -> None:
    machine = LifecycleStateMachine(initial=AppState.STOPPED)
    machine.transition(AppState.INITIALIZING)
    machine.transition(AppState.READY)
    assert machine.state is AppState.READY


def test_invalid_transition_is_rejected() -> None:
    machine = LifecycleStateMachine(initial=AppState.STOPPED)
    with pytest.raises(InvalidStateTransition) as excinfo:
        machine.transition(AppState.READY)
    assert excinfo.value.details == {"from": "stopped", "to": "ready"}
    assert machine.state is AppState.STOPPED


def test_fail_records_last_error() -> None:
    machine = LifecycleStateMachine()
    machine.fail("boom")
    assert machine.state is AppState.ERROR
    assert machine.last_error == "boom"
    machine.clear_error()
    assert machine.last_error is None
