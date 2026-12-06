"""Perception orchestration, DOM/vision reconciliation, and observation tests."""

from __future__ import annotations

from pathlib import Path

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.core.config import ChessSettings, PerceptionSettings
from chess_ai.perception.board_orientation import OrientationResolver
from chess_ai.perception.calibration_models import Calibration, CalibrationState
from chess_ai.perception.perception_manager import PerceptionManager
from chess_ai.perception.perception_models import (
    PerceptionSource,
    PerceptionStatus,
    VisualBoard,
)
from tests.perception_support import (
    STARTING_PIECES,
    frame,
    make_board_image,
    monitor,
)

START_FEN = chess.STARTING_FEN


class FakeCapture:
    def __init__(self, image) -> None:
        self.image = image
        self.saved: list[Path] = []

    def list_monitors(self):
        return [monitor()]

    def capture_monitor(self, monitor_id=None):
        return frame(self.image, monitor_id=monitor_id or "\\\\.\\DISPLAY1")

    def save_png(self, captured, path: Path) -> Path:
        self.saved.append(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"png")
        return path


def _manager(tmp_path: Path, pieces=STARTING_PIECES) -> PerceptionManager:
    image = make_board_image(
        width=400,
        height=400,
        left=40,
        top=30,
        canvas_width=600,
        canvas_height=500,
        pieces=pieces,
    )
    return PerceptionManager(
        PerceptionSettings(),
        ChessSettings(),
        data_dir=tmp_path,
        capture=FakeCapture(image),  # type: ignore[arg-type]
    )


def _dom(fen: str = START_FEN, **updates: object) -> BoardObservation:
    base = BoardObservation(
        source_tab_id="tab-1",
        source_url="http://127.0.0.1:8765/index.html",
        current_fen=fen,
        piece_positions=dict(STARTING_PIECES),
        side_to_move="white",
        board_orientation="white",
        observation_confidence=0.99,
        observation_completeness=ObservationCompleteness.COMPLETE,
        source_type="DOM",
    )
    return base.model_copy(update=updates)


def _calibration(state: CalibrationState = CalibrationState.ACTIVE) -> Calibration:
    return Calibration(
        calibration_id="cal_x",
        bbox=(40, 30, 400, 400),
        corners=((40, 30), (440, 30), (440, 430), (40, 430)),
        square_width=50.0,
        square_height=50.0,
        orientation="white",
        monitor_id="\\\\.\\DISPLAY1",
        screenshot_width=600,
        screenshot_height=500,
        state=state,
    )


