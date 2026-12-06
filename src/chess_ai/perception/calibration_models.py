"""Calibration models with explicit staleness metadata."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.perception_models import Orientation


class CalibrationState(StrEnum):
    ACTIVE = "ACTIVE"
    STALE = "STALE"
    INVALID = "INVALID"


class ViewportSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width: int = 0
    height: int = 0
    device_scale_factor: float = 1.0
    screen_x: float = 0.0
    screen_y: float = 0.0
    scroll_x: int = 0
    scroll_y: int = 0
    board_css_bbox: tuple[float, float, float, float] | None = None


class Calibration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calibration_id: str
    bbox: tuple[int, int, int, int]
    corners: tuple[tuple[int, int], ...]
    square_width: float
    square_height: float
    orientation: Orientation
    monitor_id: str | None = None
    monitor_left: int = 0
    monitor_top: int = 0
    dpi_scale: float = 1.0
    screenshot_width: int
    screenshot_height: int
    viewport: ViewportSnapshot = Field(default_factory=ViewportSnapshot)
    theme: str = "standard"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    state: CalibrationState = CalibrationState.ACTIVE

    def geometry(self, *, screen: bool = False) -> BoardGeometry:
        """Return board geometry in image-local or physical-screen coordinates.

        Captured monitor images start at the monitor origin. Calibration bboxes
        are stored relative to that image, so callers that need physical screen
        coordinates must add the monitor origin explicitly.
        """

        left, top, width, height = self.bbox
        if screen:
            left += self.monitor_left
            top += self.monitor_top
        return BoardGeometry(
            left=left,
            top=top,
            width=width,
            height=height,
            orientation=self.orientation,
            monitor_id=self.monitor_id,
            dpi_scale=self.dpi_scale,
        )


class CalibrationValidation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    state: CalibrationState
    reasons: tuple[str, ...] = ()
    expected_bbox: tuple[int, int, int, int] | None = None
    actual_bbox: tuple[int, int, int, int] | None = None
    bbox_distance: float | None = None
