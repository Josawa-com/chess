"""Duplicate prevention, recovery, and interference unit tests."""

from __future__ import annotations

import pytest

from chess_ai.errors import DuplicateActionError
from chess_ai.game.game_models import (
    ExecutionAttempt,
    Interference,
    InterferenceKind,
    InterferenceSeverity,
    PositionStatus,
    RecoveryAction,
)
from chess_ai.game.idempotency import PendingActionRegistry, idempotency_key
from chess_ai.game.interference_detector import InterferenceDetector, SessionBaseline
from chess_ai.game.recovery_manager import RecoveryManager


def _attempt() -> ExecutionAttempt:
    return ExecutionAttempt(
        idempotency_key="s:pos:move",
        session_id="s",
        position_id="pos",
        move_uci="e2e4",
        status="EXECUTING",
    )


async def test_pending_action_registry_blocks_duplicate_and_uncertain_retry() -> None:
    registry = PendingActionRegistry()
    attempt = _attempt()
    await registry.reserve(attempt)
    with pytest.raises(DuplicateActionError):
        await registry.reserve(attempt)
    await registry.finish(
        attempt.idempotency_key,
        status="UNCERTAIN",
        delivered=True,
        verified=False,
    )
    with pytest.raises(DuplicateActionError):
        await registry.reserve(attempt)


async def test_failed_attempt_can_be_retried() -> None:
    registry = PendingActionRegistry()
    attempt = _attempt()
    await registry.reserve(attempt)
    await registry.finish(
        attempt.idempotency_key,
        status="FAILED",
        delivered=False,
        verified=False,
    )
    await registry.reserve(attempt)
    assert registry.get(attempt.idempotency_key) is not None


def test_idempotency_key_contains_session_position_and_move() -> None:
    assert idempotency_key("s", "p", "e2e4") == "s:p:e2e4"


def test_recovery_is_bounded() -> None:
    manager = RecoveryManager(max_retries=2)
    assert manager.decide(position_status=PositionStatus.POSITION_DESYNC) is RecoveryAction.RESYNC
    assert manager.decide(position_status=PositionStatus.POSITION_DESYNC) is RecoveryAction.RESYNC
    assert manager.decide(position_status=PositionStatus.POSITION_DESYNC) is RecoveryAction.STOP
    manager.reset()
    assert manager.decide() is RecoveryAction.CONTINUE


def test_browser_disconnect_is_stop() -> None:
    manager = RecoveryManager(max_retries=5)
    action = manager.decide(
        interferences=(
            Interference(
                kind=InterferenceKind.BROWSER_DISCONNECTED,
                severity=InterferenceSeverity.STOP,
            ),
        )
    )
    assert action is RecoveryAction.STOP


def test_interference_detector_flags_tab_navigation_zoom_and_stale_calibration() -> None:
    baseline = SessionBaseline(
        tab_id="tab-1",
        url="http://127.0.0.1:8765",
        viewport_width=1000,
        viewport_height=700,
        device_scale_factor=1.0,
        calibration_id="cal_1",
        monitor_id="monitor",
        position_id="pos_1",
    )
    found = InterferenceDetector().detect(
        baseline,
        tab_id="tab-2",
        url="http://127.0.0.1:9999",
        viewport_width=900,
        viewport_height=700,
        device_scale_factor=1.25,
        calibration_id="cal_2",
        monitor_id="other",
        position_id="pos_1",
    )
    kinds = {item.kind for item in found}
    assert InterferenceKind.TAB_CHANGED in kinds
    assert InterferenceKind.PAGE_NAVIGATED in kinds
    assert InterferenceKind.ZOOM_CHANGED in kinds
    assert InterferenceKind.CALIBRATION_STALE in kinds
    assert InterferenceKind.MONITOR_CHANGED in kinds


def test_cursor_movement_during_execution_is_a_warning() -> None:
    baseline = SessionBaseline(
        tab_id="tab",
        url="http://127.0.0.1",
        viewport_width=100,
        viewport_height=100,
        device_scale_factor=1.0,
        calibration_id=None,
        monitor_id=None,
        position_id=None,
    )
    found = InterferenceDetector().detect(
        baseline,
        tab_id="tab",
        url="http://127.0.0.1",
        viewport_width=100,
        viewport_height=100,
        device_scale_factor=1.0,
        calibration_id=None,
        monitor_id=None,
        position_id=None,
        during_execution=True,
        cursor=(20, 20),
        expected_cursor=(10, 10),
    )
    assert any(item.kind is InterferenceKind.MOUSE_MOVED for item in found)
    assert all(item.severity is not InterferenceSeverity.STOP for item in found)
