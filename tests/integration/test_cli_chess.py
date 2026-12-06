"""CLI tests for chess validation, real Stockfish, and browser board commands."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from typer.testing import CliRunner

from chess_ai.bootstrap import create_browser_connector
from chess_ai.cli.commands import app
from chess_ai.core.config import Settings
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.errors import StockfishNotFoundError
from tests.browser_support import (
    CHESS_FIXTURE_DIR,
    LocalFixtureServer,
    chrome_available,
    make_settings,
)

runner = CliRunner()
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def _require_engine() -> None:
    try:
        EngineLocator(Settings().engine).discover()
    except StockfishNotFoundError:
        pytest.skip("verified Stockfish binary not available")


def _require_chrome() -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")


def _set_env(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    assert settings.browser.user_data_dir is not None
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv(
        "CHESS_AI_BROWSER__USER_DATA_DIR", str(settings.browser.user_data_dir)
    )
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", str(settings.browser.debug_port))
    monkeypatch.setenv("CHESS_AI_BROWSER__HEADLESS", "true")
    monkeypatch.setenv("CHESS_AI_BROWSER__REQUEST_TIMEOUT_SECONDS", "1")
    monkeypatch.setenv("CHESS_AI_BROWSER__STARTUP_TIMEOUT_SECONDS", "25")
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")


async def _navigate(settings: Settings, url: str) -> None:
    connector = create_browser_connector(settings)
    try:
        await connector.connect()
        _, page = await connector.open_page()
        await page.goto(url, wait_until="domcontentloaded")
    finally:
        await connector.disconnect()


def test_board_commands_without_observation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    status = runner.invoke(app, ["board", "status"])
    assert status.exit_code == 0, status.output
    assert "No board observation" in status.output
    fen = runner.invoke(app, ["board", "fen"])
    assert fen.exit_code == 1
    assert "BOARD_NOT_AVAILABLE" in fen.output


def test_analyze_requires_exactly_one_source() -> None:
    result = runner.invoke(app, ["analyze"])
    assert result.exit_code == 2
    assert "exactly one" in result.output


def test_board_validate_cli() -> None:
    valid = runner.invoke(app, ["board", "validate", "--fen", START])
    assert valid.exit_code == 0, valid.output
    assert "Valid" in valid.output
    assert "KQkq" in valid.output

    invalid = runner.invoke(app, ["board", "validate", "--fen", "bad-fen"])
    assert invalid.exit_code == 1
    assert "no" in invalid.output.lower()


def test_engine_locate_and_test_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _require_engine()
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    located = runner.invoke(app, ["engine", "locate"])
    assert located.exit_code == 0, located.output
    assert "stockfish.exe" in located.output.lower()
    assert "SHA-256" in located.output

    tested = runner.invoke(app, ["engine", "test"])
    assert tested.exit_code == 0, tested.output
    assert "Stockfish" in tested.output
    assert "READY" in tested.output
    assert "Threads" in tested.output

    configured = runner.invoke(app, ["engine", "configure"])
    assert configured.exit_code == 0, configured.output
    assert "READY" in configured.output


def test_analyze_cli_real_engine(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _require_engine()
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    result = runner.invoke(
        app,
        [
            "analyze",
            "--fen",
            START,
            "--time",
            "0.5",
            "--multipv",
            "3",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Stockfish" in result.output
    assert "Best move" in result.output
    assert "Alternative lines" in result.output
    assert "Evaluation" in result.output


def test_analyze_pgn_and_file_cli(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _require_engine()
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    pgn = tmp_path / "game.pgn"
    pgn.write_text(
        """[Event "CLI"]
[Site "Local"]
[Date "2026.12.06"]
[Round "1"]
[White "A"]
[Black "B"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0
""",
        encoding="utf-8",
    )
    pgn_result = runner.invoke(app, ["analyze", "--pgn", str(pgn), "--time", "0.4"])
    assert pgn_result.exit_code == 0, pgn_result.output
    assert "Best move" in pgn_result.output

    fen_file = tmp_path / "position.fen"
    fen_file.write_text(START + "\n", encoding="utf-8")
    file_result = runner.invoke(app, ["analyze", "--file", str(fen_file), "--depth", "10"])
    assert file_result.exit_code == 0, file_result.output
    assert "FEN" in file_result.output


def test_board_observe_fen_and_reconcile_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_chrome()
    settings = make_settings(tmp_path)
    _set_env(monkeypatch, settings)
    try:
        with LocalFixtureServer(CHESS_FIXTURE_DIR) as server:
            launched = runner.invoke(app, ["browser", "launch"])
            assert launched.exit_code == 0, launched.output
            current = Settings()
            asyncio.run(_navigate(current, server.base_url + "/index.html?scenario=normal"))

            observed = runner.invoke(app, ["board", "observe"])
            assert observed.exit_code == 0, observed.output
            assert "COMPLETE" in observed.output
            assert "analysis_ready=True" in observed.output

            status = runner.invoke(app, ["board", "status"])
            assert status.exit_code == 0, status.output
            assert "COMPLETE" in status.output
            assert "analysis_ready=True" in status.output

            fen = runner.invoke(app, ["board", "fen"])
            assert fen.exit_code == 0, fen.output
            assert "rnbqkbnr/pppp1ppp" in fen.output

            asyncio.run(
                _navigate(current, server.base_url + "/index.html?scenario=desync")
            )
            reconciled = runner.invoke(app, ["board", "reconcile"])
            assert reconciled.exit_code == 2, reconciled.output
            assert "POSITION_DESYNC" in reconciled.output
    finally:
        stopped = runner.invoke(app, ["browser", "stop"])
        assert stopped.exit_code == 0
