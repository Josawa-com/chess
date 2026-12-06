"""Phase boundaries stay honest: no false success for browser, engine, or mouse."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from chess_ai.browser.chrome_connector import ChromeConnector
from chess_ai.contracts import ComponentState
from chess_ai.core.config import (
    BrowserSettings,
    EngineSettings,
    ExecutionSettings,
    Settings,
)
from chess_ai.engine.stockfish_engine import StockfishEngine
from chess_ai.errors import (
    BrowserNotRunningError,
    ChessAIError,
    ExecutionDeniedError,
)
from chess_ai.execution.mouse_controller import WindowsMouseController


async def test_browser_is_not_running_without_cdp(tmp_path: Path) -> None:
    settings = BrowserSettings(
        debug_port=9631,
        connection_timeout_seconds=0.2,
        request_timeout_seconds=0.2,
    )
    connector = ChromeConnector(settings, state_dir=tmp_path)
    status = await connector.status()
    assert status.state in {ComponentState.NOT_RUNNING, ComponentState.NOT_CONFIGURED}
    assert status.phase == 2


async def test_connect_without_running_chrome_is_explicit(tmp_path: Path) -> None:
    settings = BrowserSettings(
        debug_port=9632,
        connection_timeout_seconds=0.2,
        request_timeout_seconds=0.2,
    )
    connector = ChromeConnector(settings, state_dir=tmp_path)
    with pytest.raises(BrowserNotRunningError):
        await connector.connect()
    await connector.disconnect()


async def test_engine_reports_not_configured_without_verified_binary(
    tmp_path: Path,
) -> None:
    settings = EngineSettings(stockfish_path=tmp_path / "missing-stockfish.exe")
    status = await StockfishEngine(settings).status()
    assert status.state is ComponentState.NOT_CONFIGURED
    assert status.phase == 3


async def test_engine_analyze_fails_without_verified_binary(tmp_path: Path) -> None:
    settings = EngineSettings(stockfish_path=tmp_path / "missing-stockfish.exe")
    engine = StockfishEngine(settings)
    with pytest.raises(ChessAIError):
        await engine.analyze("8/8/8/8/8/8/8/K6k w - - 0 1")
    await engine.close()


async def test_disabled_mouse_cannot_move_the_cursor() -> None:
    mouse = WindowsMouseController(ExecutionSettings())
    with pytest.raises(ExecutionDeniedError):
        await mouse.move(10, 10)
    with pytest.raises(ExecutionDeniedError):
        await mouse.click(10, 10)
    with pytest.raises(ExecutionDeniedError):
        await mouse.drag(0, 0, 10, 10)


def test_unknown_configuration_field_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_SAFETY__EMERGENCY_STOP_ENABLED", "false")
    monkeypatch.setenv("CHESS_AI_SAFETY__TYPO_FIELD", "true")
    with pytest.raises(ValidationError):
        Settings()