def test_status_reports_monitor_and_calibration(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    payload = manager.status()
    assert payload["capture"] == "available"
    assert payload["monitors"] == 1
    assert payload["theme"] == "standard"
    assert payload["calibration_id"] is None


def test_snapshot_detect_and_recognize_use_the_capture(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    assert detection.detected is True
    assert detection.bbox is not None
    visual = manager.recognize_visual(captured, detection)
    assert visual.piece_map == STARTING_PIECES
    assert visual.status is PerceptionStatus.VALID


def test_recognize_visual_reports_missing_board_honestly(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    missing = detection.model_copy(update={"detected": False, "bbox": None})
    visual = manager.recognize_visual(captured, missing)
    assert visual.status is PerceptionStatus.BOARD_NOT_DETECTED
    assert "board_not_detected" in visual.warnings


def test_dom_and_vision_agree_on_complete_position(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    visual = manager.recognize_visual(captured, detection)
    result = manager.combine(
        dom=_dom(),
        visual=visual,
        calibration=_calibration(),
        detection=detection,
    )
    client = manager.to_observation(
        result,
        visual=visual,
        dom=_dom(),
        calibration=_calibration(),
        screenshot_reference="shot.png",
        source_tab_id="tab-1",
        source_url="http://127.0.0.1:8765/index.html",
    )
    assert result.status is PerceptionStatus.VALID
    assert result.source is PerceptionSource.HYBRID
    assert result.reconciliation is not None
    assert result.reconciliation.matches is True
    assert client.observation_completeness is ObservationCompleteness.COMPLETE
    assert client.current_fen == START_FEN
    assert client.analysis_ready is True
    assert client.calibration_id == "cal_x"
    assert client.board_bbox == (40, 30, 400, 400)


def test_visual_only_metadata_cannot_be_complete(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    visual = manager.recognize_visual(captured, detection)
    result = manager.combine(dom=None, visual=visual, calibration=_calibration())
    client = manager.to_observation(
        result,
        visual=visual,
        dom=None,
        calibration=_calibration(),
        screenshot_reference=None,
        source_tab_id="tab-1",
        source_url="http://127.0.0.1:8765/index.html",
    )
    assert result.status is PerceptionStatus.INCOMPLETE
    assert result.source is PerceptionSource.VISION
    assert client.observation_completeness is ObservationCompleteness.INCOMPLETE
    assert client.analysis_ready is False
    assert "castling_rights_unknown" in client.warnings
    assert "vision_only_metadata_incomplete" in client.warnings
    assert "side_to_move_unknown" in client.warnings
    assert client.current_fen is None


def test_dom_vision_mismatch_is_a_position_desync(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    visual = manager.recognize_visual(captured, detection)
    after = chess.Board()
    after.push(chess.Move.from_uci("e2e4"))
    changed = _dom(fen=after.fen())
    result = manager.combine(
        dom=changed,
        visual=visual,
        calibration=_calibration(),
    )
    assert result.status is PerceptionStatus.POSITION_DESYNC
    assert result.reconciliation is not None
    assert "e2" in result.reconciliation.piece_mismatches
    client = manager.to_observation(
        result,
        visual=visual,
        dom=changed,
        calibration=_calibration(),
        screenshot_reference=None,
        source_tab_id="tab-1",
        source_url="http://127.0.0.1:8765/index.html",
    )
    assert client.observation_completeness is ObservationCompleteness.POSITION_DESYNC
    assert client.observation_confidence == 0.0
    assert client.analysis_ready is False


def test_stale_calibration_overrides_valid_boards(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    visual = manager.recognize_visual(captured, detection)
    result = manager.combine(
        dom=_dom(),
        visual=visual,
        calibration=_calibration(CalibrationState.STALE),
    )
    assert result.status is PerceptionStatus.CALIBRATION_STALE


def test_low_confidence_visual_board_stays_low_confidence(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    captured, info = manager.snapshot()
    detection = manager.detect(captured, info)
    visual = manager.recognize_visual(captured, detection)
    low = visual.model_copy(update={"status": PerceptionStatus.LOW_CONFIDENCE})
    result = manager.combine(dom=_dom(), visual=low, calibration=_calibration())
    assert result.status is PerceptionStatus.LOW_CONFIDENCE
    client = manager.to_observation(
        result,
        visual=low,
        dom=_dom(),
        calibration=_calibration(),
        screenshot_reference=None,
        source_tab_id="tab-1",
        source_url="http://127.0.0.1:8765/index.html",
    )
    assert client.observation_completeness is ObservationCompleteness.INCOMPLETE


def test_orientation_resolution_prefers_dom_then_calibration() -> None:
    resolver = OrientationResolver()
    assert resolver.from_value("white-bottom") == "white"
    assert resolver.from_value("black_at_bottom") == "black"
    assert resolver.from_value("sideways") is None
    assert resolver.resolve(dom_value="black", calibration="white") == "black"
    assert resolver.resolve(dom_value=None, calibration="black") == "black"
    assert resolver.resolve(dom_value="bad", calibration=None, default="white") == "white"


def test_empty_visual_board_can_still_be_represented() -> None:
    visual = VisualBoard(
        bbox=(0, 0, 0, 0),
        orientation="white",
        status=PerceptionStatus.BOARD_NOT_DETECTED,
        confidence=0.0,
    )
    assert visual.piece_map == {}
