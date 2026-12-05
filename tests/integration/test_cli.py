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


def test_help_lists_phase_one_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("info", "doctor", "config", "browser", "engine", "stop"):
        assert command in result.output


def test_version_option() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_info_is_honest() -> None:
    result = runner.invoke(app, ["info"])
    assert result.exit_code == 0, result.output
    assert "Phase 1" in result.output
    assert "Phase 2" in result.output
    assert "NOT_CONFIGURED" in result.output
    assert "does not launch Chrome" in result.output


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
    assert '"debug_port": 9222' in result.output


def test_browser_status_does_not_claim_connection() -> None:
    result = runner.invoke(app, ["browser", "status"])
    assert result.exit_code == 0, result.output
    assert "NOT_CONFIGURED" in result.output
    assert "No browser was launched" in result.output
    assert "CONNECTED" not in result.output


def test_engine_status_does_not_claim_engine_start() -> None:
    result = runner.invoke(app, ["engine", "status"])
    assert result.exit_code == 0, result.output
    assert "NOT_CONFIGURED" in result.output
    assert "No engine process was started" in result.output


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
