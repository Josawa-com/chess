"""Real 50-cycle stability evidence on the local Chrome fixture and Stockfish."""

from __future__ import annotations

import asyncio
import json
import os
import time
import tracemalloc
from pathlib import Path
from statistics import mean

import pytest

from chess_ai.bootstrap import create_browser_connector
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.observation_reconciler import reconcile
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.execution.mouse_diagnostics import (
    WindowsWindowInspector,
    activate_window,
)
from chess_ai.game.game_monitor import GameMonitor
from chess_ai.perception.screen_capture import ScreenCapture
from tests.browser_support import chrome_available, free_port
from tests.fixtures.chess_execution.server import FixtureServer

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.live_chrome,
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
            "game": {
                "analysis_time_s": 0.05,
                "stable_interval_ms": 60,
                "observation_timeout_s": 8,
            },
        }
    )


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * fraction)))
    return ordered[index]


async def test_fifty_real_observation_and_analysis_cycles(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    settings = _settings(tmp_path)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    fen_manager = FenManager(settings.chess)
    monitor: GameMonitor | None = None
    analysis = AnalysisManager(settings.engine)
    observation_times: list[float] = []
    analysis_times: list[float] = []
    try:
        await connector.launch()
        await connector.connect()
        tab_id, page = await connector.open_page()
        await page.goto(server.base_url + "/index.html", wait_until="networkidle")
        await page.bring_to_front()
        state = BrowserRegistry(settings.data_dir / "browser-state.json").load()
        if state is not None and state.pid is not None:
            window = WindowsWindowInspector().find_window_for_pid(state.pid)
            if window is not None:
                activate_window(window.hwnd)
        await asyncio.sleep(0.6)
        monitor = GameMonitor(
            connector,
            adapter,
            settings.game,
            tab_id=tab_id,
        )
        await monitor.start()
        positions: set[str] = set()
        tracemalloc.start()
        baseline_memory, _ = tracemalloc.get_traced_memory()
        for _ in range(50):
            started = time.perf_counter()
            observation, snapshot = await monitor.stable_observation()
            observation_times.append(time.perf_counter() - started)
            assert observation.current_fen is not None
            board = fen_manager.parse(observation.current_fen)
            reconciliation = reconcile(
                board=board,
                observed_pieces=observation.piece_positions,
                observed_side=observation.side_to_move,
                observed_fen=observation.current_fen,
                completeness=observation.observation_completeness,
            )
            assert reconciliation.verified is True
            started = time.perf_counter()
            bundle = await analysis.analyze_board(
                board,
                limit=SearchLimit(time_s=0.05),
                multipv=1,
            )
            analysis_times.append(time.perf_counter() - started)
            assert bundle.result.position_fen == board.fen()
            assert bundle.result.best_move_uci is not None
            positions.add(snapshot.position_id)
        current_memory, peak_memory = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert len(positions) == 1
        assert len(observation_times) == 50
        assert len(analysis_times) == 50
        assert await connector.inspect(tab_id) is not None
        report = {
            "metric": "phase5_50_cycle_stability",
            "cycles": 50,
            "unique_positions": len(positions),
            "observation_mean_ms": round(mean(observation_times) * 1000, 2),
            "observation_p95_ms": round(_percentile(observation_times, 0.95) * 1000, 2),
            "analysis_mean_ms": round(mean(analysis_times) * 1000, 2),
            "analysis_p95_ms": round(_percentile(analysis_times, 0.95) * 1000, 2),
            "python_memory_delta_mb": round(
                (current_memory - baseline_memory) / (1024 * 1024), 2
            ),
            "python_peak_mb": round(peak_memory / (1024 * 1024), 2),
        }
        print(json.dumps(report))
        assert report["python_memory_delta_mb"] < 30
    finally:
        if monitor is not None:
            await monitor.stop()
        await analysis.close()
        await connector.disconnect()
        await connector.stop()
        server.stop()
