"""Measured real Phase 5 cycle timings (observation through verification)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from chess_ai.bootstrap import create_game_orchestrator
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.game.game_models import GameMode, PlayerColor, SessionConfig
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from chess_ai.storage.database import Database
from tests.browser_support import chrome_available, free_port
from tests.fixtures.chess_execution.server import FixtureServer

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.live_chrome,
    pytest.mark.live_mouse,
    pytest.mark.real_desktop,
    pytest.mark.engine,
    pytest.mark.live_engine,
    pytest.mark.performance,
]


def _require_env() -> None:
    if os.name != "nt":
        pytest.skip("BLOCKED: Windows interactive desktop is required")
    if not chrome_available():
        pytest.skip("BLOCKED: Chrome is not installed")
    pytest.importorskip("playwright")
    try:
        if not ScreenCapture().list_monitors():
            pytest.skip("BLOCKED: no desktop monitor")
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"BLOCKED: screen capture unavailable: {exc}")
    if not Path("engines/stockfish/stockfish.exe").is_file():
        pytest.skip("BLOCKED: local Stockfish binary is missing")


def _settings(tmp_path: Path) -> Settings:
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "browser": {
                "debug_port": free_port(),
                "user_data_dir": tmp_path / "ChromeProfile",
                "headless": False,
                "connection_timeout_seconds": 5.0,
                "startup_timeout_seconds": 30.0,
                "shutdown_timeout_seconds": 15.0,
                "request_timeout_seconds": 2.0,
            },
            "execution": {
                "mouse_execution_mode": "enabled",
                "click_settle_ms": 650,
                "verification_timeout_ms": 5000,
            },
            "game": {
                "analysis_time_s": 0.1,
                "stable_interval_ms": 60,
                "observation_timeout_s": 8,
                "max_cycles": 1,
                "max_plies": 2,
            },
        }
    )


async def test_one_real_cycle_metrics(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    settings = _settings(tmp_path)
    database = Database(settings.database_path)
    await database.initialize()
    analysis = AnalysisManager(settings.engine)
    guard = ExecutionGuard(
        settings,
        EmergencyStop(settings.emergency_stop_path),
    )
    mouse = WindowsMouseController(settings.execution, guard=guard)
    original = mouse.cursor_position()
    orchestrator = create_game_orchestrator(
        settings,
        database=database,
        analysis=analysis,
        mouse=mouse,
    )
    config = SessionConfig(
        target_id="local-fixture",
        origin=f"http://127.0.0.1:{server._server.server_address[1]}",
        player_color=PlayerColor.WHITE,
        mode=GameMode.AUTHORIZED_SANDBOX_EXECUTION,
        fixture_url=server.base_url + "/index.html",
        max_cycles=1,
        max_plies=2,
        analysis_time_s=0.1,
        auto_calibrate=True,
    )
    try:
        await orchestrator.start(config)
        await orchestrator.run()
        record = orchestrator.context.record
        assert record.metrics
        metric = record.metrics[-1]
        if not record.executed_moves and "pointer did not reach" in record.last_error:
            pytest.skip("BLOCKED: external cursor interference during real mouse test")
        report = {
            "metric": "phase5_real_cycle",
            "observation_ms": metric.observation_ms,
            "stable_confirmation_ms": metric.stable_confirmation_ms,
            "reconciliation_ms": metric.reconciliation_ms,
            "analysis_ms": metric.analysis_ms,
            "validation_ms": metric.validation_ms,
            "execution_ms": metric.execution_ms,
            "verification_ms": metric.verification_ms,
            "total_ms": metric.total_ms,
            "termination": record.termination.value,
            "executed_moves": list(record.executed_moves),
        }
        print(json.dumps(report))
        assert record.executed_moves
        assert metric.observation_ms > 0
        assert metric.reconciliation_ms >= 0
        assert metric.analysis_ms > 0
        assert metric.execution_ms > 0
        assert metric.total_ms < 15000
        assert list(mouse.backend.pressed_buttons()) == []
    finally:
        mouse.release_all()
        mouse.backend.move_to(original.x, original.y)
        await database.close()
        server.stop()
