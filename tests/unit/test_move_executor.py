"""Move executor tests with fake mouse/authorizer (no real input)."""

from __future__ import annotations

from pathlib import Path

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.core.config import ExecutionSettings
from chess_ai.execution.authorization import ExecutionAuditor, issue_local_authorization
from chess_ai.execution.execution_models import (
    AuthorizationDecision,
    ExecutionRequest,
    ExecutionStatus,
)
from chess_ai.execution.mouse_models import (
    ExecutionTarget,
    MouseOperationResult,
    MousePoint,
)
from chess_ai.execution.move_executor import MoveExecutor
from chess_ai.perception.calibration_models import (
    Calibration,
    CalibrationState,
    CalibrationValidation,
)
from tests.perception_support import monitor

CALIBRATION_ID = "cal_x"
ORIGIN = "http://127.0.0.1:8765"
START_FEN = chess.STARTING_FEN


def _calibration(*, left: int = 40, top: int = 30) -> Calibration:
    return Calibration(
        calibration_id=CALIBRATION_ID,
        bbox=(left, top, 400, 400),
        corners=((left, top), (left + 400, top), (left + 400, top + 400), (left, top + 400)),
        square_width=50.0,
        square_height=50.0,
        orientation="white",
        monitor_id="\\\\.\\DISPLAY1",
        monitor_left=0,
        monitor_top=0,
        dpi_scale=1.0,
        screenshot_width=1536,
        screenshot_height=864,
    )


class FakeCalibrationManager:
    def __init__(self, calibration: Calibration | None) -> None:
        self._calibration = calibration

    def load(self) -> Calibration | None:
        return self._calibration


class FakeMouse:
    def __init__(self, *, verified: bool = True) -> None:
        self.verified = verified
        self.calls: list[tuple[object, ...]] = []
        self.released = False

    async def move_checked(self, x: int, y: int) -> MouseOperationResult:
        self.calls.append(("move", x, y))
        return MouseOperationResult(
            success=True,
            delivered=True,
            verified=self.verified,
            operation="move",
            point=MousePoint(x=x, y=y),
            detail="cursor_verified" if self.verified else "cursor_mismatch",
        )

    async def click_checked(self, x: int, y: int, *, button: str = "left") -> MouseOperationResult:
        self.calls.append(("click", x, y, button))
        return MouseOperationResult(
            success=True,
            delivered=True,
            verified=True,
            operation="click",
            point=MousePoint(x=x, y=y),
            detail="delivered",
        )

    async def drag(
        self,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        *,
        button: str = "left",
    ) -> None:
        self.calls.append(("drag", from_x, from_y, to_x, to_y, button))

    def release_all(self) -> bool:
        self.released = True
        self.calls.append(("release_all",))
        return True


class FakeAuthorizer:
    def __init__(self, decision: AuthorizationDecision) -> None:
        self._decision = decision
        self.seen: dict[str, object] = {}

    def authorize(self, **kwargs: object) -> AuthorizationDecision:
        self.seen = kwargs
        return self._decision


def _target() -> ExecutionTarget:
    return ExecutionTarget(
        target_id="local-fixture",
        origin=ORIGIN,
        tab_id="tab-1",
        process_id=42,
    )


def _after_fen(uci: str = "e2e4", fen: str = START_FEN) -> tuple[str, str]:
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    san = board.san(move)
    board.push(move)
    return board.fen(), san


def _request(
    *,
    uci: str = "e2e4",
    fen: str = START_FEN,
    expected_fen: str | None = None,
    source: str | None = None,
    destination: str | None = None,
    promotion: str | None = None,
    promotion_point: MousePoint | None = None,
) -> ExecutionRequest:
    move = chess.Move.from_uci(uci)
    after, san = _after_fen(uci, fen)
    return ExecutionRequest(
        target=_target(),
        authorization=issue_local_authorization(_target()),
        calibration_id=CALIBRATION_ID,
        board_fen=fen,
        uci=uci,
        san=san,
        source_square=source or chess.square_name(move.from_square),
        destination_square=destination or chess.square_name(move.to_square),
        promotion=promotion,
        promotion_widget_point=promotion_point,
        expected_fen_after=expected_fen or after,
    )


def _observation(fen: str | None = START_FEN) -> BoardObservation:
    return BoardObservation(
        source_tab_id="tab-1",
        source_url=ORIGIN + "/index.html",
        current_fen=fen,
        side_to_move="white",
        observation_confidence=0.99,
        observation_completeness=ObservationCompleteness.COMPLETE,
        calibration_id=CALIBRATION_ID,
    )


def _validation() -> CalibrationValidation:
    return CalibrationValidation(valid=True, state=CalibrationState.ACTIVE)


def _executor(
    *,
    mouse: FakeMouse,
    calibration: Calibration | None = None,
    decision: AuthorizationDecision | None = None,
    auditor: ExecutionAuditor | None = None,
    settings: ExecutionSettings | None = None,
) -> tuple[MoveExecutor, FakeAuthorizer]:
    authorizer = FakeAuthorizer(
        decision
        or AuthorizationDecision(
            allowed=True,
            code="allowed",
            reason="test",
            origin_scope="local",
        )
    )
    executor = MoveExecutor(
        settings or ExecutionSettings(mouse_execution_mode="enabled"),  # type: ignore[arg-type]
        mouse=mouse,  # type: ignore[arg-type]
        calibration_manager=FakeCalibrationManager(calibration or _calibration()),  # type: ignore[arg-type]
        authorizer=authorizer,  # type: ignore[arg-type]
        auditor=auditor,
    )
    return executor, authorizer


