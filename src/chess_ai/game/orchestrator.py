"""Phase 5 orchestrator: composes existing Phase 1-4 components around a game loop."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import chess

from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.browser_position_adapter import ChessPageAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_status import game_status
from chess_ai.chess.move_validator import parse_uci, to_san
from chess_ai.chess.observation_reconciler import reconcile
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.analysis_models import AnalysisBundle
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.errors import (
    AnalysisFailedError,
    BrowserConnectionError,
    BrowserNotRunningError,
    CalibrationError,
    DuplicateActionError,
    EmergencyStopActiveError,
    ExecutionDeniedError,
    GameStateError,
    PositionUnstableError,
    StaleAnalysisError,
)
from chess_ai.execution.authorization import (
    ExecutionAuditor,
    ExecutionAuthorizer,
    issue_local_authorization,
)
from chess_ai.execution.execution_models import (
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
)
from chess_ai.execution.mouse_diagnostics import (
    WindowsWindowInspector,
    activate_window,
)
from chess_ai.execution.mouse_models import ExecutionTarget
from chess_ai.execution.move_executor import MoveExecutor
from chess_ai.game.color_detector import detect_player_color
from chess_ai.game.game_context import GameContext
from chess_ai.game.game_events import GameEventName
from chess_ai.game.game_loop import GameLoop
from chess_ai.game.game_models import (
    ChangeKind,
    ControlAction,
    ExecutionAttempt,
    GameMode,
    GamePhase,
    GameTermination,
    MoveDecision,
    PositionChange,
    PositionSnapshot,
    PositionStatus,
    SessionConfig,
    SessionStatus,
)
from chess_ai.game.game_monitor import GameMonitor
from chess_ai.game.idempotency import PendingActionRegistry, idempotency_key
from chess_ai.game.interference_detector import (
    InterferenceDetector,
    SessionBaseline,
    position_status_from_completeness,
)
from chess_ai.game.opponent_monitor import OpponentMonitor
from chess_ai.game.player_color import resolve_player_color
from chess_ai.game.position_change_detector import (
    PositionChangeDetector,
    snapshot_from_observation,
)
from chess_ai.game.recovery_manager import RecoveryManager
from chess_ai.game.session_manager import SessionManager
from chess_ai.game.turn_manager import turn_state
from chess_ai.perception.browser_viewport import read_viewport_metrics, viewport_snapshot
from chess_ai.perception.calibration_models import Calibration
from chess_ai.perception.perception_manager import PerceptionManager
from chess_ai.perception.perception_models import Orientation
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard


class GameOrchestrator:
    """Owns session lifecycle and delegates each game cycle to GameLoop."""

    def __init__(
        self,
        settings: Settings,
        *,
        connector: Any,
        adapter: ChessPageAdapter,
        perception: PerceptionManager,
        analysis: AnalysisManager,
        mouse: Any,
        session_manager: SessionManager,
        guard: ExecutionGuard,
        emergency_stop: EmergencyStop,
        executor: MoveExecutor | None = None,
        monitor_factory: Any | None = None,
    ) -> None:
        self._settings = settings
        self._connector = connector
        self._adapter = adapter
        self._perception = perception
        self._analysis = analysis
        self._mouse = mouse
        self._sessions = session_manager
        self._guard = guard
        self._emergency = emergency_stop
        self._executor = executor
        self._monitor_factory = monitor_factory or self._default_monitor
        self._context: GameContext | None = None
        self._config: SessionConfig | None = None
        self._monitor: GameMonitor | None = None
        self._opponent: OpponentMonitor | None = None
        self._detector = PositionChangeDetector()
        self._interference = InterferenceDetector()
        self._recovery: RecoveryManager | None = None
        self._pending = PendingActionRegistry()
        self._tab_id: str | None = None
        self._page: Any | None = None
        self._origin = ""
        self._calibration: Calibration | None = None
        self._monitor_info: Any | None = None
        self._current_snapshot: PositionSnapshot | None = None
        self._baseline: SessionBaseline | None = None
        self._finished = False
        self._started = False
        self._loop: GameLoop | None = None
        self._last_analysis: AnalysisBundle | None = None
        self._analysis_started_at: datetime | None = None
        self._last_frame: Any | None = None
        self._last_detection: Any | None = None
        self._last_observation: BoardObservation | None = None
        self._owns_browser = False
        self._shutdown_done = False

    @property
    def context(self) -> GameContext:
        if self._context is None:
            raise GameStateError("session has not started")
        return self._context

    @property
    def config(self) -> SessionConfig:
        if self._config is None:
            raise GameStateError("session has not started")
        return self._config

    @property
    def mode(self) -> GameMode:
        return self.config.mode

    @property
    def monitor(self) -> GameMonitor:
        if self._monitor is None:
            raise GameStateError("monitor has not started")
        return self._monitor

    @property
    def last_analysis(self) -> AnalysisBundle | None:
        return self._last_analysis

    @property
    def finished(self) -> bool:
        return self._finished

    @property
    def page(self) -> Any | None:
        return self._page

    async def start(self, config: SessionConfig) -> GameContext:
        if self._started:
            raise GameStateError("orchestrator already has an active session")
        self._config = config
        record = await self._sessions.create(config)
        context = GameContext(config=config, record=record)
        self._context = context
        state = context.state
        self._recovery = RecoveryManager(self._settings.game.max_recoveries)
        try:
            state.transition(GamePhase.INITIALIZING, "start requested")
            await self._event(GameEventName.SESSION_STARTED, {"mode": config.mode.value})
            state.transition(GamePhase.CONNECTING_BROWSER, "connecting")
            await self._ensure_browser(config)
            state.transition(GamePhase.DETECTING_BOARD, "checking calibration")
            await self._ensure_calibration(config)
            monitor = self._monitor_factory(config, self._tab_id)
            self._monitor = monitor
            await monitor.start()
            self._tab_id = monitor.tab_id or self._tab_id
            self._opponent = OpponentMonitor(
                monitor,
                self._detector,
                idle_poll_ms=self._settings.game.idle_poll_ms,
            )
            state.transition(GamePhase.DETECTING_COLOR, "observing color")
            observation = await self._observe_once()
            detection = detect_player_color(
                observation,
                calibration_orientation=(
                    self._calibration.orientation if self._calibration else None
                ),
                page_hint=observation.board_orientation,
            )
            resolved = resolve_player_color(
                config.player_color,
                detection,
                confirmation=config.confirmation_color,
            )
            if resolved.color is None:
                raise GameStateError("player color could not be resolved")
            context.player_color = resolved.color
            context.record.player_color = resolved.color
            context.record.tab_id = self._tab_id or ""
            context.record.origin = self._origin
            context.record.initial_fen = observation.current_fen
            self._update_position(observation)
            self._baseline = await self._baseline_snapshot()
            await self._event(
                GameEventName.COLOR_DETECTED,
                {
                    "player_color": resolved.color,
                    "evidence": list(resolved.evidence),
                    "confidence": resolved.confidence,
                },
            )
            if self._finish_if_game_over():
                return context
            if not self._is_player_turn():
                state.transition(
                    GamePhase.WAITING_FOR_OPPONENT,
                    "waiting for the opponent to move",
                )
            self._started = True
            await self._sessions.save(context.record)
            return context
        except Exception as exc:
            context.last_error = str(exc)
            self._started = False
            await self._fail_start(exc)
            raise

    async def run(self) -> None:
        if not self._started or self._context is None:
            raise GameStateError("start the session before running it")
        try:
            self._loop = GameLoop(self)
            await self._loop.run()
        except EmergencyStopActiveError as exc:
            await self._emergency_shutdown(str(exc))
        except (GameStateError, PositionUnstableError, StaleAnalysisError) as exc:
            await self._handle_cycle_error(exc)
        except Exception as exc:
            await self._handle_cycle_error(exc)
        finally:
            await self.shutdown()

    async def shutdown(self) -> None:
        context = self._context
        if context is None:
            return
        if self._shutdown_done:
            return
        self._shutdown_done = True
        if context.state.phase not in {GamePhase.STOPPED, GamePhase.STOPPING}:
            if context.record.termination is GameTermination.NONE:
                context.record.termination = GameTermination.USER_STOP
            with contextlib.suppress(Exception):
                context.state.stop("session shutdown")
        self._mouse.release_all()
        if self._monitor is not None:
            await self._monitor.stop()
        with contextlib.suppress(Exception):
            self._perception.capture.close()
        if self._settings.game.close_engine_on_stop:
            with contextlib.suppress(Exception):
                await self._analysis.close()
        with contextlib.suppress(Exception):
            await self._connector.disconnect()
        if self._owns_browser:
            with contextlib.suppress(Exception):
                await self._connector.stop()
        context.record.status = SessionStatus.STOPPED
        context.record.phase = context.state.phase
        context.touch()
        await self._sessions.finish(context.record)
        self._sessions.clear_control()
        await self._event(GameEventName.SESSION_STOPPED, {})
        self._started = False

    async def pause(self, reason: str = "requested") -> None:
        context = self.context
        context.request_pause(reason)
        if context.state.allowed(GamePhase.PAUSED):
            context.state.transition(GamePhase.PAUSED, reason)
        await self._event(GameEventName.SESSION_PAUSED, {"reason": reason})

    async def resume(self) -> None:
        context = self.context
        context.request_resume()
        if context.state.phase is GamePhase.PAUSED:
            context.state.transition(GamePhase.OBSERVING_POSITION, "resume")
        self._recovery.reset() if self._recovery else None
        await self._event(GameEventName.SESSION_RESUMED, {})

    async def stop(self, reason: str = "requested") -> None:
        context = self.context
        context.request_stop(reason)
        context.record.termination = GameTermination.USER_STOP
        await self._event(GameEventName.SESSION_STOPPING, {"reason": reason})

    async def request_control(
        self,
        action: ControlAction,
        *,
        reason: str = "",
    ) -> None:
        context = self.context
        self._sessions.request_control(
            action,
            session_id=context.session_id,
            reason=reason,
        )

    async def before_cycle(self) -> bool:
        if self._finished:
            return False
        context = self.context
        while True:
            signal = self._sessions.pending_control(context.session_id)
            if signal is not None:
                self._sessions.clear_control()
                if signal.action is ControlAction.STOP:
                    await self.stop(signal.reason or "control stop")
                    return False
                if signal.action is ControlAction.PAUSE:
                    await self.pause(signal.reason or "control pause")
                elif signal.action is ControlAction.RESUME:
                    await self.resume()
            if self._emergency.status().engaged:
                await self._emergency_shutdown("emergency stop requested")
                return False
            if context.stop_requested:
                return False
            if not context.paused:
                return True
            await asyncio.sleep(self._settings.game.control_poll_ms / 1000)

    async def observe_stable(self) -> tuple[BoardObservation, PositionSnapshot]:
        context = self.context
        started = time.perf_counter()
        if (
            context.state.phase is not GamePhase.OBSERVING_POSITION
            and context.state.allowed(GamePhase.OBSERVING_POSITION)
        ):
            context.state.transition(GamePhase.OBSERVING_POSITION, "stable observation")
        observation, snapshot = await self.monitor.stable_observation()
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        self._metric(observation_ms=elapsed_ms, stable_confirmation_ms=elapsed_ms)
        self._update_position(observation, snapshot=snapshot)
        context.last_event = GameEventName.POSITION_STABILIZED
        await self._event(
            GameEventName.POSITION_STABILIZED,
            {
                "position_id": snapshot.position_id,
                "fen": snapshot.fen,
                "observation_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return observation, snapshot

    async def reconcile(self, observation: BoardObservation) -> bool:
        context = self.context
        started = time.perf_counter()
        if context.state.allowed(GamePhase.RECONCILING_POSITION):
            context.state.transition(GamePhase.RECONCILING_POSITION, "reconcile")
        if observation.current_fen is None:
            await self._position_failure("observation has no validated FEN")
            return True
        board = self._board()
        result = reconcile(
            board=board,
            observed_pieces=observation.piece_positions,
            observed_side=observation.side_to_move,
            observed_fen=observation.current_fen,
            completeness=observation.observation_completeness,
        )
        self._metric(
            reconciliation_ms=round((time.perf_counter() - started) * 1000, 2)
        )
        context.record.metadata["reconciliation"] = result.model_dump(mode="json")
        if not result.verified:
            await self._event(
                GameEventName.POSITION_DESYNC,
                {
                    "status": result.status.value,
                    "warnings": list(result.warnings),
                    "mismatches": len(result.piece_mismatches),
                },
            )
            await self._position_failure(
                f"position status is {result.status.value}",
                status=position_status_from_completeness(result.status.value),
            )
            return True
        await self._event(
            GameEventName.POSITION_RECONCILED,
            {"position_id": context.record.position_id, "fen": observation.current_fen},
        )
        if self._finish_if_game_over():
            return True
        if self._recovery is not None:
            self._recovery.reset()
        return False

    @property
    def is_player_turn(self) -> bool:
        return self._is_player_turn()

    def _is_player_turn(self) -> bool:
        context = self.context
        if context.player_color is None:
            return False
        return turn_state(self._board(), context.player_color).is_player_turn  # type: ignore[arg-type]

    async def wait_for_opponent(self) -> PositionChange:
        context = self.context
        if self._finished or self._opponent is None:
            return PositionChange(kind=ChangeKind.NONE, detail="session finished")
        if context.record.cycle_count >= self.config.max_cycles:
            return PositionChange(kind=ChangeKind.NONE, detail="cycle limit reached")
        if context.state.allowed(GamePhase.WAITING_FOR_OPPONENT):
            context.state.transition(
                GamePhase.WAITING_FOR_OPPONENT,
                "waiting for opponent",
            )
        previous = self._current_snapshot
        if previous is None:
            return PositionChange(kind=ChangeKind.NONE, detail="no baseline")
        deadline = time.monotonic() + self._settings.game.opponent_timeout_s
        while time.monotonic() < deadline:
            if not await self.before_cycle():
                return PositionChange(kind=ChangeKind.NONE, detail="session stopped")
            slice_s = min(1.0, max(0.1, deadline - time.monotonic()))
            current, change = await self._opponent.wait_for_change(
                previous,
                player_color=context.player_color,  # type: ignore[arg-type]
                timeout_s=slice_s,
            )
            if change.kind is ChangeKind.NONE:
                previous = current
                continue
            if change.kind is ChangeKind.GAME_OVER:
                self._update_position(await self._observe_once(), snapshot=current)
                self._finish_if_game_over()
                return change
            if change.kind is ChangeKind.OPPONENT_MOVE:
                observation = await self._observe_once()
                self._update_position(observation, snapshot=current)
                context.record.opponent_moves = (
                    *context.record.opponent_moves,
                    *change.added_moves,
                )
                await self._event(
                    GameEventName.OPPONENT_MOVE,
                    {
                        "moves": list(change.added_moves),
                        "position_id": current.position_id,
                        "fen": current.fen,
                    },
                )
                return change
            if change.kind in {ChangeKind.USER_INTERACTION, ChangeKind.ILLEGAL}:
                await self._event(
                    GameEventName.INTERFERENCE_DETECTED,
                    {"kind": change.kind.value, "detail": change.detail},
                )
                await self.pause(f"manual/interference change: {change.kind.value}")
                return change
            previous = current
        await self.pause("opponent move timeout")
        return PositionChange(kind=ChangeKind.NONE, detail="opponent timeout")

    async def analyze(self) -> MoveDecision:
        context = self.context
        started_metric = time.perf_counter()
        if context.state.allowed(GamePhase.ANALYZING):
            context.state.transition(GamePhase.ANALYZING, "engine analysis")
        async with context.analysis_lock:
            board = self._board()
            position_id = context.record.position_id or ""
            started = datetime.now(UTC)
            self._analysis_started_at = started
            await self._event(
                GameEventName.ANALYSIS_STARTED,
                {"position_id": position_id, "fen": board.fen()},
            )
            try:
                bundle = await self._analysis.analyze_board(
                    board,
                    limit=SearchLimit(time_s=self.config.analysis_time_s),
                    multipv=self.config.multipv,
                )
            except Exception as exc:
                context.last_error = str(exc)
                await self._event(GameEventName.ANALYSIS_FAILED, {"error": str(exc)})
                raise AnalysisFailedError(f"Stockfish analysis failed: {exc}") from exc
            self._last_analysis = bundle
            context.last_analysis = bundle
            result = bundle.result
            await self._event(
                GameEventName.ANALYSIS_COMPLETED,
                {
                    "position_id": position_id,
                    "best_move": result.best_move_uci,
                    "evaluation": result.evaluation,
                    "depth": result.depth,
                    "elapsed_seconds": result.elapsed_seconds,
                },
            )
            latest = await self._observe_once()
            latest_snapshot = (
                snapshot_from_observation(latest)
                if latest.current_fen is not None
                else None
            )
            if (
                latest_snapshot is None
                or latest_snapshot.position_id != position_id
                or latest_snapshot.fen != board.fen()
            ):
                await self._event(
                    GameEventName.ANALYSIS_STALE,
                    {
                        "expected": position_id,
                        "actual": getattr(latest_snapshot, "position_id", None),
                    },
                )
                raise StaleAnalysisError(
                    "board changed while Stockfish was analyzing",
                    details={"expected_position_id": position_id},
                )
            if not result.best_move_uci:
                raise AnalysisFailedError("Stockfish returned no best move")
            try:
                move = parse_uci(board, result.best_move_uci)
            except Exception as exc:
                raise AnalysisFailedError(
                    f"engine best move is not legal: {result.best_move_uci}"
                ) from exc
            decision = MoveDecision(
                session_id=context.session_id,
                position_id=position_id,
                fen=board.fen(),
                side_to_move="white" if board.turn == chess.WHITE else "black",
                move_uci=move.uci(),
                move_san=to_san(board, move),
                evaluation=result.evaluation,
                score_cp_stm=result.score_cp_stm,
                mate_in_stm=result.mate_in_stm,
                depth=result.depth,
                elapsed_seconds=result.elapsed_seconds,
                engine_name=result.engine_name,
                multipv=self.config.multipv,
                analysis_started_at=started,
                analysis_finished_at=datetime.now(UTC),
                warnings=result.warnings,
            )
            self._metric(
                analysis_ms=round((time.perf_counter() - started_metric) * 1000, 2)
            )
            context.last_decision = decision
            context.record.metadata["last_decision"] = decision.model_dump(mode="json")
            context.record.analysis_count += 1
            await self._sessions.save(context.record)
            return decision

    async def validate(self, decision: MoveDecision) -> bool:
        context = self.context
        started = time.perf_counter()
        if context.state.allowed(GamePhase.VALIDATING_MOVE):
            context.state.transition(GamePhase.VALIDATING_MOVE, "validate candidate")
        board = self._board()
        current_id = context.record.position_id
        if (
            decision.position_id != current_id
            or decision.fen != board.fen()
            or decision.move_uci not in {move.uci() for move in board.legal_moves}
        ):
            await self._event(
                GameEventName.ANALYSIS_STALE,
                {"decision_position": decision.position_id, "current": current_id},
            )
            return False
        self._metric(
            validation_ms=round((time.perf_counter() - started) * 1000, 2)
        )
        await self._event(
            GameEventName.MOVE_VALIDATED,
            {"move": decision.move_san, "uci": decision.move_uci},
        )
        return True

    async def execute(self, decision: MoveDecision) -> ExecutionResult:
        context = self.context
        if self.mode is not GameMode.AUTHORIZED_SANDBOX_EXECUTION:
            raise ExecutionDeniedError("session mode does not allow execution")
        if not self._origin_is_loopback():
            raise ExecutionDeniedError("execution is limited to loopback fixtures")
        context.state.transition(
            GamePhase.AWAITING_EXECUTION_AUTHORIZATION,
            "execution authorization",
        )
        retry_key = idempotency_key(
            context.session_id,
            decision.position_id,
            decision.move_uci,
        )
        if not context.can_start_execution(decision.position_id, retry_key):
            await self._event(
                GameEventName.EXECUTION_DUPLICATE_BLOCKED,
                {"key": retry_key, "position_id": decision.position_id},
            )
            raise DuplicateActionError(
                "duplicate move execution blocked",
                details={"key": retry_key},
            )
        attempt = ExecutionAttempt(
            idempotency_key=retry_key,
            session_id=context.session_id,
            position_id=decision.position_id,
            move_uci=decision.move_uci,
            status="AWAITING_AUTHORIZATION",
        )
        await self._pending.reserve(attempt)
        context.register_attempt(attempt)
        try:
            decision_guard = self._guard.evaluate("game move execution")
            if not decision_guard.allowed:
                await self._event(
                    GameEventName.AUTHORIZATION_DENIED,
                    {"code": decision_guard.code, "reason": decision_guard.reason},
                )
                await self._pending.finish(
                    retry_key,
                    status="REJECTED",
                    delivered=False,
                    verified=False,
                    detail=decision_guard.reason,
                )
                return ExecutionResult(
                    status=ExecutionStatus.REJECTED,
                    delivered=False,
                    verified=False,
                    move_uci=decision.move_uci,
                    move_san=decision.move_san,
                    before_fen=decision.fen,
                    detail=f"{decision_guard.code}: {decision_guard.reason}",
                )
            self._emergency.assert_clear()
            context.state.transition(GamePhase.EXECUTING, "authorized execution")
            calibration, monitor, viewport = await self._execution_context()
            board = self._board()
            move = parse_uci(board, decision.move_uci)
            expected = board.copy()
            expected.push(move)
            target = ExecutionTarget(
                target_id=self.config.target_id,
                origin=self._origin,
                tab_id=self._tab_id or "",
                process_id=self._browser_pid(),
                window_handle=self._window_handle(),
            )
            authorization = issue_local_authorization(
                target,
                ttl_seconds=self._settings.execution.authorization_ttl_seconds,
            )
            request = ExecutionRequest(
                target=target,
                authorization=authorization,
                calibration_id=calibration.calibration_id,
                board_fen=board.fen(),
                uci=move.uci(),
                san=decision.move_san,
                source_square=chess.square_name(move.from_square),
                destination_square=chess.square_name(move.to_square),
                promotion=(
                    chess.piece_symbol(move.promotion)
                    if move.promotion is not None
                    else None
                ),
                promotion_widget_point=None,
                expected_fen_after=expected.fen(),
            )
            validation = self._perception.calibration.validate(
                calibration,
                monitor=monitor,
                frame=self._last_frame,
                detection=self._last_detection,
                viewport=viewport,
            )
            if not validation.valid:
                if self._last_frame is not None:
                    with contextlib.suppress(Exception):
                        self._perception.capture.save_png(
                            self._last_frame,
                            self._settings.data_dir / "phase5-stale-calibration.png",
                        )
                raise CalibrationError(
                    "calibration is stale before execution: "
                    + ", ".join(validation.reasons)
                    + f" (expected={validation.expected_bbox},"
                    + f" actual={validation.actual_bbox},"
                    + f" distance={validation.bbox_distance})",
                    details={
                        "reasons": list(validation.reasons),
                        "expected_bbox": validation.expected_bbox,
                        "actual_bbox": validation.actual_bbox,
                        "bbox_distance": validation.bbox_distance,
                    },
                )
            async def observe_after() -> BoardObservation:
                return await self._observe_once()

            executor = self._executor or self._build_executor()
            started = time.perf_counter()
            execution_started = time.perf_counter()
            result = await executor.execute(
                request,
                observation=self._observation_for_calibration(),
                calibration_validation=validation,
                current_origin=self._origin,
                current_tab_id=self._tab_id or "",
                monitor=monitor,
                process_id=target.process_id,
                observe_after=observe_after,
            )
            self._metric(
                execution_ms=round((time.perf_counter() - execution_started) * 1000, 2)
            )
            context.last_execution = result
            context.record.metadata["last_execution"] = result.model_dump(mode="json")
            context.record.execution_count += 1
            context.record.metadata["last_execution_ms"] = round(
                (time.perf_counter() - started) * 1000,
                2,
            )
            await self._event(
                GameEventName.EXECUTION_FINISHED,
                {
                    "status": result.status.value,
                    "delivered": result.delivered,
                    "verified": result.verified,
                    "detail": result.detail,
                },
            )
            return result
        except Exception as exc:
            await self._pending.finish(
                retry_key,
                status="FAILED",
                delivered=False,
                verified=False,
                detail=str(exc),
            )
            raise

    async def verify(
        self,
        decision: MoveDecision,
        result: ExecutionResult,
    ) -> bool:
        context = self.context
        started = time.perf_counter()
        if context.state.allowed(GamePhase.VERIFYING_EXECUTION):
            context.state.transition(GamePhase.VERIFYING_EXECUTION, "verify")
        key = idempotency_key(
            context.session_id,
            decision.position_id,
            decision.move_uci,
        )
        if result.status is ExecutionStatus.SUCCESS and result.verified:
            await self._pending.finish(
                key,
                status="SUCCESS",
                delivered=result.delivered,
                verified=True,
                detail=result.detail,
            )
            self._metric(
                verification_ms=round((time.perf_counter() - started) * 1000, 2)
            )
            await self._event(GameEventName.VERIFICATION_SUCCEEDED, {"uci": decision.move_uci})
            return True
        if result.status is ExecutionStatus.UNCERTAIN:
            observation = await self._observe_once()
            if observation.current_fen is not None:
                current = snapshot_from_observation(observation)
                expected = self._expected_position(decision)
                if expected is not None and current.position_id == expected.position_id:
                    self._update_position(observation, snapshot=current)
                    await self._pending.finish(
                        key,
                        status="SUCCESS_AFTER_RECONCILE",
                        delivered=result.delivered,
                        verified=True,
                        detail="uncertain click reconciled to expected position",
                    )
                    await self._event(
                        GameEventName.VERIFICATION_SUCCEEDED,
                        {"uci": decision.move_uci, "reconciled": True},
                    )
                    return True
            await self._pending.finish(
                key,
                status="UNCERTAIN",
                delivered=result.delivered,
                verified=False,
                detail=result.detail,
            )
            await self._event(
                GameEventName.EXECUTION_UNCERTAIN,
                {"uci": decision.move_uci, "detail": result.detail},
            )
            return False
        await self._pending.finish(
            key,
            status=result.status.value,
            delivered=result.delivered,
            verified=False,
            detail=result.detail,
        )
        await self._event(GameEventName.VERIFICATION_FAILED, {"detail": result.detail})
        return False

    async def accept_execution(
        self,
        decision: MoveDecision,
        result: ExecutionResult,
    ) -> None:
        context = self.context
        context.executed_positions.add(decision.position_id)
        observation = await self._observe_once()
        if observation.current_fen is not None:
            current = snapshot_from_observation(observation)
            self._update_position(observation, snapshot=current)
            context.record.executed_moves = (
                *context.record.executed_moves,
                decision.move_san,
            )
            context.record.move_count = current.ply
        else:
            actual_fen = result.observed_fen or self._expected_fen(decision)
            if actual_fen:
                board = FenManager(self._settings.chess).parse(actual_fen)
                observed = self._observation_for_fen(board, decision, actual_fen)
                current = snapshot_from_observation(observed)
                self._update_position(observed, snapshot=current)
                context.record.executed_moves = (
                    *context.record.executed_moves,
                    decision.move_san,
                )
        context.record.recovery_count = (
            self._recovery.attempts if self._recovery else 0
        )
        await self._sessions.append_move(
            context.record,
            ply=context.record.ply,
            move_uci=decision.move_uci,
            move_san=decision.move_san,
            position_id=decision.position_id,
            result=result.status.value,
            payload={
                "evaluation": decision.evaluation,
                "depth": decision.depth,
                "elapsed_seconds": decision.elapsed_seconds,
                "execution": result.model_dump(mode="json"),
            },
        )
        self._sessions.save_checkpoint(context.record)
        if context.record.metrics:
            current_metric = context.record.metrics[-1]
            current_metric.total_ms = round(
                (
                    current_metric.observation_ms
                    + current_metric.reconciliation_ms
                    + current_metric.analysis_ms
                    + current_metric.validation_ms
                    + current_metric.authorization_ms
                    + current_metric.execution_ms
                    + current_metric.verification_ms
                ),
                2,
            )
        if self._recovery is not None:
            self._recovery.reset()
        await self._sessions.save(context.record)
        if self._finish_if_game_over():
            return

    async def record_analysis_only(self, decision: MoveDecision) -> None:
        context = self.context
        await self._sessions.append_move(
            context.record,
            ply=context.record.ply,
            move_uci=decision.move_uci,
            move_san=decision.move_san,
            position_id=decision.position_id,
            result="ANALYSIS_ONLY",
            payload={
                "evaluation": decision.evaluation,
                "depth": decision.depth,
                "elapsed_seconds": decision.elapsed_seconds,
            },
        )
        context.record.metadata["last_analysis_only"] = decision.model_dump(mode="json")
        await self._sessions.save(context.record)

    async def fail_cycle(self, reason: str, *, pause: bool = True) -> None:
        context = self.context
        context.last_error = reason
        await self._event(GameEventName.SESSION_ERROR, {"error": reason})
        if self._recovery is not None:
            decision = self._recovery.decide(error=reason)
            if decision.value == "STOP":
                await self._handle_cycle_error(GameStateError(reason))
                return
        if pause:
            await self.pause(reason)
        else:
            await self.pause(reason)

    async def finish_game(
        self,
        termination: GameTermination,
        detail: str = "",
    ) -> None:
        self._finish_game(termination, detail)

    # ------------------------------------------------------------------ helpers

    async def _ensure_browser(self, config: SessionConfig) -> None:
        try:
            await self._connector.connect()
        except (BrowserNotRunningError, BrowserConnectionError):
            if config.target_id != "local-fixture":
                raise
            await self._connector.launch()
            self._owns_browser = True
        tab_id, page = await self._connector.open_page(config.tab_id)
        fixture_url = config.fixture_url or self._settings.game.fixture_url
        if config.target_id == "local-fixture" and fixture_url:
            current = str(getattr(page, "url", ""))
            if current.rstrip("/") != fixture_url.rstrip("/"):
                await page.goto(fixture_url, wait_until="domcontentloaded")
        await page.bring_to_front()
        state = BrowserRegistry(self._settings.data_dir / "browser-state.json").load()
        if state is not None and state.pid is not None:
            window = WindowsWindowInspector().find_window_for_pid(state.pid)
            if window is not None:
                activate_window(window.hwnd)
        await asyncio.sleep(0.5)
        self._tab_id = tab_id
        self._page = page
        self._origin = _origin(str(getattr(page, "url", "")))
        if config.mode is GameMode.AUTHORIZED_SANDBOX_EXECUTION and not self._origin_is_loopback():
            raise ExecutionDeniedError(
                "engine-assisted execution is limited to loopback fixtures"
            )

    async def _ensure_calibration(self, config: SessionConfig) -> None:
        orientation = await self._orientation_for_calibration()
        frame, monitor, detection = await self._capture_board(orientation=orientation)
        viewport = await self._viewport()
        calibration = self._perception.calibration.load()
        validation = None
        if calibration is not None and calibration.orientation == orientation:
            validation = self._perception.calibration.validate(
                calibration,
                monitor=monitor,
                frame=frame,
                detection=detection,
                viewport=viewport,
            )
            if validation.valid:
                self._calibration = calibration
                self._monitor_info = monitor
                return
        if not (config.auto_calibrate and config.target_id == "local-fixture"):
            raise CalibrationError(
                "a fresh calibration is required for this session",
                details={
                    "reasons": (
                        list(validation.reasons)
                        if validation
                        else ["orientation_or_missing_calibration"]
                    )
                },
            )
        self._calibration = self._perception.calibration.create(
            detection=detection,
            monitor=monitor,
            frame=frame,
            orientation=orientation,
            viewport=viewport,
            theme=self._perception.theme.name,
        )
        self._monitor_info = monitor
        await self._event(
            GameEventName.BOARD_DETECTED,
            {
                "bbox": list(detection.bbox or ()),
                "calibration_id": self._calibration.calibration_id,
            },
        )

    async def _orientation_for_calibration(self) -> Orientation:
        try:
            observation = await self._observe_once()
        except Exception:
            return "white"
        return observation.board_orientation or "white"

    async def _capture_board(
        self,
        *,
        orientation: Orientation = "white",
    ) -> tuple[Any, Any, Any]:
        if self._activate_browser_window():
            await asyncio.sleep(0.15)
        frame, monitor = self._perception.snapshot()
        detection = self._perception.detect(frame, monitor, orientation=orientation)
        self._last_frame = frame
        self._last_detection = detection
        if not detection.detected:
            raise PositionUnstableError(
                "board was not detected",
                details={"confidence": detection.confidence},
            )
        return frame, monitor, detection

    async def _viewport(self) -> Any:
        if self._page is None:
            return None
        metrics = await read_viewport_metrics(self._page)
        return viewport_snapshot(metrics)

    async def _execution_context(self) -> tuple[Calibration, Any, Any]:
        if self._calibration is None:
            raise CalibrationError("no active calibration")
        orientation = self._calibration.orientation if self._calibration else "white"
        last_error: Exception | None = None
        for _attempt in range(3):
            try:
                frame, monitor, detection = await self._capture_board(
                    orientation=orientation
                )
                viewport = await self._viewport()
                self._last_frame = frame
                self._last_detection = detection
                return self._calibration, monitor, viewport
            except PositionUnstableError as exc:
                last_error = exc
                self._activate_browser_window()
                await asyncio.sleep(0.2)
        raise PositionUnstableError(
            "board could not be detected before execution",
            details={"error": str(last_error)},
        )

    async def _observe_once(self) -> BoardObservation:
        snapshot = await self._connector.inspect(self._tab_id)
        observation = await self._adapter.observe(snapshot)
        if observation.current_fen is not None:
            self._update_position(observation)
        return observation

    def _update_position(
        self,
        observation: BoardObservation,
        *,
        snapshot: PositionSnapshot | None = None,
    ) -> None:
        context = self.context
        self._last_observation = observation
        if observation.current_fen is None:
            return
        current = snapshot or snapshot_from_observation(observation)
        self._current_snapshot = current
        context.record.current_fen = current.fen
        context.record.position_id = current.position_id
        context.record.ply = current.ply
        context.record.move_count = max(context.record.move_count, current.ply)
        platform_status = observation.metadata.get("platform_status")
        if isinstance(platform_status, str) and platform_status:
            context.record.metadata["platform_status"] = platform_status
        if context.player_color is None and observation.board_orientation:
            context.record.player_color = observation.board_orientation

    def _board(self) -> chess.Board:
        fen = self.context.record.current_fen
        if not fen:
            raise GameStateError("no validated FEN is available")
        return FenManager(self._settings.chess).parse(fen)

    def _observation_for_calibration(self) -> BoardObservation:
        observation = self._last_observation
        if observation is None:
            raise GameStateError("no observation available")
        calibration = self._calibration
        if calibration is None:
            raise CalibrationError("no active calibration")
        return observation.model_copy(
            update={"calibration_id": calibration.calibration_id}
        )

    def _observation_for_fen(
        self,
        board: chess.Board,
        decision: MoveDecision,
        fen: str,
    ) -> BoardObservation:
        return BoardObservation(
            source_tab_id=self._tab_id or "",
            source_url=self._origin,
            current_fen=fen,
            side_to_move="white" if board.turn == chess.WHITE else "black",
            move_history=[*self.context.record.executed_moves, decision.move_san],
            observation_confidence=1.0,
            observation_completeness=ObservationCompleteness.COMPLETE,
            calibration_id=self._calibration.calibration_id if self._calibration else None,
        )

    def _expected_fen(self, decision: MoveDecision) -> str | None:
        board = FenManager(self._settings.chess).parse(decision.fen)
        try:
            move = parse_uci(board, decision.move_uci)
        except Exception:
            return None
        board.push(move)
        return board.fen()

    def _expected_position(self, decision: MoveDecision) -> PositionSnapshot | None:
        fen = self._expected_fen(decision)
        if fen is None:
            return None
        board = FenManager(self._settings.chess).parse(fen)
        return snapshot_from_observation(
            self._observation_for_fen(board, decision, fen)
        )

    def _finish_if_game_over(self) -> bool:
        context = self.context
        if self._finished:
            return True
        board = self._board()
        status = game_status(board)
        platform = str(context.record.metadata.get("platform_status", "")).lower()
        termination = _termination(board, status, platform)
        if termination is None:
            if status.can_claim_draw:
                context.record.warnings = (
                    *context.record.warnings,
                    "claimable_draw_available",
                )
            return False
        self._finish_game(termination, status.termination or platform or "game over")
        return True

    def _finish_game(self, termination: GameTermination, detail: str = "") -> None:
        context = self.context
        if self._finished:
            return
        if not context.state.allowed(GamePhase.GAME_FINISHED):
            if context.state.allowed(GamePhase.WAITING_FOR_OPPONENT):
                context.state.transition(GamePhase.WAITING_FOR_OPPONENT, "finish")
            elif context.state.allowed(GamePhase.RECONCILING_POSITION):
                context.state.transition(GamePhase.RECONCILING_POSITION, "finish")
        context.state.transition(GamePhase.GAME_FINISHED, detail or termination.value)
        context.finish(termination, detail)
        self._finished = True
        self._sessions.save_checkpoint(context.record)
        asyncio.create_task(
            self._sessions.append_event(
                context.session_id,
                GameEventName.GAME_OVER,
                {"termination": termination.value, "detail": detail},
            )
        )

    async def _event(self, event_type: str, payload: dict[str, object]) -> None:
        context = self._context
        if context is None:
            return
        context.last_event = event_type
        context.touch()
        await self._sessions.append_event(context.session_id, event_type, payload)

    async def _position_failure(
        self,
        reason: str,
        *,
        status: PositionStatus = PositionStatus.UNKNOWN,
    ) -> None:
        context = self.context
        context.last_error = reason
        await self._event(GameEventName.POSITION_DESYNC, {"reason": reason})
        if self._recovery is not None:
            self._recovery.record_failure(reason)
            if self._recovery.attempts > self._settings.game.max_recoveries:
                await self._handle_cycle_error(GameStateError(reason))
                return
        await self.pause(reason)

    async def _handle_cycle_error(self, exc: Exception) -> None:
        context = self._context
        if context is None:
            return
        context.last_error = str(exc)
        with contextlib.suppress(Exception):
            context.state.fail(str(exc))
        context.record.status = SessionStatus.ERROR
        context.record.termination = GameTermination.ERROR
        context.record.termination_detail = str(exc)
        await self._sessions.save(context.record)
        self._sessions.save_checkpoint(context.record)
        await self._sessions.append_event(
            context.session_id,
            GameEventName.SESSION_ERROR,
            {"error": str(exc)},
        )
        self._finished = True

    async def _emergency_shutdown(self, reason: str) -> None:
        context = self._context
        if context is None:
            return
        context.emergency_requested = True
        context.record.termination = GameTermination.EMERGENCY_STOP
        context.record.termination_detail = reason
        self._emergency.engage(reason)
        self._mouse.release_all()
        await self._sessions.append_event(
            context.session_id,
            GameEventName.EMERGENCY_STOP,
            {"reason": reason},
        )
        if context.state.phase not in {GamePhase.STOPPED, GamePhase.STOPPING}:
            with contextlib.suppress(Exception):
                context.state.stop(reason)
        self._finished = True

    async def _fail_start(self, exc: Exception) -> None:
        context = self._context
        if context is None:
            return
        with contextlib.suppress(Exception):
            context.state.fail(str(exc))
        context.record.status = SessionStatus.ERROR
        context.record.termination = GameTermination.ERROR
        context.record.termination_detail = str(exc)
        await self._sessions.save(context.record)
        await self._sessions.append_event(
            context.session_id,
            GameEventName.SESSION_ERROR,
            {"error": str(exc)},
        )
        self._sessions.registry.release(context.session_id)

    async def _baseline_snapshot(self) -> SessionBaseline:
        viewport = await self._viewport()
        return SessionBaseline(
            tab_id=self._tab_id or "",
            url=self._origin,
            viewport_width=viewport.width if viewport else 0,
            viewport_height=viewport.height if viewport else 0,
            device_scale_factor=viewport.device_scale_factor if viewport else 1.0,
            calibration_id=self._calibration.calibration_id if self._calibration else None,
            monitor_id=self._monitor_info.monitor_id if self._monitor_info else None,
            position_id=self.context.record.position_id,
        )

    def _metric(self, **values: float) -> None:
        if not self.context.record.metrics:
            return
        metric = self.context.record.metrics[-1]
        for key, value in values.items():
            if hasattr(metric, key):
                setattr(metric, key, value)

    def _origin_is_loopback(self) -> bool:
        host = (urlparse(self._origin).hostname or "").lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    def _activate_browser_window(self) -> bool:
        window = self._window_handle()
        if window is None:
            return False
        with contextlib.suppress(Exception):
            if int(ctypes.windll.user32.GetForegroundWindow() or 0) == window:
                return False
        with contextlib.suppress(Exception):
            activate_window(window)
            return True
        return False

    def _browser_pid(self) -> int | None:
        state = BrowserRegistry(self._settings.data_dir / "browser-state.json").load()
        return state.pid if state is not None else None

    def _window_handle(self) -> int | None:
        state = BrowserRegistry(self._settings.data_dir / "browser-state.json").load()
        if state is None or state.pid is None:
            return None
        window = WindowsWindowInspector().find_window_for_pid(state.pid)
        return window.hwnd if window is not None else None

    def _build_executor(self) -> MoveExecutor:
        authorizer = ExecutionAuthorizer(self._settings.execution, self._guard)
        return MoveExecutor(
            self._settings.execution,
            mouse=self._mouse,
            calibration_manager=self._perception.calibration,
            authorizer=authorizer,
            auditor=ExecutionAuditor(self._settings.data_dir / "execution-audit.jsonl"),
        )

    def _default_monitor(
        self,
        config: SessionConfig,
        tab_id: str | None,
    ) -> GameMonitor:
        del config
        return GameMonitor(
            self._connector,
            self._adapter,
            self._settings.game,
            tab_id=tab_id,
        )


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _termination(
    board: chess.Board,
    status: Any,
    platform: str,
) -> GameTermination | None:
    if board.is_checkmate():
        return GameTermination.CHECKMATE
    if board.is_stalemate():
        return GameTermination.STALEMATE
    if board.is_insufficient_material():
        return GameTermination.INSUFFICIENT_MATERIAL
    if board.is_seventyfive_moves():
        return GameTermination.SEVENTY_FIVE_MOVE
    if board.is_fivefold_repetition():
        return GameTermination.FIVEFOLD_REPETITION
    if platform in {"checkmate"}:
        return GameTermination.CHECKMATE
    if platform in {"resigned", "resignation"}:
        return GameTermination.PLATFORM_RESIGNATION
    if platform in {"timeout", "time forfeit"}:
        return GameTermination.PLATFORM_TIMEOUT
    if platform in {"abandoned", "aborted"}:
        return GameTermination.PLATFORM_ABANDONED
    if platform == "draw":
        return GameTermination.CLAIMABLE_DRAW
    return None
