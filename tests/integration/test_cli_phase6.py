"""Phase 6 CLI tools: config, database, diagnostics, logs, benchmark."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from chess_ai.cli.commands import app

pytestmark = [pytest.mark.integration]

runner = CliRunner()


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", "9540")
    monkeypatch.setenv("CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE", "disabled")


def test_config_validate() -> None:
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 0, result.output
    assert "Configuration valid" in result.output


def test_database_status_verify_and_backup(tmp_path: Path) -> None:
    status = runner.invoke(app, ["database", "status", "--json"])
    assert status.exit_code == 0, status.output
    payload = json.loads(status.output)
    assert payload["ok"] is True
    assert payload["schema_version"] == 2

    verify = runner.invoke(app, ["database", "verify"])
    assert verify.exit_code == 0, verify.output
    assert '"ok": true' in verify.output.lower()

    backup_path = tmp_path / "backup" / "chess.db"
    backup = runner.invoke(
        app,
        ["database", "backup", "--output", str(backup_path)],
    )
    assert backup.exit_code == 0, backup.output
    assert backup_path.is_file()


def test_diagnostics_is_privacy_safe() -> None:
    result = runner.invoke(app, ["diagnostics"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["version"] == "1.1.0"
    assert payload["phase"] == 6
    assert payload["database"]["ok"] is True
    text = result.output.lower()
    for forbidden in ("password", "cookie", "authorization:", "token"):
        assert forbidden not in text


def test_logs_tail(tmp_path: Path) -> None:
    log_dir = tmp_path / "data" / "logs"
    log_dir.mkdir(parents=True)
    (log_dir / "chess-ai.log").write_text(
        "one\ntwo\nthree\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["logs", "--lines", "2"])
    assert result.exit_code == 0, result.output
    assert "two" in result.output
    assert "three" in result.output
    assert "one" not in result.output


def test_component_benchmark_writes_json_and_csv(tmp_path: Path) -> None:
    destination = tmp_path / "bench" / "result.json"
    result = runner.invoke(
        app,
        [
            "benchmark",
            "--cycles",
            "2",
            "--no-live",
            "--output",
            str(destination),
        ],
    )
    assert result.exit_code == 0, result.output
    assert destination.is_file()
    assert destination.with_suffix(".csv").is_file()
    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert payload["system"]["python"]
    assert "synthetic_board_detection" in payload["summaries"]
    assert payload["summaries"]["synthetic_board_detection"]["count"] == 2


def test_benchmark_execute_requires_enabled_mouse_mode() -> None:
    result = runner.invoke(app, ["benchmark", "--cycles", "1", "--execute", "--no-live"])
    assert result.exit_code == 2
    assert "EXECUTION_DISABLED" in result.output
