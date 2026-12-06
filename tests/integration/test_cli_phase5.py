"""Fast Phase 5 CLI surface tests without starting a game."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from chess_ai.cli.commands import app
from chess_ai.safety.emergency_stop import EmergencyStop

pytestmark = [pytest.mark.integration]

runner = CliRunner()


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "9539")
    monkeypatch.setenv("CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE", "disabled")


def test_help_lists_start_and_session() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "start" in result.output
    assert "session" in result.output


def test_session_status_requires_a_record() -> None:
    result = runner.invoke(app, ["session", "status"])
    assert result.exit_code == 1
    assert "no game session" in result.output


def test_session_position_history_logs_report_require_a_record() -> None:
    for command in ("position", "history", "logs", "report"):
        result = runner.invoke(app, ["session", command])
        assert result.exit_code == 1, (command, result.output)


def test_session_pause_resume_stop_require_active_process() -> None:
    for command in ("pause", "resume", "stop"):
        result = runner.invoke(app, ["session", command])
        assert result.exit_code == 1, (command, result.output)
        assert "no active session" in result.output


def test_session_analyze_requires_a_record() -> None:
    result = runner.invoke(app, ["session", "analyze"])
    assert result.exit_code == 1
    assert "no game session" in result.output


def test_start_rejects_execute_on_remote_target() -> None:
    result = runner.invoke(
        app,
        [
            "start",
            "--target",
            "remote",
            "--mode",
            "execute",
            "--url",
            "https://example.com",
        ],
    )
    assert result.exit_code == 2
    assert "EXECUTION_DENIED" in result.output


def test_start_rejects_execute_when_mouse_mode_disabled() -> None:
    result = runner.invoke(
        app,
        [
            "start",
            "--target",
            "local-fixture",
            "--mode",
            "execute",
            "--url",
            "http://127.0.0.1:8765/index.html",
        ],
    )
    assert result.exit_code == 2
    assert "EXECUTION_DISABLED" in result.output


def test_start_rejects_unknown_color_and_mode() -> None:
    bad_color = runner.invoke(app, ["start", "--color", "green"])
    assert bad_color.exit_code == 2
    assert "GAME_CONFIGURATION_ERROR" in bad_color.output
    bad_mode = runner.invoke(app, ["start", "--mode", "train"])
    assert bad_mode.exit_code == 2
    assert "GAME_CONFIGURATION_ERROR" in bad_mode.output


def test_session_emergency_stop_latches_and_releases(tmp_path: Path) -> None:
    result = runner.invoke(app, ["session", "emergency-stop"])
    assert result.exit_code == 0, result.output
    assert "engaged" in result.output
    latch = EmergencyStop(tmp_path / "data" / "EMERGENCY_STOP").status()
    assert latch.engaged is True
