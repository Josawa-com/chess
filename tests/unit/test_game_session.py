"""Session lock, control, persistence, and checkpoint tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.errors import SessionConflictError
from chess_ai.game.game_models import (
    ControlAction,
    GameMode,
    GameTermination,
    PlayerColor,
    SessionConfig,
    SessionStatus,
)
from chess_ai.game.session_manager import SessionManager
from chess_ai.game.session_registry import ActiveSession, SessionRegistry
from chess_ai.storage.database import Database


def _config() -> SessionConfig:
    return SessionConfig(
        target_id="local-fixture",
        origin="http://127.0.0.1:8765",
        player_color=PlayerColor.WHITE,
        mode=GameMode.ANALYSIS_ONLY,
        max_cycles=10,
    )


async def _manager(tmp_path: Path) -> tuple[SessionManager, Database]:
    database = Database(tmp_path / "chess-ai.db")
    await database.initialize()
    return SessionManager(database, data_dir=tmp_path / "data"), database


async def test_single_active_session_per_target(tmp_path: Path) -> None:
    manager, database = await _manager(tmp_path)
    try:
        first = await manager.create(_config())
        with pytest.raises(SessionConflictError):
            await manager.create(_config())
        await manager.finish(first)
        second = await manager.create(_config())
        assert second.session_id != first.session_id
        await manager.finish(second)
    finally:
        await database.close()


async def test_stale_lock_is_recovered(tmp_path: Path) -> None:
    manager, database = await _manager(tmp_path)
    registry = SessionRegistry(tmp_path / "data")
    registry.lock_path.parent.mkdir(parents=True, exist_ok=True)
    registry.lock_path.write_text(
        ActiveSession(
            session_id="dead",
            target_id="local-fixture",
            pid=0,
        ).model_dump_json(),
        encoding="utf-8",
    )
    try:
        record = await manager.create(_config())
        assert record.session_id != "dead"
        await manager.finish(record)
    finally:
        await database.close()


async def test_session_persists_record_moves_and_events(tmp_path: Path) -> None:
    manager, database = await _manager(tmp_path)
    try:
        record = await manager.create(_config())
        record.player_color = "white"
        record.current_fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
        record.position_id = "pos_test"
        record.ply = 1
        record.move_count = 1
        await manager.save(record)
        await manager.append_event(record.session_id, "test.event", {"value": 1})
        await manager.append_move(
            record,
            ply=1,
            move_uci="e2e4",
            move_san="e4",
            position_id="pos_test",
            result="SUCCESS",
            payload={"verified": True},
        )
        record.termination = GameTermination.USER_STOP
        record.status = SessionStatus.FINISHED
        await manager.finish(record)

        loaded = await manager.load(record.session_id)
        assert loaded is not None
        assert loaded["session_id"] == record.session_id
        assert loaded["current_fen"] == record.current_fen
        moves = await manager.moves(record.session_id)
        assert len(moves) == 1
        assert moves[0].move_san == "e4"
        events = await manager.events(record.session_id)
        assert any(event.event_type == "test.event" for event in events)
        assert manager.active() is None
    finally:
        await database.close()


async def test_control_requests_are_session_scoped(tmp_path: Path) -> None:
    manager, database = await _manager(tmp_path)
    try:
        record = await manager.create(_config())
        manager.request_control(
            ControlAction.PAUSE,
            session_id=record.session_id,
            reason="test",
        )
        signal = manager.pending_control(record.session_id)
        assert signal is not None
        assert signal.action is ControlAction.PAUSE
        assert manager.pending_control("other") is None
        manager.clear_control()
        assert manager.pending_control(record.session_id) is None
        await manager.finish(record)
    finally:
        await database.close()


async def test_checkpoint_round_trip(tmp_path: Path) -> None:
    manager, database = await _manager(tmp_path)
    try:
        record = await manager.create(_config())
        record.current_fen = "8/8/8/8/8/8/8/K6k w - - 0 1"
        record.position_id = "pos_check"
        record.ply = 4
        path = manager.save_checkpoint(record)
        assert path.is_file()
        checkpoint = manager.load_checkpoint(record.session_id)
        assert checkpoint is not None
        assert checkpoint.position_id == "pos_check"
        assert checkpoint.ply == 4
        await manager.finish(record)
    finally:
        await database.close()
