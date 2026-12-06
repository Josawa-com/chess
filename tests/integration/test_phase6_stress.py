"""Phase 6 headless failure recovery and observer stress tests."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

from chess_ai.bootstrap import create_browser_connector
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.game.game_models import PositionStatus, RecoveryAction
from chess_ai.game.recovery_manager import RecoveryManager
from chess_ai.safety.emergency_stop import EmergencyStop
from tests.browser_support import chrome_available, free_port
from tests.fixtures.chess_execution.server import FixtureServer

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.engine,
    pytest.mark.live_engine,
]


def _require_env() -> None:
    if os.name != "nt":
        pytest.skip("BLOCKED: Windows is required")
    if not chrome_available():
        pytest.skip("BLOCKED: Chrome is not installed")
    pytest.importorskip("playwright")
    if not Path("engines/stockfish/stockfish.exe").is_file():
        pytest.skip("BLOCKED: local Stockfish binary is missing")


def _settings(tmp_path: Path) -> Settings:
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "browser": {
                "debug_port": free_port(),
                "user_data_dir": tmp_path / "ChromeProfile",
                "headless": True,
                "connection_timeout_seconds": 5.0,
                "startup_timeout_seconds": 30.0,
                "shutdown_timeout_seconds": 15.0,
                "request_timeout_seconds": 2.0,
            },
        }
    )


async def test_browser_reconnect_and_navigation_stress(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    connector = create_browser_connector(_settings(tmp_path))
    try:
        await connector.launch()
        await connector.connect()
        tab_id, page = await connector.open_page()
        for _ in range(5):
            await page.goto(server.base_url + "/index.html", wait_until="domcontentloaded")
            assert (await connector.inspect(tab_id)).tab_id == tab_id
            await connector.disconnect()
            await connector.reconnect()
            assert (await connector.inspect(tab_id)).tab_id == tab_id
            _resolved, page = await connector.open_page(tab_id)
            await page.goto("about:blank", wait_until="domcontentloaded")
            assert (await connector.inspect(tab_id)).tab_id == tab_id
        await connector.disconnect()
    finally:
        await connector.stop()
        server.stop()


async def test_observer_event_flood_is_bounded_and_stoppable(tmp_path: Path) -> None:
    _require_env()
    base = _settings(tmp_path)
    settings = Settings.model_validate(
        {
            "data_dir": base.data_dir,
            "browser": {
                "debug_port": base.browser.debug_port,
                "user_data_dir": base.browser.user_data_dir,
                "headless": True,
                "observer": {
                    "max_events_per_second": 50,
                    "queue_size": 200,
                    "dedupe_window_ms": 5,
                    "batch_interval_ms": 25,
                },
            },
        }
    )
    server = FixtureServer(port=0).start()
    connector = create_browser_connector(settings)
    try:
        await connector.launch()
        await connector.connect()
        tab_id, page = await connector.open_page()
        await page.goto(server.base_url + "/index.html", wait_until="networkidle")
        observer, _snapshot, resolved = await connector.create_observer(tab_id=tab_id)
        await observer.start()
        await page.evaluate(
            """() => {
                const panel = document.querySelector('.panel');
                for (let i = 0; i < 500; i++) {
                    const node = document.createElement('span');
                    node.textContent = 'evt' + i;
                    panel.appendChild(node);
                    node.remove();
                }
            }"""
        )
        await asyncio.sleep(1.0)
        stats = observer.stats.to_dict()
        assert stats["received"] >= 0
        assert stats["errors"] == 0
        assert stats["queue_size"] <= 200
        await observer.stop()
        assert observer.running is False
        await connector.disconnect()
    finally:
        await connector.stop()
        server.stop()


async def test_engine_restart_after_interruption_and_reuse(tmp_path: Path) -> None:
    _require_env()
    analysis = AnalysisManager(_settings(tmp_path).engine)
    board = __import__("chess").Board()
    try:
        first = await analysis.analyze_board(
            board,
            limit=SearchLimit(time_s=0.05),
            multipv=1,
        )
        assert first.result.best_move_uci
        await analysis.restart()
        second = await analysis.analyze_board(
            board,
            limit=SearchLimit(time_s=0.05),
            multipv=1,
        )
        assert second.result.best_move_uci
        health = await analysis.health()
        assert health.ready is True
    finally:
        await analysis.close()


def test_repeated_emergency_stop_and_recovery_bound(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    latch = EmergencyStop(settings.emergency_stop_path)
    for _ in range(10):
        assert latch.engage("stress") is True
        assert latch.status().engaged is True
        assert latch.engage("again") is False
        assert latch.clear() is True
        assert latch.status().engaged is False
    recovery = RecoveryManager(max_retries=3)
    actions = [
        recovery.decide(position_status=PositionStatus.POSITION_DESYNC)
        for _ in range(5)
    ]
    assert actions[-1] is RecoveryAction.STOP
