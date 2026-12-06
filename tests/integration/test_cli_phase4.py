"""Fast Phase 4 CLI surface tests that do not execute a move."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from chess_ai.cli.commands import app
from chess_ai.execution.execution_store import ExecutionStore
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.safety.emergency_stop import EmergencyStop

pytestmark = [pytest.mark.integration]

runner = CliRunner()


def _require_desktop() -> None:
    if os.name != "nt":
        pytest.skip("BLOCKED: Windows desktop is required for monitor enumeration")
    try:
        if not ScreenCapture().list_monitors():
            pytest.skip("BLOCKED: no desktop monitors")
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"BLOCKED: screen capture unavailable: {exc}")


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "9538")


def test_perception_status_runs() -> None:
    _require_desktop()
    result = runner.invoke(app, ["perception", "status"])
    assert result.exit_code == 0, result.output
    assert "Monitors" in result.output
    assert "Theme" in result.output


def test_mouse_status_runs() -> None:
    _require_desktop()
    result = runner.invoke(app, ["mouse", "status"])
    assert result.exit_code == 0, result.output
    assert "DISABLED" in result.output


def test_execution_status_reports_disabled_by_default() -> None:
    _require_desktop()
    result = runner.invoke(app, ["execution", "status"])
    assert result.exit_code == 0, result.output
    assert "disabled" in result.output
    assert "30/min" in result.output


def test_execution_test_requires_enabled_mode() -> None:
    _require_desktop()
    result = runner.invoke(
        app,
        ["execution", "test", "--target", "local-fixture", "--uci", "e2e4"],
    )
    assert result.exit_code == 2
    assert "EXECUTION_DISABLED" in result.output


def test_execution_test_rejects_other_targets() -> None:
    _require_desktop()
    result = runner.invoke(
        app,
        ["execution", "test", "--target", "remote", "--uci", "e2e4"],
    )
    assert result.exit_code == 2
    assert "EXECUTION_DENIED" in result.output


def test_execution_verify_without_prior_result_fails() -> None:
    _require_desktop()
    result = runner.invoke(app, ["execution", "verify"])
    assert result.exit_code == 1
    assert "no previous execution result" in result.output


def test_perception_validate_without_calibration_fails() -> None:
    _require_desktop()
    result = runner.invoke(app, ["perception", "validate"])
    assert result.exit_code == 1
    assert "no calibration stored" in result.output


def test_execution_stop_and_reset_are_idempotent(tmp_path: Path) -> None:
    _require_desktop()
    stop = runner.invoke(app, ["execution", "stop"])
    assert stop.exit_code == 0, stop.output
    assert "engaged" in stop.output
    latch = EmergencyStop(tmp_path / "data" / "EMERGENCY_STOP").status()
    assert latch.engaged is True

    reset = runner.invoke(app, ["execution", "reset"])
    assert reset.exit_code == 0, reset.output
    assert "cleared" in reset.output
    latch = EmergencyStop(tmp_path / "data" / "EMERGENCY_STOP").status()
    assert latch.engaged is False


def test_execution_store_is_not_created_by_status(tmp_path: Path) -> None:
    _require_desktop()
    runner.invoke(app, ["execution", "status"])
    assert ExecutionStore(tmp_path / "data" / "last-execution.json").load() is None