async def _observe_returning(fen: str | None):
    async def callback() -> BoardObservation:
        return _observation(fen)

    return callback


async def test_successful_click_move_is_verified_and_released(tmp_path: Path) -> None:
    mouse = FakeMouse()
    auditor = ExecutionAuditor(tmp_path / "audit.jsonl")
    executor, _ = _executor(mouse=mouse, auditor=auditor)
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
        process_id=42,
        observe_after=await _observe_returning(_after_fen()[0]),
    )
    assert result.status is ExecutionStatus.SUCCESS
    assert result.verified is True
    assert result.delivered is True
    assert result.move_san == "e4"
    assert mouse.released is True
    assert [call[0] for call in mouse.calls] == [
        "move",
        "click",
        "move",
        "click",
        "release_all",
    ]
    assert auditor.path.is_file()


async def test_drag_strategy_uses_one_drag_and_releases() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(
        mouse=mouse,
        settings=ExecutionSettings(
            mouse_execution_mode="enabled",  # type: ignore[arg-type]
            click_strategy="drag",
        ),
    )
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
        process_id=42,
        observe_after=await _observe_returning(_after_fen()[0]),
    )
    assert result.status is ExecutionStatus.SUCCESS
    assert [call[0] for call in mouse.calls] == ["drag", "release_all"]


async def test_illegal_move_is_rejected_without_mouse_input() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    request = _request(uci="e2e4", fen=chess.STARTING_FEN)
    request = request.model_copy(update={"uci": "e2e5"})
    result = await executor.execute(
        request,
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
        process_id=42,
    )
    assert result.status is ExecutionStatus.REJECTED
    assert mouse.calls == []


async def test_expected_fen_mismatch_is_rejected() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    request = _request().model_copy(update={"expected_fen_after": START_FEN})
    result = await executor.execute(
        request,
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert "expected FEN" in result.detail
    assert mouse.calls == []


async def test_source_or_destination_mismatch_is_rejected() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(source="e4"),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert "source square" in result.detail


async def test_authorizer_denial_is_rejected_without_input() -> None:
    mouse = FakeMouse()
    executor, authorizer = _executor(
        mouse=mouse,
        decision=AuthorizationDecision(
            allowed=False,
            code="origin_changed",
            reason="origin changed",
            origin_scope="local",
        ),
    )
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin="http://127.0.0.1:1",
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert result.detail == "origin_changed: origin changed"
    assert authorizer.seen["current_origin"] == "http://127.0.0.1:1"
    assert mouse.calls == []


async def test_missing_calibration_is_rejected() -> None:
    mouse = FakeMouse()
    authorizer = FakeAuthorizer(
        AuthorizationDecision(allowed=True, code="allowed", reason="test")
    )
    executor = MoveExecutor(
        ExecutionSettings(mouse_execution_mode="enabled"),  # type: ignore[arg-type]
        mouse=mouse,  # type: ignore[arg-type]
        calibration_manager=FakeCalibrationManager(None),  # type: ignore[arg-type]
        authorizer=authorizer,  # type: ignore[arg-type]
    )
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert "calibration is missing" in result.detail


async def test_mapped_point_outside_monitor_is_rejected() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(width=100, height=100),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert "coordinate_invalid" in result.detail
    assert mouse.calls == []


async def test_pointer_verification_failure_is_failed() -> None:
    mouse = FakeMouse(verified=False)
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.FAILED
    assert "pointer did not reach source square" in result.detail
    assert mouse.released is True


async def test_wrong_post_move_position_is_position_changed() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
        observe_after=await _observe_returning(START_FEN),
    )
    assert result.status is ExecutionStatus.POSITION_CHANGED
    assert result.verified is False


async def test_missing_post_observation_is_uncertain() -> None:
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(),
        observation=_observation(),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.UNCERTAIN
    assert result.delivered is True


async def test_promotion_without_widget_is_rejected(tmp_path: Path) -> None:
    fen = "7k/P7/8/8/8/8/8/K7 w - - 0 1"
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(uci="a7a8q", fen=fen, promotion="q"),
        observation=_observation(fen),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert "promotion UI target" in result.detail
    assert mouse.calls == []


async def test_promotion_outside_monitor_is_rejected() -> None:
    fen = "7k/P7/8/8/8/8/8/K7 w - - 0 1"
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    result = await executor.execute(
        _request(
            uci="a7a8q",
            fen=fen,
            promotion="q",
            promotion_point=MousePoint(x=5000, y=5000),
        ),
        observation=_observation(fen),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
    )
    assert result.status is ExecutionStatus.REJECTED
    assert "promotion_coordinate_invalid" in result.detail


async def test_promotion_inside_monitor_is_clicked() -> None:
    fen = "7k/P7/8/8/8/8/8/K7 w - - 0 1"
    mouse = FakeMouse()
    executor, _ = _executor(mouse=mouse)
    expected, _ = _after_fen("a7a8q", fen)
    result = await executor.execute(
        _request(
            uci="a7a8q",
            fen=fen,
            promotion="q",
            promotion_point=MousePoint(x=800, y=500),
        ),
        observation=_observation(fen),
        calibration_validation=_validation(),
        current_origin=ORIGIN,
        current_tab_id="tab-1",
        monitor=monitor(),
        observe_after=await _observe_returning(expected),
    )
    assert result.status is ExecutionStatus.SUCCESS
    assert any(call[0] == "click" and call[1:3] == (800, 500) for call in mouse.calls)
