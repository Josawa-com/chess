"""Phase 6 headless long-run: 3 sessions, 100 observation/analysis cycles."""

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
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.observation_reconciler import reconcile
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.game.game_monitor import GameMonitor
from tests.browser_support import chrome_available, free_port
from tests.fixtures.chess_execution.server import FixtureServer

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.engine,
    pytest.mark.live_engine,
    pytest.mark.performance,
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
            "game": {
                "analysis_time_s": 0.05,
                "stable_interval_ms": 60,
                "observation_timeout_s": 8,
            },
        }
    )


async def test_three_sessions_one_hundred_cycles_headless(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    settings = _settings(tmp_path)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    fen_manager = FenManager(settings.chess)
    analysis = AnalysisManager(settings.engine)
    total_cycles = 0
    observation_times: list[float] = []
    analysis_times: list[float] = []
    try:
        tracemalloc.start()
        baseline_memory, _ = tracemalloc.get_traced_memory()
        for cycles in (34, 34, 32):
            await connector.launch()
            await connector.connect()
            tab_id, page = await connector.open_page()
            await page.goto(
                server.base_url + "/index.html",
                wait_until="networkidle",
            )
            await page.wait_for_function(
                "() => document.querySelectorAll('#board .square').length === 64"
            )
            monitor = GameMonitor(
                connector,
                adapter,
                settings.game,
                tab_id=tab_id,
            )
            await monitor.start()
            try:
                for _ in range(cycles):
                    started = time.perf_counter()
                    observation, snapshot = await monitor.stable_observation()
                    observation_times.append(time.perf_counter() - started)
                    assert observation.current_fen is not None
                    board = fen_manager.parse(observation.current_fen)
                    result = reconcile(
                        board=board,
                        observed_pieces=observation.piece_positions,
                        observed_side=observation.side_to_move,
                        observed_fen=observation.current_fen,
                        completeness=observation.observation_completeness,
                    )
                    assert result.verified is True
                    started = time.perf_counter()
                    bundle = await analysis.analyze_board(
                        board,
                        limit=SearchLimit(time_s=0.05),
                        multipv=1,
                    )
                    analysis_times.append(time.perf_counter() - started)
                    assert bundle.result.position_fen == board.fen()
                    assert snapshot.position_id
                    total_cycles += 1
                stats = monitor.observer_stats
                if stats is not None:
                    assert stats["queue_size"] == 0
                    assert stats["errors"] == 0
                assert monitor.running is True
            finally:
                await monitor.stop()
            assert await connector.inspect(tab_id) is not None
            await connector.disconnect()
            await asyncio.sleep(0.2)
        current_memory, peak_memory = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert total_cycles == 100
        health = await analysis.health()
        assert health.ready is True
        report = {
            "metric": "phase6_long_run_3_sessions_100_cycles",
            "sessions": 3,
            "cycles": total_cycles,
            "observation_mean_ms": round(mean(observation_times) * 1000, 2),
            "analysis_mean_ms": round(mean(analysis_times) * 1000, 2),
            "python_memory_delta_mb": round(
                (current_memory - baseline_memory) / (1024 * 1024),
                2,
            ),
            "python_peak_mb": round(peak_memory / (1024 * 1024), 2),
            "engine_ready": health.ready,
        }
        print(json.dumps(report))
        assert report["python_memory_delta_mb"] < 30
    finally:
        await analysis.close()
        await connector.disconnect()
        await connector.stop()
        server.stop()
