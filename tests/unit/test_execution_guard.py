"""Execution guard and permission tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.core.config import Settings
from chess_ai.errors import EmergencyStopActiveError, ExecutionBlockedError
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from chess_ai.safety.permission_manager import PermissionManager, PermissionScope


def _settings(tmp_path: Path, mode: str = "disabled") -> Settings:
    return Settings.model_validate(
        {"data_dir": tmp_path / "data", "execution": {"mouse_execution_mode": mode}}
    )


def test_disabled_execution_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    guard = ExecutionGuard(settings, EmergencyStop(settings.emergency_stop_path))
    decision = guard.evaluate("mouse click")
    assert decision.allowed is False
    assert decision.code == "execution_disabled"


def test_enabled_execution_is_still_blocked_in_phase_one(tmp_path: Path) -> None:
    settings = _settings(tmp_path, "enabled")
    guard = ExecutionGuard(settings, EmergencyStop(settings.emergency_stop_path))
    decision = guard.evaluate("mouse click")
    assert decision.allowed is False
    assert decision.code == "not_implemented"
    with pytest.raises(ExecutionBlockedError):
        guard.require("mouse click")


def test_dry_run_never_authorizes_system_input(tmp_path: Path) -> None:
    settings = _settings(tmp_path, "dry_run")
    guard = ExecutionGuard(settings, EmergencyStop(settings.emergency_stop_path))
    decision = guard.evaluate("move executor")
    assert decision.allowed is True
    assert decision.code == "dry_run_only"


def test_emergency_stop_blocks_all_execution(tmp_path: Path) -> None:
    settings = _settings(tmp_path, "enabled")
    stop = EmergencyStop(settings.emergency_stop_path)
    stop.engage("test")
    guard = ExecutionGuard(settings, stop)
    decision = guard.evaluate("mouse click")
    assert decision.allowed is False
    assert decision.code == "emergency_stop_active"
    with pytest.raises(EmergencyStopActiveError):
        guard.require("mouse click")


def test_permission_scopes_follow_execution_configuration(tmp_path: Path) -> None:
    disabled = PermissionManager(_settings(tmp_path, "disabled"))
    assert disabled.is_granted(PermissionScope.OBSERVE)
    assert disabled.is_granted(PermissionScope.ANALYZE)
    assert not disabled.is_granted(PermissionScope.EXECUTE_MOUSE)

    enabled = PermissionManager(_settings(tmp_path, "enabled"))
    assert enabled.is_granted(PermissionScope.EXECUTE_MOUSE)
    assert PermissionScope.EXECUTE_MOUSE in enabled.granted_scopes()
