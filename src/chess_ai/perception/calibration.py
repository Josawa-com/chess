"""Persist and validate board calibrations."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import cv2

from chess_ai.errors import CalibrationError
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.calibration_models import (
    Calibration,
    CalibrationState,
    CalibrationValidation,
    ViewportSnapshot,
)
from chess_ai.perception.perception_models import (
    BoardDetection,
    CapturedFrame,
    MonitorInfo,
    Orientation,
)


class CalibrationManager:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def save(self, calibration: Calibration) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                calibration.model_dump_json(indent=2),
                encoding="utf-8",
            )
            temporary.replace(self._path)

    def load(self) -> Calibration | None:
        with self._lock:
            if not self._path.is_file():
                return None
            try:
                return Calibration.model_validate_json(
                    self._path.read_text(encoding="utf-8")
                )
            except (OSError, ValueError):
                return None

    def clear(self) -> None:
        with self._lock:
            self._path.unlink(missing_ok=True)

    def create(
        self,
        *,
        detection: BoardDetection,
        monitor: MonitorInfo,
        frame: CapturedFrame,
        orientation: Orientation,
        viewport: ViewportSnapshot | None = None,
        theme: str = "standard",
    ) -> Calibration:
        if not detection.detected or detection.bbox is None:
            raise CalibrationError("cannot calibrate: board was not detected")
        left, top, width, height = detection.bbox
        geometry = BoardGeometry(
            left,
            top,
            width,
            height,
            orientation=orientation,
            monitor_id=monitor.monitor_id,
            dpi_scale=monitor.scale,
        )
        calibration = Calibration(
            calibration_id=f"cal_{uuid4().hex[:12]}",
            bbox=detection.bbox,
            corners=geometry.corners,
            square_width=geometry.square_width,
            square_height=geometry.square_height,
            orientation=orientation,
            monitor_id=monitor.monitor_id,
            monitor_left=monitor.left,
            monitor_top=monitor.top,
            dpi_scale=monitor.scale,
            screenshot_width=frame.width,
            screenshot_height=frame.height,
            viewport=viewport or ViewportSnapshot(),
            theme=theme,
            created_at=datetime.now(UTC),
            state=CalibrationState.ACTIVE,
        )
        self.save(calibration)
        return calibration

    def validate(
        self,
        calibration: Calibration,
        *,
        monitor: MonitorInfo | None = None,
        frame: CapturedFrame | None = None,
        detection: BoardDetection | None = None,
        viewport: ViewportSnapshot | None = None,
        bbox_tolerance_px: float = 12.0,
    ) -> CalibrationValidation:
        reasons: list[str] = []
        if calibration.state is not CalibrationState.ACTIVE:
            reasons.append("calibration_not_active")
        if calibration.bbox[2] <= 0 or calibration.bbox[3] <= 0:
            reasons.append("invalid_bbox")
        if monitor is not None and calibration.monitor_id != monitor.monitor_id:
            reasons.append("monitor_changed")
        if frame is not None and (
            frame.width != calibration.screenshot_width
            or frame.height != calibration.screenshot_height
        ):
            reasons.append("screenshot_resolution_changed")
        if viewport is not None and (
            calibration.viewport.width or calibration.viewport.height
        ):
            if (
                calibration.viewport.width
                and viewport.width != calibration.viewport.width
            ):
                reasons.append("viewport_width_changed")
            if (
                calibration.viewport.height
                and viewport.height != calibration.viewport.height
            ):
                reasons.append("viewport_height_changed")
            if (
                calibration.viewport.device_scale_factor
                and abs(
                    viewport.device_scale_factor
                    - calibration.viewport.device_scale_factor
                )
                > 0.01
            ):
                reasons.append("device_scale_changed")

        distance = None
        actual_bbox = detection.bbox if detection and detection.bbox else None
        if detection is not None:
            if not detection.detected or detection.bbox is None:
                reasons.append("board_not_detected")
            else:
                distance = _bbox_distance(calibration.bbox, detection.bbox)
                if distance > bbox_tolerance_px:
                    reasons.append("board_position_or_size_changed")

        state = (
            CalibrationState.ACTIVE
            if not reasons
            else CalibrationState.STALE
        )
        return CalibrationValidation(
            valid=state is CalibrationState.ACTIVE,
            state=state,
            reasons=tuple(dict.fromkeys(reasons)),
            expected_bbox=calibration.bbox,
            actual_bbox=actual_bbox,
            bbox_distance=round(distance, 3) if distance is not None else None,
        )

    def write_overlay(
        self,
        calibration: Calibration,
        frame: CapturedFrame,
        path: Path,
    ) -> Path:
        overlay = calibration.geometry().overlay(frame.image)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(path), overlay):
            raise CalibrationError(
                "could not write calibration overlay",
                details={"path": str(path)},
            )
        return path


def _bbox_distance(
    left: tuple[int, int, int, int],
    right: tuple[int, int, int, int],
) -> float:
    return float(sum(abs(a - b) for a, b in zip(left, right, strict=True)))
