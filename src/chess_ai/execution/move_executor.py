"""Guarded move executor for authorized local chess fixtures."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

import chess

from chess_ai.chess.board_observation import BoardObservation
from chess_ai.chess.fen_manager import FenManager
from chess_ai.core.config import ExecutionSettings
from chess_ai.execution.authorization import (
    ExecutionAuditor,
    ExecutionAuthorizer,
)
from chess_ai.execution.coordinate_mapper import ScreenCoordinateMapper
from chess_ai.execution.execution_models import (
    AuthorizationDecision,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
)
from chess_ai.execution.execution_verifier import ExecutionVerifier
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.execution.mouse_models import MouseOperationResult
from chess_ai.perception.calibration import CalibrationManager
from chess_ai.perception.calibration_models import CalibrationValidation
from chess_ai.perception.perception_models import MonitorInfo

ObserveAfter = Callable[[], Awaitable[BoardObservation]]


class MoveExecutor:
    def __init__(
        self,
        settings: ExecutionSettings,
        *,
        mouse: WindowsMouseController,
        calibration_manager: CalibrationManager,
        authorizer: ExecutionAuthorizer,
        verifier: ExecutionVerifier | None = None,
        auditor: ExecutionAuditor | None = None,
        fen_manager: FenManager | None = None,
    ) -> None:
        self._settings = settings
        self._mouse = mouse
        self._calibrations = calibration_manager
        self._authorizer = authorizer
        self._verifier = verifier or ExecutionVerifier()
        self._auditor = auditor
        self._fen = fen_manager or FenManager()

    async def execute(
        self,
        request: ExecutionRequest,
        *,
        observation: BoardObservation,
        calibration_validation: CalibrationValidation,
        current_origin: str,
        current_tab_id: str,
        monitor: MonitorInfo,
        process_id: int | None = None,
        observe_after: ObserveAfter | None = None,
    ) -> ExecutionResult:
        before_fen = request.board_fen
        expected_fen = request.expected_fen_after
        try:
            board = self._fen.parse(before_fen)
            move = chess.Move.from_uci(request.uci)
            if move not in board.legal_moves:
                return self._reject(request, before_fen, "move is illegal in the supplied FEN")
            expected_board = board.copy()
            san = expected_board.san(move)
            expected_board.push(move)
            if request.source_square != chess.square_name(move.from_square):
                return self._reject(request, before_fen, "source square does not match UCI")
            if request.destination_square != chess.square_name(move.to_square):
                return self._reject(request, before_fen, "destination square does not match UCI")
            if move.promotion is not None:
                expected_promotion = chess.piece_symbol(move.promotion)
                if request.promotion is None:
                    return self._reject(
                        request,
                        before_fen,
                        "promotion move requires an explicit promotion choice",
                    )
                if request.promotion.lower() != expected_promotion.lower():
                    return self._reject(
                        request,
                        before_fen,
                        "promotion choice does not match the UCI move",
                    )
                if request.promotion_widget_point is None:
                    return self._reject(
                        request,
                        before_fen,
                        "promotion UI target is not mapped",
                    )
            elif request.promotion:
                return self._reject(
                    request,
                    before_fen,
                    "promotion was supplied but not legal",
                )
            expected_fen = request.expected_fen_after or expected_board.fen()
            if expected_fen != expected_board.fen():
                return self._reject(
                    request,
                    before_fen,
                    "expected FEN does not match the legal move result",
                )
        except Exception as exc:
            return self._reject(request, before_fen, f"invalid request: {exc}")

        calibration = self._calibrations.load()
        if calibration is None or calibration.calibration_id != request.calibration_id:
            return self._reject(request, before_fen, "calibration is missing or changed")
        if observation.calibration_id != request.calibration_id:
            return self._reject(request, before_fen, "observation is not tied to calibration")
        observation = observation.model_copy(update={"calibration_id": request.calibration_id})

        decision = self._authorizer.authorize(
            target=request.target,
            authorization=request.authorization,
            calibration_id=request.calibration_id,
            calibration_validation=calibration_validation,
            observation=observation,
            current_origin=current_origin,
            current_tab_id=current_tab_id,
            requested_fen=before_fen,
            process_id=process_id,
        )
        if not decision.allowed:
            return self._denied(request, before_fen, expected_fen, decision)

        mapper = ScreenCoordinateMapper(calibration)
        source = mapper.square_center(request.source_square, monitor=monitor)
        target = mapper.square_center(request.destination_square, monitor=monitor)
        if not source.valid or source.point is None:
            return self._denied_decision(
                request,
                before_fen,
                expected_fen,
                "source_coordinate_invalid",
                source.reason,
            )
        if not target.valid or target.point is None:
            return self._denied_decision(
                request,
                before_fen,
                expected_fen,
                "target_coordinate_invalid",
                target.reason,
            )
        promotion_point = None
        if move.promotion is not None:
            promotion_point = request.promotion_widget_point
            if promotion_point is not None and not (
                monitor.left <= promotion_point.x < monitor.left + monitor.width
                and monitor.top <= promotion_point.y < monitor.top + monitor.height
            ):
                return self._denied_decision(
                    request,
                    before_fen,
                    expected_fen,
                    "promotion_coordinate_invalid",
                    "promotion widget is outside the monitor",
                )

        operations: list[MouseOperationResult] = []
        delivered = False
        try:
            if self._settings.click_strategy == "drag":
                await self._mouse.drag(
                    source.point.x,
                    source.point.y,
                    target.point.x,
                    target.point.y,
                )
                operations.append(
                    MouseOperationResult(
                        success=True,
                        delivered=True,
                        verified=True,
                        operation="drag",
                        point=target.point,
                        detail="drag delivered",
                    )
                )
                delivered = True
            else:
                source_result = await self._mouse.move_checked(source.point.x, source.point.y)
                operations.append(source_result)
                if not source_result.verified:
                    return self._failed(
                        request,
                        before_fen,
                        expected_fen,
                        "pointer did not reach source square: "
                        + "; ".join(item.detail for item in operations),
                        operations,
                    )
                click_source = await self._mouse.click_checked(
                    source.point.x,
                    source.point.y,
                )
                operations.append(click_source)
                await asyncio.sleep(self._settings.click_settle_ms / 1000)
                target_result = await self._mouse.move_checked(target.point.x, target.point.y)
                operations.append(target_result)
                if not target_result.verified:
                    return self._failed(
                        request,
                        before_fen,
                        expected_fen,
                        "pointer did not reach target square: "
                        + "; ".join(item.detail for item in operations),
                        operations,
                    )
                click_target = await self._mouse.click_checked(
                    target.point.x,
                    target.point.y,
                )
                operations.append(click_target)
                delivered = True
                if promotion_point is not None:
                    await asyncio.sleep(self._settings.click_settle_ms / 1000)
                    operations.append(
                        await self._mouse.click_checked(
                            promotion_point.x,
                            promotion_point.y,
                        )
                    )
            await asyncio.sleep(self._settings.click_settle_ms / 1000)

            observed = await self._observe(observe_after, self._settings.verification_timeout_ms)
            if observed is None:
                return self._uncertain(
                    request,
                    before_fen,
                    expected_fen,
                    "post-move observation is unavailable",
                    operations,
                )
            verification = self._verifier.verify(
                before_fen=before_fen,
                expected_fen_after=expected_fen,
                actual=observed,
                expected_move_uci=request.uci,
            )
            deadline = time.monotonic() + (
                self._settings.verification_timeout_ms / 1000
            )
            while (
                verification.status
                in {ExecutionStatus.UNCERTAIN, ExecutionStatus.POSITION_CHANGED}
                and time.monotonic() < deadline
            ):
                await asyncio.sleep(0.08)
                remaining_ms = max(
                    100,
                    int((deadline - time.monotonic()) * 1000),
                )
                observed = await self._observe(observe_after, remaining_ms)
                if observed is None:
                    break
                verification = self._verifier.verify(
                    before_fen=before_fen,
                    expected_fen_after=expected_fen,
                    actual=observed,
                    expected_move_uci=request.uci,
                )
            status = verification.status
            result = ExecutionResult(
                status=status,
                delivered=delivered,
                verified=verification.verified,
                move_uci=request.uci,
                move_san=request.san or san,
                before_fen=before_fen,
                expected_fen_after=expected_fen,
                observed_fen=verification.actual_fen,
                detail=verification.detail,
                mouse_operations=tuple(operations),
                verification=verification,
                warnings=verification.warnings,
            )
            self._audit(request, result)
            return result
        except TimeoutError:
            return self._timeout(request, before_fen, expected_fen, operations)
        except Exception as exc:
            return self._failed(
                request,
                before_fen,
                expected_fen,
                f"execution failed: {exc}",
                operations,
            )
        finally:
            self._mouse.release_all()

    def _audit(self, request: ExecutionRequest, result: ExecutionResult) -> None:
        if self._auditor is not None:
            self._auditor.record(
                {
                    "event": "execution.result",
                    "target": request.target.model_dump(),
                    "authorization_id": request.authorization.authorization_id,
                    "uci": request.uci,
                    "status": result.status.value,
                    "verified": result.verified,
                    "delivered": result.delivered,
                }
            )

    @staticmethod
    async def _observe(
        callback: ObserveAfter | None,
        timeout_ms: int,
    ) -> BoardObservation | None:
        if callback is None:
            return None
        try:
            return await asyncio.wait_for(callback(), timeout=timeout_ms / 1000)
        except Exception:
            return None

    def _reject(self, request: ExecutionRequest, before_fen: str, detail: str) -> ExecutionResult:
        result = ExecutionResult(
            status=ExecutionStatus.REJECTED,
            delivered=False,
            verified=False,
            move_uci=request.uci,
            move_san=request.san,
            before_fen=before_fen,
            expected_fen_after=request.expected_fen_after,
            detail=detail,
        )
        self._audit(request, result)
        return result

    def _denied(
        self,
        request: ExecutionRequest,
        before_fen: str,
        expected_fen: str,
        decision: AuthorizationDecision,
    ) -> ExecutionResult:
        return self._denied_decision(
            request,
            before_fen,
            expected_fen,
            decision.code,
            decision.reason,
        )

    def _denied_decision(
        self,
        request: ExecutionRequest,
        before_fen: str,
        expected_fen: str,
        code: str,
        reason: str,
    ) -> ExecutionResult:
        result = ExecutionResult(
            status=ExecutionStatus.REJECTED,
            delivered=False,
            verified=False,
            move_uci=request.uci,
            move_san=request.san,
            before_fen=before_fen,
            expected_fen_after=expected_fen,
            detail=f"{code}: {reason}",
        )
        self._audit(request, result)
        return result

    def _failed(
        self,
        request: ExecutionRequest,
        before_fen: str,
        expected_fen: str,
        detail: str,
        operations: list[MouseOperationResult],
    ) -> ExecutionResult:
        result = ExecutionResult(
            status=ExecutionStatus.FAILED,
            delivered=any(item.delivered for item in operations),
            verified=False,
            move_uci=request.uci,
            move_san=request.san,
            before_fen=before_fen,
            expected_fen_after=expected_fen,
            detail=detail,
            mouse_operations=tuple(operations),
        )
        self._audit(request, result)
        return result

    def _uncertain(
        self,
        request: ExecutionRequest,
        before_fen: str,
        expected_fen: str,
        detail: str,
        operations: list[MouseOperationResult],
    ) -> ExecutionResult:
        result = ExecutionResult(
            status=ExecutionStatus.UNCERTAIN,
            delivered=any(item.delivered for item in operations),
            verified=False,
            move_uci=request.uci,
            move_san=request.san,
            before_fen=before_fen,
            expected_fen_after=expected_fen,
            detail=detail,
            mouse_operations=tuple(operations),
        )
        self._audit(request, result)
        return result

    def _timeout(
        self,
        request: ExecutionRequest,
        before_fen: str,
        expected_fen: str,
        operations: list[MouseOperationResult],
    ) -> ExecutionResult:
        result = ExecutionResult(
            status=ExecutionStatus.TIMEOUT,
            delivered=any(item.delivered for item in operations),
            verified=False,
            move_uci=request.uci,
            move_san=request.san,
            before_fen=before_fen,
            expected_fen_after=expected_fen,
            detail="execution verification timed out",
            mouse_operations=tuple(operations),
        )
        self._audit(request, result)
        return result
