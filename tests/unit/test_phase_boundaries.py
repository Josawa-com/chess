"""Phase boundaries stay honest: no browser, engine, or mouse action is faked."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from chess_ai.browser.chrome_connector import ChromeConnector
from chess_ai.contracts import ComponentState
from chess_ai.core.config import BrowserSettings, EngineSettings, Settings
from chess_ai.engine.stockfish_engine import StockfishEngine
from chess_ai.errors import FeatureNotAvailableError
from chess_ai.execution.mouse_controller import WindowsMouseController


async def test_browser_reports_not_configured_without_executable() -> None:
    connector = ChromeConnector(BrowserSettings())
    status = await connector.status()
    assert status.state is ComponentState.NOT_CONFIGURED
    assert status.phase == 2
    assert "not implemented in Phase 1" in status.detail


async def test_browser_reports_not_implemented_when_executable_exists(
    tmp_path: Path,
) -> None:
    executable = tmp_path / "chrome.exe"
    executable.write_bytes(b"not a real browser")
    connector = ChromeConnector(BrowserSettings(chrome_executable=executable))
    status = await connector.status()
    assert status.state is ComponentState.NOT_IMPLEMENTED
    assert status.details["chrome_executable"] == str(executable)


async def test_browser_connect_is_explicitly_unavailable() -> None:
    connector = ChromeConnector(BrowserSettings())
    with pytest.raises(FeatureNotAvailableError):
        await connector.connect()
    with pytest.raises(FeatureNotAvailableError):
        await connector.list_tabs()
    # Disconnect is safe because nothing was connected.
    await connector.disconnect()


async def test_engine_reports_not_configured_without_binary() -> None:
    status = await StockfishEngine(EngineSettings()).status()
    assert status.state is ComponentState.NOT_CONFIGURED
    assert status.phase == 3


async def test_engine_analyze_is_explicitly_unavailable() -> None:
    engine = StockfishEngine(EngineSettings())
    with pytest.raises(FeatureNotAvailableError):
        await engine.analyze("8/8/8/8/8/8/8/K6k w - - 0 1")
    await engine.close()


async def test_placeholder_mouse_cannot_move_the_cursor() -> None:
    mouse = WindowsMouseController()
    with pytest.raises(FeatureNotAvailableError):
        await mouse.move(10, 10)
    with pytest.raises(FeatureNotAvailableError):
        await mouse.click(10, 10)
    with pytest.raises(FeatureNotAvailableError):
        await mouse.drag(0, 0, 10, 10)


def test_unknown_configuration_field_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHESS_AI_SAFETY__EMERGENCY_STOP_ENABLED", "false")
    monkeypatch.setenv("CHESS_AI_SAFETY__TYPO_FIELD", "true")
    with pytest.raises(ValidationError):
        Settings()
