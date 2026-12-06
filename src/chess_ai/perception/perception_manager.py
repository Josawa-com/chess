"""High-level perception orchestration for DOM and screenshot sources."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.fen_manager import FenManager
from chess_ai.core.config import ChessSettings, PerceptionSettings
from chess_ai.perception.board_detector import BoardDetector
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.board_orientation import OrientationResolver
from chess_ai.perception.calibration import CalibrationManager
from chess_ai.perception.calibration_models import Calibration, CalibrationState
from chess_ai.perception.perception_models import (
    BoardDetection,
    BoardTheme,
    CapturedFrame,
    MonitorInfo,
    Orientation,
    PerceptionResult,
    PerceptionSource,
    PerceptionStatus,
    VisualBoard,
)
from chess_ai.perception.piece_recognition import PieceRecognizer
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.perception.visual_reconciler import VisualReconciler


class PerceptionManager:
    def __init__(
        self,
        settings: PerceptionSettings,
        chess_settings: ChessSettings,
        *,
        data_dir: Path,
        capture: ScreenCapture | None = None,
        calibration_manager: CalibrationManager | None = None,
    ) -> None:
        self._settings = settings
        self._chess_settings = chess_settings
        self._data_dir = data_dir
        self._capture = capture or ScreenCapture()
        self._theme = BoardTheme.from_hex(
            name=settings.board_theme,
            light=settings.board_light_color,
            dark=settings.board_dark_color,
            tolerance=settings.board_color_tolerance,
        )
        self._detector = BoardDetector(
            self._theme,
            confidence_threshold=settings.board_confidence_threshold,
        )
        self._recognizer = PieceRecognizer(
            self._theme,
            confidence_threshold=settings.piece_confidence_threshold,
        )
        self._calibration = calibration_manager or CalibrationManager(
            data_dir / "calibration.json"
        )
        self._reconciler = VisualReconciler(FenManager(chess_settings))
        self._orientation = OrientationResolver()

    @property
    def capture(self) -> ScreenCapture:
        return self._capture

    @property
    def detector(self) -> BoardDetector:
        return self._detector

    @property
    def recognizer(self) -> PieceRecognizer:
        return self._recognizer

    @property
    def calibration(self) -> CalibrationManager:
        return self._calibration

    @property
    def theme(self) -> BoardTheme:
        return self._theme

    def status(self) -> dict[str, object]:
        monitors = self._capture.list_monitors()
        calibration = self._calibration.load()
        return {
            "capture": "available",
            "monitors": len(monitors),
            "monitor_details": [item.model_dump() for item in monitors],
            "theme": self._theme.name,
            "board_confidence_threshold": self._settings.board_confidence_threshold,
            "piece_confidence_threshold": self._settings.piece_confidence_threshold,
            "calibration_id": calibration.calibration_id if calibration else None,
            "calibration_state": calibration.state.value if calibration else None,
        }

    def snapshot(self, monitor_id: str | None = None) -> tuple[CapturedFrame, MonitorInfo]:
        monitors = self._capture.list_monitors()
        selected: MonitorInfo | None
        if monitor_id is None:
            selected = next((item for item in monitors if item.is_primary), monitors[0])
        else:
            selected = next(
                (item for item in monitors if item.monitor_id == monitor_id),
                None,
            )
            if selected is None:
                raise ValueError(f"unknown monitor: {monitor_id}")
        frame = self._capture.capture_monitor(selected.monitor_id)
        return frame, selected

    def detect(
        self,
        frame: CapturedFrame,
        monitor: MonitorInfo,
        *,
        orientation: Orientation = "white",
    ) -> BoardDetection:
        return self._detector.detect(
            frame.image,
            orientation=orientation,
            monitor_id=monitor.monitor_id,
            dpi_scale=monitor.scale,
        )

    def recognize_visual(
        self,
        frame: CapturedFrame,
        detection: BoardDetection,
        *,
        orientation: Orientation = "white",
    ) -> VisualBoard:
        if not detection.detected or detection.bbox is None:
            return VisualBoard(
                bbox=(0, 0, 0, 0),
                orientation=orientation,
                status=PerceptionStatus.BOARD_NOT_DETECTED,
                confidence=0.0,
                theme=self._theme.name,
                warnings=("board_not_detected",),
            )
        left, top, width, height = detection.bbox
        geometry = BoardGeometry(
            left,
            top,
            width,
            height,
            orientation=orientation,
            monitor_id=detection.monitor_id,
            dpi_scale=frame.dpi_scale,
        )
        return self._recognizer.recognize(frame.image, geometry)

    def combine(
        self,
        *,
        dom: BoardObservation | None,
        visual: VisualBoard,
        calibration: Calibration | None,
        detection: BoardDetection | None = None,
        screenshot_reference: str | None = None,
    ) -> PerceptionResult:
        status = visual.status
        reconciliation = None
        if dom is not None and dom.current_fen:
            reconciliation = self._reconciler.reconcile(dom=dom, visual=visual)
            status = reconciliation.status
        elif dom is not None or visual.status is PerceptionStatus.VALID:
            status = PerceptionStatus.INCOMPLETE

        if calibration is not None and calibration.state is CalibrationState.STALE:
            status = PerceptionStatus.CALIBRATION_STALE

        visual_fen = None
        side = dom.side_to_move if dom else None
        if side:
            try:
                board = FenManager(self._chess_settings).from_pieces(
                    visual.piece_map,
                    side_to_move=side,
                )
                visual_fen = board.fen()
            except Exception:
                visual_fen = None
        orientation = self._orientation.resolve(
            dom_value=dom.board_orientation if dom else None,
            calibration=calibration.orientation if calibration else None,
            default=visual.orientation,
        )
        return PerceptionResult(
            status=status,
            source=PerceptionSource.HYBRID if dom else PerceptionSource.VISION,
            dom_fen=dom.current_fen if dom else None,
            visual_fen=visual_fen,
            piece_map=visual.piece_map,
            orientation=orientation,
            confidence=min(
                visual.confidence,
                dom.observation_confidence if dom else visual.confidence,
            ),
            board_detection=detection,
            visual_board=visual,
            reconciliation=reconciliation,
            warnings=tuple(
                (["dom_unavailable_or_incomplete"] if dom is None or not dom.current_fen else [])
                + (["visual_incomplete"] if visual.status is not PerceptionStatus.VALID else [])
            ),
        )

    def to_observation(
        self,
        result: PerceptionResult,
        *,
        dom: BoardObservation | None,
        visual: VisualBoard,
        calibration: Calibration | None,
        screenshot_reference: str | None,
        source_tab_id: str,
        source_url: str,
    ) -> BoardObservation:
        if result.status is PerceptionStatus.POSITION_DESYNC:
            completeness = ObservationCompleteness.POSITION_DESYNC
            confidence = 0.0
        elif result.status is PerceptionStatus.VALID and dom and dom.current_fen:
            completeness = ObservationCompleteness.COMPLETE
            confidence = min(dom.observation_confidence, visual.confidence)
        else:
            completeness = ObservationCompleteness.INCOMPLETE
            confidence = min(0.75, visual.confidence)
        current_fen = (
            result.dom_fen
            if completeness is ObservationCompleteness.COMPLETE
            else result.visual_fen
        )
        warnings = list(result.warnings)
        if completeness is ObservationCompleteness.INCOMPLETE:
            warnings.extend(
                [
                    "vision_only_metadata_incomplete",
                    "castling_rights_unknown",
                    "en_passant_unknown",
                    "halfmove_clock_unknown",
                    "repetition_history_unknown",
                ]
            )
        if dom is None or dom.side_to_move is None:
            warnings.append("side_to_move_unknown")
        return BoardObservation(
            source_tab_id=source_tab_id,
            source_url=source_url,
            observation_timestamp=datetime.now(UTC),
            board_elements=64,
            piece_positions=dict(result.piece_map),
            side_to_move=dom.side_to_move if dom else None,
            move_history=list(dom.move_history) if dom else [],
            initial_position=dom.initial_position if dom else None,
            current_fen=current_fen,
            board_orientation=result.orientation,
            observation_confidence=round(confidence, 4),
            observation_completeness=completeness,
            warnings=warnings,
            metadata={
                "perception_source": result.source.value,
                "perception_status": result.status.value,
                "visual_confidence": visual.confidence,
                "calibration_id": calibration.calibration_id if calibration else None,
            },
            source_type="HYBRID" if dom else "VISION",
            perception_status=result.status.value,
            calibration_id=calibration.calibration_id if calibration else None,
            screenshot_reference=screenshot_reference,
            board_bbox=(visual.bbox if visual.bbox[2] > 0 else None),
            uncertainty_details={
                "unknown_squares": visual.unknown_squares,
                "low_confidence_squares": visual.low_confidence_squares,
            },
        )
