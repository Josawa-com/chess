"""Session lifecycle persistence and cross-process control coordination."""

from __future__ import annotations

from pathlib import Path

from chess_ai.game.checkpoint_manager import Checkpoint, CheckpointManager
from chess_ai.game.game_context import new_session_record
from chess_ai.game.game_models import (
    ControlAction,
    GameSessionRecord,
    SessionConfig,
    SessionStatus,
)
from chess_ai.game.session_control import ControlSignal, SessionControl
from chess_ai.game.session_registry import ActiveSession, SessionRegistry
from chess_ai.storage.database import Database, StoredGameEvent, StoredGameMove


class SessionManager:
    def __init__(
        self,
        database: Database,
        *,
        data_dir: Path,
        registry: SessionRegistry | None = None,
        control: SessionControl | None = None,
        checkpoints: CheckpointManager | None = None,
    ) -> None:
        self._database = database
        self._registry = registry or SessionRegistry(data_dir)
        self._control = control or SessionControl(data_dir / "session-control.json")
        self._checkpoints = checkpoints or CheckpointManager(
            data_dir / "session-checkpoints"
        )

    @property
    def registry(self) -> SessionRegistry:
        return self._registry

    @property
    def control(self) -> SessionControl:
        return self._control

    @property
    def checkpoints(self) -> CheckpointManager:
        return self._checkpoints

    async def create(self, config: SessionConfig) -> GameSessionRecord:
        record = new_session_record(config)
        self._registry.acquire(
            target_id=config.target_id,
            session_id=record.session_id,
        )
        try:
            await self.save(record)
            await self.append_event(
                record.session_id,
                "session.created",
                {"target_id": config.target_id, "mode": config.mode.value},
            )
        except Exception:
            self._registry.release(record.session_id)
            raise
        return record

    async def save(self, record: GameSessionRecord) -> None:
        record.touch()
        await self._database.save_session(
            record.session_id,
            record.model_dump(mode="json"),
            started_at=record.started_at,
            updated_at=record.updated_at,
            status=record.status.value,
            target=record.target_id,
            player_color=record.player_color or "unknown",
            mode=record.mode.value,
            current_fen=record.current_fen,
            current_position_id=record.position_id,
        )

    async def append_event(
        self,
        session_id: str,
        event_type: str,
        payload: dict[str, object] | None = None,
    ) -> int:
        return await self._database.append_game_event(
            session_id,
            event_type,
            payload or {},
        )

    async def append_move(
        self,
        record: GameSessionRecord,
        *,
        ply: int,
        move_uci: str,
        move_san: str,
        position_id: str,
        result: str,
        payload: dict[str, object] | None = None,
    ) -> int:
        return await self._database.append_game_move(
            record.session_id,
            ply=ply,
            move_uci=move_uci,
            move_san=move_san,
            position_id=position_id,
            result=result,
            payload=payload or {},
        )

    async def finish(
        self,
        record: GameSessionRecord,
        *,
        release_lock: bool = True,
    ) -> None:
        if record.status not in {
            SessionStatus.FINISHED,
            SessionStatus.STOPPED,
            SessionStatus.ERROR,
        }:
            record.status = SessionStatus.STOPPED
        await self.save(record)
        self.checkpoints.save(record)
        await self.append_event(
            record.session_id,
            "session.finished",
            {
                "status": record.status.value,
                "termination": record.termination.value,
                "detail": record.termination_detail,
            },
        )
        if release_lock:
            self._registry.release(record.session_id)

    async def load(self, session_id: str) -> dict[str, object] | None:
        return await self._database.load_session(session_id)

    async def latest(self) -> dict[str, object] | None:
        return await self._database.latest_session()

    async def moves(self, session_id: str) -> list[StoredGameMove]:
        return await self._database.session_moves(session_id)

    async def events(self, session_id: str) -> list[StoredGameEvent]:
        return await self._database.session_events(session_id)

    def active(self) -> ActiveSession | None:
        return self._registry.active()

    def request_control(
        self,
        action: ControlAction,
        *,
        session_id: str,
        reason: str = "",
    ) -> ControlSignal:
        return self._control.request(action, session_id=session_id, reason=reason)

    def pending_control(self, session_id: str) -> ControlSignal | None:
        return self._control.pending(session_id)

    def clear_control(self) -> None:
        self._control.clear()

    def save_checkpoint(self, record: GameSessionRecord) -> Path:
        return self.checkpoints.save(record)

    def load_checkpoint(self, session_id: str) -> Checkpoint | None:
        return self.checkpoints.load(session_id)
