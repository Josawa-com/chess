"""End-to-end CLI tests through Typer's runner."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from chess_ai.cli.commands import app
from chess_ai.core.config import Settings

runner = CliRunner()


@pytest.fixture(autouse=True)
def _data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "9537")


def test_help_lists_phase_one_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in (
        "info",
        "doctor",
        "config",
        "browser",
        "engine",
        "board",
        "perception",
        "mouse",
        "execution",
        "session",
        "start",
        "stop",
    ):
        assert command in result.output


def test_version_option() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "0.5.0" in result.output


def test_info_is_honest() -> None:
    result = runner.invoke(app, ["info"])
    assert result.exit_code == 0, result.output
    assert "Phase 5" in result.output
    assert "Chrome/CDP" in result.output
    assert "Stockfish" in result.output


def test_config_show() -> None:
    result = runner.invoke(app, ["config", "show"])
    assert result.exit_code == 0, result.output
    assert "mouse_execution_mode" in result.output
    assert "disabled" in result.output
    assert "127.0.0.1" in result.output


def test_config_show_json() -> None:
    result = runner.invoke(app, ["config", "show", "--json"])
    assert result.exit_code == 0, result.output
    assert '"browser"' in result.output
    assert '"debug_port": 9537' in result.output


def test_browser_status_does_not_claim_connection() -> None:
    result = runner.invoke(app, ["browser", "status"])
    assert result.exit_code == 0, result.output
    assert "Chrome / CDP" in result.output
    assert "CDP reachable" in result.output
    assert "no" in result.output.lower()
    assert "Run 'chess-ai browser launch'" in result.output


def test_engine_status_does_not_claim_engine_start() -> None:
    result = runner.invoke(app, ["engine", "status"])
    assert result.exit_code == 0, result.output
    assert "NOT_RUNNING" in result.output or "NOT_CONFIGURED" in result.output
    assert "persistent engine process starts only" in result.output


def test_doctor_runs_real_checks() -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "Health checks" in result.output
    assert "PASS" in result.output
    assert "WARN" in result.output
    assert "RESULT: PASS" in result.output


def test_stop_engages_persisted_latch() -> None:
    result = runner.invoke(app, ["stop", "--reason", "cli-test"])
    assert result.exit_code == 0, result.output
    assert "cli-test" in result.output
    settings = Settings()
    assert settings.emergency_stop_path.is_file()


def test_invalid_configuration_exits_nonzero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "bad")
    result = runner.invoke(app, ["browser", "status"])
    assert result.exit_code == 2
    assert "CONFIGURATION_ERROR" in result.output


def test_browser_stop_without_managed_state_is_safe() -> None:
    result = runner.invoke(app, ["browser", "stop"])
    assert result.exit_code == 0, result.output
    assert "no managed browser state" in result.output


def test_browser_disconnect_without_browser_is_safe() -> None:
    result = runner.invoke(app, ["browser", "disconnect"])
    assert result.exit_code == 0, result.output
    assert "Chrome is left running" in result.output


def test_browser_tabs_without_browser_is_actionable() -> None:
    result = runner.invoke(app, ["browser", "tabs"])
    assert result.exit_code == 1
    assert "BROWSER_NOT_RUNNING" in result.output
    assert "remote debugging" in result.output


def test_observe_stats_without_state() -> None:
    result = runner.invoke(app, ["browser", "observe", "--stats"])
    assert result.exit_code == 0, result.output
    assert "No observer state exists" in result.output


def test_observe_stop_request() -> None:
    result = runner.invoke(app, ["browser", "observe", "--stop"])
    assert result.exit_code == 0, result.output
    assert "Stop requested" in result.output


def test_observe_stats_and_stop_are_mutually_exclusive() -> None:
    result = runner.invoke(app, ["browser", "observe", "--stats", "--stop"])
    assert result.exit_code == 2
    assert "either --stats or --stop" in result.output
