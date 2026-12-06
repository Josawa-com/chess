"""Real Stockfish UCI integration.

Skipped when no verified binary is available. When it runs, every claim below is
backed by a real engine process.
"""

from __future__ import annotations

import time

import chess
import pytest

from chess_ai.core.config import EngineSettings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.engine.engine_manager import EngineManager
from chess_ai.engine.engine_models import EngineState, SearchLimit
from chess_ai.engine.stockfish_engine import StockfishEngine
from chess_ai.errors import EngineTimeoutError, StockfishNotFoundError

pytestmark = [pytest.mark.integration, pytest.mark.engine, pytest.mark.live_engine]

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
MATE_IN_ONE = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
MATE_IN_TWO = "2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1"
CHECK = "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1"


def _settings() -> EngineSettings:
    return EngineSettings(
        threads=2,
        hash_mb=128,
        multipv=3,
        analysis_time_limit_seconds=0.5,
        analysis_depth=18,
    )


def _require_engine() -> None:
    try:
        EngineLocator(_settings()).discover()
    except StockfishNotFoundError:
        pytest.skip("verified Stockfish binary not available")


async def test_real_stockfish_handshake_options_and_analysis() -> None:
    _require_engine()
    manager = EngineManager(_settings())
    analysis = AnalysisManager(_settings(), manager=manager)
    health_before = await manager.health()
    assert health_before.ready is False
    started = time.perf_counter()
    try:
        info = await analysis.start()
        startup = time.perf_counter() - started
        assert info.name.startswith("Stockfish")
        assert info.author
        assert info.pid is not None
        names = {option.name for option in info.options}
        assert {"Threads", "Hash", "MultiPV", "UCI_ShowWDL"} <= names
        assert info.threads == 2
        assert info.hash_mb == 128
        health = await analysis.health()
        assert health.ready is True
        assert health.state is EngineState.READY

        bundle = await analysis.analyze_fen(
            START,
            limit=SearchLimit(time_s=0.5, depth=12),
            multipv=3,
        )
        result = bundle.result
        assert result.best_move_uci
        assert result.best_move_san
        assert result.depth and result.depth >= 8
        assert result.nodes and result.nodes > 0
        assert result.nodes_per_second and result.nodes_per_second > 0
        assert result.principal_variation
        assert len(result.multipv_lines) == 3
        assert all(line.move_san for line in result.multipv_lines)
        assert result.engine_name.startswith("Stockfish")

        mate = await analysis.analyze_fen(
            MATE_IN_ONE,
            limit=SearchLimit(time_s=0.5, depth=12),
        )
        assert mate.result.mate_in_white == 1
        assert mate.result.best_move_san == "Rd8#"

        mate2 = await analysis.analyze_fen(
            MATE_IN_TWO,
            limit=SearchLimit(time_s=0.8, depth=14),
        )
        assert mate2.result.mate_in_white == 2
        assert mate2.result.best_move_san is not None

        check_bundle = await analysis.analyze_fen(
            CHECK,
            limit=SearchLimit(time_s=0.3, depth=10),
        )
        assert check_bundle.result.check is True
        assert check_bundle.result.legal_moves > 0
        assert startup < 15.0
    finally:
        await analysis.close()
    assert manager.state is EngineState.STOPPED


async def test_real_stockfish_timeout_recovery_and_reuse() -> None:
    _require_engine()
    manager = EngineManager(_settings())
    analysis = AnalysisManager(_settings(), manager=manager)
    try:
        await analysis.start()
        pid = manager.pid
        with pytest.raises(EngineTimeoutError):
            await manager.analyse(
                chess.Board(),
                SearchLimit(time_s=2.0),
                multipv=1,
                timeout_s=0.05,
            )
        if manager.state is EngineState.ERROR:
            await manager.restart()
            pid = manager.pid
        bundle = await analysis.analyze_fen(
            START,
            limit=SearchLimit(time_s=0.3, depth=10),
        )
        assert bundle.result.best_move_uci
        assert manager.pid == pid
    finally:
        await analysis.close()


async def test_stockfish_facade_status_and_legacy_analysis() -> None:
    _require_engine()
    engine = StockfishEngine(_settings())
    try:
        status = await engine.status()
        assert status.phase == 3
        assert status.state.value in {"not_running", "available"}
        info = await engine.start()
        assert info.name.startswith("Stockfish")
        legacy = await engine.analyze(START, time_limit_s=0.4, depth=10)
        assert legacy.best_move_uci
        assert legacy.depth >= 8
        assert legacy.principal_variation
    finally:
        await engine.close()
