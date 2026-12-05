"""Emergency-stop latch tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.errors import EmergencyStopActiveError
from chess_ai.safety.emergency_stop import EmergencyStop


def test_engage_creates_latch_and_is_cross_instance_visible(tmp_path: Path) -> None:
    path = tmp_path / "EMERGENCY_STOP"
    first = EmergencyStop(path)
    assert first.status().engaged is False
    assert first.engage("test") is True

    second = EmergencyStop(path)
    status = second.status()
    assert status.engaged is True
    assert status.reason == "test"
    assert status.path == path


def test_engage_is_idempotent_and_preserves_first_reason(tmp_path: Path) -> None:
    stop = EmergencyStop(tmp_path / "latch")
    assert stop.engage("a") is True
    assert stop.engage("b") is False
    assert stop.status().reason == "a"


def test_clear_removes_latch(tmp_path: Path) -> None:
    stop = EmergencyStop(tmp_path / "latch")
    stop.engage()
    assert stop.clear() is True
    assert stop.status().engaged is False
    assert stop.clear() is False


def test_malformed_latch_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "latch"
    path.write_text("{not-json", encoding="utf-8")
    status = EmergencyStop(path).status()
    assert status.engaged is True
    assert status.fail_closed is True
    assert status.reason == "invalid_emergency_latch"


def test_assert_clear_raises_when_engaged(tmp_path: Path) -> None:
    stop = EmergencyStop(tmp_path / "latch")
    stop.engage("manual")
    with pytest.raises(EmergencyStopActiveError) as excinfo:
        stop.assert_clear()
    assert excinfo.value.code == "emergency_stop_active"
