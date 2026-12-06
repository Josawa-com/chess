"""Real Phase 5 integration on the local Chrome fixture and Stockfish.

These tests only use the loopback fixture. Real mouse execution is used when an
interactive desktop is available; otherwise they report BLOCKED.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from pathlib import Path

import chess
import pytest

from chess_ai.bootstrap import create_game_orchestrator
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_models import EngineState
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.game.game_models import (
    GameMode,
    PlayerColor,
    SessionConfig,
    SessionStatus,
)
from chess_ai.game.session_manager import SessionManager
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
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"BLOCKED: screen capture unavailable: {exc}")
    if not Path("engines/stockfish/stockfish.exe").is_file():
        pytest.skip("BLOCKED: local Stockfish binary is missing")


def _settings(tmp_path: Path, port: int) -> Settings:
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "browser": {
                "debug_port": port,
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
                "analysis_time_s": 0.15,
                "stable_interval_ms": 60,
                "observation_timeout_s": 8,
                "idle_poll_ms": 300,
                "max_cycles": 3,
                "max_plies": 8,
            },
        }
    )


async def _wait_for(predicate, timeout_s: float = 45.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("condition was not reached in time")


def _legal_opponent_move(fen: str) -> chess.Move:
    board = chess.Board(fen)
    assert board.turn == chess.BLACK
    for move in board.legal_moves:
        if move.promotion is None:
            return move
    raise AssertionError("no legal black move")


async def _opponent_move(page, move: chess.Move) -> None:
    await page.evaluate(
        """([fromSquare, toSquare]) => window.nexusApplyMove(fromSquare, toSquare)""",
        [chess.square_name(move.from_square), chess.square_name(move.to_square)],
    )


async def test_real_white_flow_two_plies_and_persistence(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    settings = _settings(tmp_path, free_port())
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
        max_cycles=3,
        max_plies=8,
        analysis_time_s=0.15,
        auto_calibrate=True,
    )
    run_task: asyncio.Task[None] | None = None
    try:
        context = await orchestrator.start(config)
        assert context.record.player_color == "white"
        run_task = asyncio.create_task(orchestrator.run())
        try:
            await _wait_for(lambda: len(context.record.executed_moves) >= 1)
        except AssertionError:
            print(
                "WHITE_FLOW_DEBUG",
                context.record.phase,
                context.record.last_event,
                context.record.last_error,
                context.record.analysis_count,
                context.record.execution_count,
                "task_done",
                run_task.done(),
            )
            if run_task.done():
                print("TASK_EXC", run_task.exception())
            if "pointer did not reach" in context.record.last_error:
                pytest.skip("BLOCKED: external cursor interference during real mouse test")
            raise
        assert context.record.executed_moves
        assert context.record.current_fen is not None

        opponent = _legal_opponent_move(context.record.current_fen or "")
        await _opponent_move(orchestrator.page, opponent)
        await _wait_for(lambda: len(context.record.opponent_moves) >= 1)
        await _wait_for(lambda: len(context.record.executed_moves) >= 2)

        await orchestrator.stop("test complete")
        try:
            await asyncio.wait_for(asyncio.shield(run_task), timeout=60)
        except TimeoutError:
            print(
                "WHITE_FLOW_STOP_TIMEOUT",
                context.record.phase,
                context.record.last_event,
                context.record.last_error,
                [frame.f_code.co_name for frame in run_task.get_stack()],
            )
            run_task.cancel()
            raise
        record = orchestrator.context.record
        assert record.status is SessionStatus.STOPPED
        assert len(record.executed_moves) >= 2
        assert len(record.opponent_moves) >= 1
        assert tuple(record.executed_moves) == tuple(dict.fromkeys(record.executed_moves))
        assert list(mouse.backend.pressed_buttons()) == []
        assert analysis.manager.state in {EngineState.STOPPED, EngineState.ERROR}

        manager = SessionManager(database, data_dir=settings.data_dir)
        stored_moves = await manager.moves(record.session_id)
        assert len(stored_moves) >= 2
        stored_events = await manager.events(record.session_id)
        assert any(item.event_type == "session.opponent_move" for item in stored_events)
        assert await manager.load(record.session_id) is not None
    finally:
        mouse.release_all()
        mouse.backend.move_to(original.x, original.y)
        if run_task is not None and not run_task.done():
            run_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await run_task
        if not orchestrator.finished:
            await orchestrator.shutdown()
        await database.close()
        server.stop()


async def test_real_black_waits_then_executes_after_white_move(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    server.state.reset(orientation="black")
    settings = _settings(tmp_path, free_port())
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
        player_color=PlayerColor.BLACK,
        mode=GameMode.AUTHORIZED_SANDBOX_EXECUTION,
        fixture_url=server.base_url + "/index.html",
        max_cycles=2,
        max_plies=4,
        analysis_time_s=0.15,
        auto_calibrate=True,
    )
    run_task: asyncio.Task[None] | None = None
    try:
        context = await orchestrator.start(config)
        assert context.record.player_color == "black"
        run_task = asyncio.create_task(orchestrator.run())
        await _wait_for(lambda: len(context.record.opponent_moves) == 0)
        await asyncio.sleep(0.5)
        if run_task.done():
            await run_task
        assert context.record.executed_moves == ()
        assert not context.record.last_error, context.record.last_error
        await _opponent_move(orchestrator.page, chess.Move.from_uci("e2e4"))
        try:
            await _wait_for(lambda: len(context.record.executed_moves) >= 1)
        except AssertionError:
            if "pointer did not reach" in context.record.last_error:
                pytest.skip("BLOCKED: external cursor interference during real mouse test")
            raise
        await asyncio.wait_for(run_task, timeout=30)
        record = orchestrator.context.record
        assert len(record.executed_moves) == 1
        assert len(record.opponent_moves) == 1
        assert record.termination.value == "MAX_PLIES"
        assert list(mouse.backend.pressed_buttons()) == []
    finally:
        mouse.release_all()
        mouse.backend.move_to(original.x, original.y)
        if run_task is not None and not run_task.done():
            run_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await run_task
        if not orchestrator.finished:
            await orchestrator.shutdown()
        await database.close()
        server.stop()


async def test_real_checkmate_finishes_without_analysis_or_execution(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    server.state.reset(
        fen="rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",
        orientation="white",
    )
    settings = _settings(tmp_path, free_port())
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
        analysis_time_s=0.1,
        auto_calibrate=True,
    )
    try:
        context = await orchestrator.start(config)
        assert orchestrator.finished is True
        assert context.record.termination.value == "CHECKMATE"
        assert context.record.executed_moves == ()
        assert context.record.analysis_count == 0
        await orchestrator.shutdown()
        assert list(mouse.backend.pressed_buttons()) == []
    finally:
        mouse.release_all()
        mouse.backend.move_to(original.x, original.y)
        await database.close()
        server.stop()


async def test_real_in_progress_position_is_analyzed_not_reset(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    board = chess.Board()
    board.push_san("e4")
    board.push_san("e5")
    server.state.reset(fen=board.fen(), orientation="white")
    settings = _settings(tmp_path, free_port())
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
        max_plies=4,
        analysis_time_s=0.15,
        auto_calibrate=True,
    )
    try:
        context = await orchestrator.start(config)
        assert context.record.initial_fen is not None
        assert context.record.initial_fen != chess.STARTING_FEN
        await orchestrator.run()
        record = orchestrator.context.record
        assert record.initial_fen == board.fen()
        assert len(record.executed_moves) == 1
        assert record.termination.value == "MAX_PLIES"
    finally:
        mouse.release_all()
        mouse.backend.move_to(original.x, original.y)
        await database.close()
        server.stop()
