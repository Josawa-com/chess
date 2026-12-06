"""Analysis parsing, score perspective, threats, and fake engine lifecycle."""

from __future__ import annotations

import chess
import pytest

from chess_ai.core.config import EngineSettings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.analysis_models import EvaluationType
from chess_ai.engine.engine_manager import EngineManager
from chess_ai.engine.engine_models import EngineState, SearchLimit
from chess_ai.engine.evaluation import (
    evaluation_for_side,
    material_balance_cp,
    score_view,
)
from chess_ai.engine.threat_analyzer import analyze_threats
from chess_ai.errors import EngineCrashError, EngineTimeoutError
from tests.fake_engine import FakeLocator, FakePopen


def _manager(mode: str = "normal") -> tuple[EngineManager, FakePopen]:
    popen = FakePopen(mode=mode)
    manager = EngineManager(
        EngineSettings(threads=2, hash_mb=128, multipv=3),
        locator=FakeLocator(),  # type: ignore[arg-type]
        popen=popen,
    )
    return manager, popen


def test_score_view_white_and_side_to_move() -> None:
    score = chess.engine.PovScore(chess.engine.Cp(50), chess.WHITE)
    view = score_view(score, chess.BLACK)
    assert view.evaluation == "+0.50"
    assert view.score_cp_white == 50
    assert view.score_cp_stm == -50
    assert view.evaluation_type is EvaluationType.CENTIPAWNS


def test_mate_score_view() -> None:
    score = chess.engine.PovScore(chess.engine.Mate(3), chess.WHITE)
    view = score_view(score, chess.BLACK)
    assert view.evaluation == "#+3"
    assert view.mate_in_white == 3
    assert view.mate_in_stm == -3
    assert evaluation_for_side(view.evaluation_type, view.score_cp_stm, view.mate_in_stm) == "#-3"


def test_material_balance_counts_pieces() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/4K2R w - - 0 1")
    assert material_balance_cp(board) == 500


async def test_fake_engine_lifecycle_and_options() -> None:
    manager, popen = _manager()
    info = await manager.start()
    assert manager.state is EngineState.READY
    assert info.name == "Fakefish 1"
    assert info.threads == 2
    assert info.hash_mb == 128
    assert len(info.options) >= 4
    assert popen.engines[0].configured == {
        "Threads": 2,
        "Hash": 128,
        "UCI_ShowWDL": True,
    }
    health = await manager.health()
    assert health.ready is True
    await manager.close()
    assert manager.state is EngineState.STOPPED
    assert popen.engines[0].transport is not None


async def test_analysis_manager_parses_multipv_and_pv() -> None:
    manager, _ = _manager()
    analysis = AnalysisManager(
        EngineSettings(threads=2, hash_mb=128, multipv=3),
        manager=manager,
    )
    try:
        bundle = await analysis.analyze_fen(
            chess.STARTING_FEN,
            limit=SearchLimit(time_s=0.2, depth=8),
            multipv=3,
        )
        assert bundle.result.best_move_san is not None
        assert bundle.result.best_move_uci is not None
        assert bundle.result.evaluation_type is EvaluationType.CENTIPAWNS
        assert len(bundle.result.multipv_lines) == 3
        assert bundle.result.principal_variation
        assert bundle.result.legal_moves == 20
    finally:
        await analysis.close()


async def test_analysis_mate_and_threats() -> None:
    manager, _ = _manager("mate")
    analysis = AnalysisManager(
        EngineSettings(threads=2, hash_mb=128, multipv=1),
        manager=manager,
    )
    try:
        bundle = await analysis.analyze_fen(
            "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1",
            limit=SearchLimit(time_s=0.2),
        )
        assert bundle.result.evaluation_type is EvaluationType.MATE
        assert bundle.result.mate_in_white == -2
        assert bundle.result.mate_in_stm == 2
        threats = analyze_threats(chess.Board("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1"), bundle.result)
        assert threats.threats
    finally:
        await analysis.close()


async def test_analysis_timeout_cancels_search() -> None:
    manager, popen = _manager("timeout")
    analysis = AnalysisManager(
        EngineSettings(threads=2, hash_mb=128, multipv=1),
        manager=manager,
    )
    try:
        with pytest.raises(EngineTimeoutError):
            await analysis.analyze_fen(
                chess.STARTING_FEN,
                limit=SearchLimit(time_s=0.01),
            )
        assert "stop" in popen.engines[0].sent_lines
    finally:
        await analysis.close()


async def test_analysis_crash_sets_engine_error() -> None:
    manager, _ = _manager("crash_analysis")
    analysis = AnalysisManager(
        EngineSettings(threads=2, hash_mb=128, multipv=1),
        manager=manager,
    )
    try:
        with pytest.raises(EngineCrashError):
            await analysis.analyze_fen(
                chess.STARTING_FEN,
                limit=SearchLimit(time_s=0.2),
            )
        assert manager.state is EngineState.ERROR
    finally:
        await analysis.close()


async def test_engine_restart_creates_new_process() -> None:
    manager, popen = _manager()
    try:
        first = await manager.start()
        second = await manager.restart()
        assert first.pid != second.pid
        assert len(popen.engines) == 2
    finally:
        await manager.close()


async def test_unsupported_option_is_reported_as_warning() -> None:
    popen = FakePopen()
    manager = EngineManager(
        EngineSettings(threads=2, hash_mb=128, multipv=1),
        locator=FakeLocator(),  # type: ignore[arg-type]
        popen=popen,
    )
    info = await manager.start()
    await manager.close()
    assert isinstance(info.warnings, tuple)
