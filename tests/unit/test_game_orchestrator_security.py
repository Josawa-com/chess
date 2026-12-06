"""Orchestrator stale-analysis and execution-policy tests with fakes."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_models import (
    AnalysisBundle,
    AnalysisResult,
    PositionEvaluation,
    ThreatReport,
)
from chess_ai.errors import (
    AnalysisFailedError,
    ExecutionDeniedError,
    StaleAnalysisError,
)
from chess_ai.game.game_context import GameContext, new_session_record
from chess_ai.game.game_models import (
    GameMode,
    GamePhase,
    MoveDecision,
    PlayerColor,
    SessionConfig,
)
from chess_ai.game.orchestrator import GameOrchestrator
from chess_ai.game.position_change_detector import snapshot_from_observation

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def _observation(fen: str = START, history: list[str] | None = None) -> BoardObservation:
    return BoardObservation(
        source_tab_id="tab",
        source_url="http://127.0.0.1:8765/index.html",
        current_fen=fen,
        move_history=history or [],
        side_to_move="white",
        observation_confidence=1.0,
        observation_completeness=ObservationCompleteness.COMPLETE,
        board_orientation="white",
    )


class FakeConnector:
    async def inspect(self, tab_id: str | None = None) -> object:
        del tab_id
        return object()


class FakeAdapter:
    def __init__(self, observation: BoardObservation) -> None:
        self._observation = observation

    async def observe(self, snapshot: object) -> BoardObservation:
        del snapshot
        return self._observation


class FakeSessions:
    def __init__(self) -> None:
        self._registry = object()

    async def save(self, record: object) -> None:
        del record

    def pending_control(self, session_id: str) -> None:
        del session_id
        return None

    def clear_control(self) -> None:
        return None

    async def append_event(self, session_id: str, event_type: str, payload: dict) -> int:
        del session_id, event_type, payload
        return 1

    async def append_move(self, *args: object, **kwargs: object) -> int:
        del args, kwargs
        return 1

    def save_checkpoint(self, record: object) -> Path:
        del record
        return Path("checkpoint.json")

    async def finish(self, record: object) -> None:
        del record

    def registry(self) -> object:
        return self._registry


class FakeAnalysis:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def analyze_board(self, board, limit=None, multipv=None) -> AnalysisBundle:
        del limit, multipv
        if self.fail:
            raise RuntimeError("engine crashed")
        result = AnalysisResult(
            position_fen=board.fen(),
            side_to_move="white" if board.turn else "black",
            best_move_uci="e2e4",
            best_move_san="e4",
            evaluation="0.20",
            depth=12,
            elapsed_seconds=0.1,
        )
        return AnalysisBundle(
            result=result,
            threats=ThreatReport(),
            position=PositionEvaluation(
                fen=board.fen(),
                side_to_move=result.side_to_move,
                check=False,
                legal_moves=20,
                material_balance_cp=0,
                material_balance_label="equal",
                best_move_san="e4",
                evaluation="0.20",
            ),
        )

    async def close(self) -> None:
        return None


def _orchestrator(
    tmp_path: Path,
    *,
    mode: GameMode = GameMode.ANALYSIS_ONLY,
    origin: str = "http://127.0.0.1:8765",
    observed: BoardObservation | None = None,
    fail_analysis: bool = False,
) -> GameOrchestrator:
    settings = Settings.model_validate({"data_dir": tmp_path / "data"})
    config = SessionConfig(
        target_id="local-fixture" if "127.0.0.1" in origin else "remote",
        origin=origin,
        player_color=PlayerColor.WHITE,
        mode=mode,
    )
    orchestrator = GameOrchestrator(
        settings,
        connector=FakeConnector(),
        adapter=FakeAdapter(observed or _observation()),
        perception=object(),
        analysis=FakeAnalysis(fail=fail_analysis),
        mouse=object(),
        session_manager=FakeSessions(),  # type: ignore[arg-type]
        guard=object(),
        emergency_stop=object(),
    )
    record = new_session_record(config)
    record.current_fen = START
    record.position_id = snapshot_from_observation(_observation()).position_id
    context = GameContext(config=config, record=record)
    context.player_color = "white"
    for phase in (
        GamePhase.INITIALIZING,
        GamePhase.CONNECTING_BROWSER,
        GamePhase.DETECTING_BOARD,
        GamePhase.DETECTING_COLOR,
        GamePhase.OBSERVING_POSITION,
        GamePhase.RECONCILING_POSITION,
    ):
        context.state.transition(phase)
    orchestrator._context = context  # noqa: SLF001
    orchestrator._config = config  # noqa: SLF001
    orchestrator._origin = origin  # noqa: SLF001
    orchestrator._tab_id = "tab"  # noqa: SLF001
    orchestrator._last_observation = _observation()  # noqa: SLF001
    orchestrator._current_snapshot = snapshot_from_observation(_observation())  # noqa: SLF001
    return orchestrator


async def test_board_change_during_analysis_raises_stale(tmp_path: Path) -> None:
    changed = _observation(
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
        ["e4"],
    )
    orchestrator = _orchestrator(tmp_path, observed=changed)
    with pytest.raises(StaleAnalysisError):
        await orchestrator.analyze()


async def test_engine_failure_is_analysis_failed_not_a_manual_move(tmp_path: Path) -> None:
    orchestrator = _orchestrator(tmp_path, fail_analysis=True)
    with pytest.raises(AnalysisFailedError):
        await orchestrator.analyze()


async def test_candidate_from_another_position_is_rejected(tmp_path: Path) -> None:
    orchestrator = _orchestrator(tmp_path)
    decision = MoveDecision(
        session_id=orchestrator.context.session_id,
        position_id="pos_other",
        fen=START,
        side_to_move="white",
        move_uci="e2e4",
        move_san="e4",
        evaluation="0.10",
    )
    assert await orchestrator.validate(decision) is False


async def test_analysis_only_mode_cannot_execute(tmp_path: Path) -> None:
    orchestrator = _orchestrator(tmp_path, mode=GameMode.ANALYSIS_ONLY)
    decision = MoveDecision(
        session_id=orchestrator.context.session_id,
        position_id=orchestrator.context.record.position_id or "",
        fen=START,
        side_to_move="white",
        move_uci="e2e4",
        move_san="e4",
        evaluation="0.10",
    )
    with pytest.raises(ExecutionDeniedError):
        await orchestrator.execute(decision)


async def test_remote_origin_cannot_execute_even_in_sandbox_mode(tmp_path: Path) -> None:
    orchestrator = _orchestrator(
        tmp_path,
        mode=GameMode.AUTHORIZED_SANDBOX_EXECUTION,
        origin="https://example.com",
    )
    decision = MoveDecision(
        session_id=orchestrator.context.session_id,
        position_id=orchestrator.context.record.position_id or "",
        fen=START,
        side_to_move="white",
        move_uci="e2e4",
        move_san="e4",
        evaluation="0.10",
    )
    with pytest.raises(ExecutionDeniedError):
        await orchestrator.execute(decision)


class _EmergencyStatus:
    engaged = False


class _Emergency:
    def status(self) -> _EmergencyStatus:
        return _EmergencyStatus()


class _UserInteractionOpponent:
    async def wait_for_change(self, previous, *, player_color, timeout_s):
        del previous, player_color, timeout_s
        from chess_ai.game.game_models import ChangeKind, PositionChange

        return (
            snapshot_from_observation(_observation()),
            PositionChange(kind=ChangeKind.USER_INTERACTION, detail="manual change"),
        )


async def test_manual_position_change_pauses_session(tmp_path: Path) -> None:
    orchestrator = _orchestrator(tmp_path)
    context = orchestrator.context
    while context.state.phase is not GamePhase.WAITING_FOR_OPPONENT:
        if context.state.allowed(GamePhase.WAITING_FOR_OPPONENT):
            context.state.transition(GamePhase.WAITING_FOR_OPPONENT)
        else:
            break
    orchestrator._opponent = _UserInteractionOpponent()  # noqa: SLF001
    orchestrator._emergency = _Emergency()  # noqa: SLF001
    change = await orchestrator.wait_for_opponent()
    assert change.kind.value == "USER_INTERACTION"
    assert context.paused is True
    assert context.state.phase is GamePhase.PAUSED
