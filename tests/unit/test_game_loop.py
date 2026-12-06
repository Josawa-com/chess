"""GameLoop cycle behavior with a protocol-faithful fake host."""

from __future__ import annotations

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.execution.execution_models import ExecutionResult, ExecutionStatus
from chess_ai.game.game_context import GameContext, new_session_record
from chess_ai.game.game_loop import GameLoop
from chess_ai.game.game_models import (
    ChangeKind,
    GameMode,
    GameTermination,
    MoveDecision,
    PositionChange,
    SessionConfig,
)


class FakeHost:
    def __init__(
        self,
        mode: GameMode,
        *,
        player_turn: bool = True,
        verify_ok: bool = True,
    ) -> None:
        self.mode = mode
        self.verify_ok = verify_ok
        self.config = SessionConfig(
            origin="http://127.0.0.1:8765",
            mode=mode,
            max_cycles=1,
        )
        self.context = GameContext(
            config=self.config,
            record=new_session_record(self.config),
        )
        self.is_player_turn = player_turn
        self.monitor = object()
        self.finished = False
        self.loops = 0
        self.analyzed = 0
        self.executed = 0
        self.accepted = 0
        self.analysis_only = 0
        self.waits = 0
        self.failures: list[str] = []
        self.termination: GameTermination | None = None

    async def before_cycle(self) -> bool:
        self.loops += 1
        return not self.finished and self.loops <= 2

    async def observe_stable(self):
        board = chess.Board()
        observation = BoardObservation(
            source_tab_id="tab",
            source_url="http://127.0.0.1:8765",
            current_fen=board.fen(),
            observation_confidence=1.0,
            observation_completeness=ObservationCompleteness.COMPLETE,
        )
        from chess_ai.game.position_change_detector import snapshot_from_observation

        return observation, snapshot_from_observation(observation)

    async def reconcile(self, observation) -> bool:
        del observation
        return False

    async def wait_for_opponent(self) -> PositionChange:
        self.waits += 1
        return PositionChange(kind=ChangeKind.NONE)

    async def analyze(self) -> MoveDecision:
        self.analyzed += 1
        board = chess.Board()
        return MoveDecision(
            session_id=self.context.session_id,
            position_id="pos_test",
            fen=board.fen(),
            side_to_move="white",
            move_uci="e2e4",
            move_san="e4",
            evaluation="0.20",
            depth=10,
        )

    async def validate(self, decision: MoveDecision) -> bool:
        return decision.move_uci == "e2e4"

    async def execute(self, decision: MoveDecision) -> ExecutionResult:
        self.executed += 1
        board = chess.Board()
        board.push_san("e4")
        return ExecutionResult(
            status=ExecutionStatus.SUCCESS,
            delivered=True,
            verified=True,
            move_uci=decision.move_uci,
            move_san=decision.move_san,
            before_fen=decision.fen,
            expected_fen_after=board.fen(),
            observed_fen=board.fen(),
            detail="ok",
        )

    async def verify(self, decision: MoveDecision, result: ExecutionResult) -> bool:
        del decision, result
        return self.verify_ok

    async def accept_execution(self, decision: MoveDecision, result: ExecutionResult) -> None:
        del decision, result
        self.accepted += 1

    async def record_analysis_only(self, decision: MoveDecision) -> None:
        del decision
        self.analysis_only += 1

    async def fail_cycle(self, reason: str, *, pause: bool = True) -> None:
        del pause
        self.failures.append(reason)

    async def finish_game(self, termination: GameTermination, detail: str = "") -> None:
        del detail
        self.termination = termination
        self.finished = True


async def test_execute_mode_runs_analysis_validation_execution_verification() -> None:
    host = FakeHost(GameMode.AUTHORIZED_SANDBOX_EXECUTION)
    await GameLoop(host).run()  # type: ignore[arg-type]
    assert host.analyzed == 1
    assert host.executed == 1
    assert host.accepted == 1
    assert host.waits == 1
    assert host.termination is GameTermination.MAX_PLIES


async def test_analysis_only_mode_never_executes() -> None:
    host = FakeHost(GameMode.ANALYSIS_ONLY)
    await GameLoop(host).run()  # type: ignore[arg-type]
    assert host.analyzed == 1
    assert host.analysis_only == 1
    assert host.executed == 0
    assert host.accepted == 0


async def test_observe_only_mode_never_analyzes_or_executes() -> None:
    host = FakeHost(GameMode.OBSERVE_ONLY)
    await GameLoop(host).run()  # type: ignore[arg-type]
    assert host.analyzed == 0
    assert host.executed == 0
    assert host.waits == 1


async def test_not_players_turn_waits_without_analyzing() -> None:
    host = FakeHost(GameMode.AUTHORIZED_SANDBOX_EXECUTION, player_turn=False)
    await GameLoop(host).run()  # type: ignore[arg-type]
    assert host.analyzed == 0
    assert host.executed == 0
    assert host.waits == 1


async def test_unverified_execution_is_not_retried() -> None:
    host = FakeHost(GameMode.AUTHORIZED_SANDBOX_EXECUTION, verify_ok=False)
    await GameLoop(host).run()  # type: ignore[arg-type]
    assert host.executed == 1
    assert host.accepted == 0
    assert host.failures
    assert host.waits == 0
