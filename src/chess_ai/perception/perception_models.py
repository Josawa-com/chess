"""Perception data models shared by capture, detection, calibration, and vision."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

Orientation = Literal["white", "black"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PerceptionStatus(StrEnum):
    VALID = "VALID"
    INCOMPLETE = "INCOMPLETE"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    BOARD_NOT_DETECTED = "BOARD_NOT_DETECTED"
    POSITION_DESYNC = "POSITION_DESYNC"
    CALIBRATION_STALE = "CALIBRATION_STALE"


class PerceptionSource(StrEnum):
    DOM = "DOM"
    VISION = "VISION"
    HYBRID = "HYBRID"


class BoardTheme(_Model):
    name: str = "standard"
    light_rgb: tuple[int, int, int] = (240, 217, 181)
    dark_rgb: tuple[int, int, int] = (181, 136, 99)
    color_tolerance: int = Field(default=45, ge=5, le=150)

    @classmethod
    def from_hex(
        cls,
        *,
        name: str = "standard",
        light: str = "#f0d9b5",
        dark: str = "#b58863",
        tolerance: int = 45,
    ) -> BoardTheme:
        return cls(
            name=name,
            light_rgb=_hex_rgb(light),
            dark_rgb=_hex_rgb(dark),
            color_tolerance=tolerance,
        )


class MonitorInfo(_Model):
    monitor_id: str
    name: str
    left: int
    top: int
    width: int
    height: int
    dpi_x: int = 96
    dpi_y: int = 96
    scale: float = 1.0
    is_primary: bool = False

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        return self.left, self.top, self.width, self.height


@dataclass(slots=True)
class CapturedFrame:
    image: Any
    left: int
    top: int
    width: int
    height: int
    monitor_id: str | None
    source: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    dpi_scale: float = 1.0
    reliable: bool = True

    @property
    def shape(self) -> tuple[int, int, int]:
        return cast(tuple[int, int, int], self.image.shape)


class GridValidation(_Model):
    valid: bool
    horizontal_contrast_ratio: float
    vertical_contrast_ratio: float
    color_match_ratio: float
    square_size: float
    warnings: tuple[str, ...] = ()


class BoardDetection(_Model):
    detected: bool
    status: PerceptionStatus
    bbox: tuple[int, int, int, int] | None = None
    corners: tuple[tuple[int, int], ...] = ()
    confidence: float = 0.0
    square_width: float = 0.0
    square_height: float = 0.0
    monitor_id: str | None = None
    theme: str = "standard"
    grid: GridValidation | None = None
    candidates: int = 0
    warnings: tuple[str, ...] = ()


class SquareSample(_Model):
    square: str
    rect: tuple[int, int, int, int]
    background_bgr: tuple[int, int, int]
    light: bool


class RecognizedPiece(_Model):
    square: str
    piece: str
    confidence: float
    status: str = "MATCH"


class VisualBoard(_Model):
    bbox: tuple[int, int, int, int]
    orientation: Orientation
    piece_map: dict[str, str] = Field(default_factory=dict)
    square_confidences: dict[str, float] = Field(default_factory=dict)
    unknown_squares: list[str] = Field(default_factory=list)
    low_confidence_squares: list[str] = Field(default_factory=list)
    status: PerceptionStatus
    confidence: float = 0.0
    theme: str = "standard"
    monitor_id: str | None = None
    warnings: tuple[str, ...] = ()


class VisualReconciliation(_Model):
    status: PerceptionStatus
    matches: bool
    dom_fen: str | None = None
    visual_fen: str | None = None
    piece_mismatches: tuple[str, ...] = ()
    orientation_mismatch: bool = False
    warnings: tuple[str, ...] = ()


class PerceptionResult(_Model):
    status: PerceptionStatus
    source: PerceptionSource
    dom_fen: str | None = None
    visual_fen: str | None = None
    piece_map: dict[str, str] = Field(default_factory=dict)
    orientation: Orientation = "white"
    confidence: float = 0.0
    board_detection: BoardDetection | None = None
    visual_board: VisualBoard | None = None
    reconciliation: VisualReconciliation | None = None
    warnings: tuple[str, ...] = ()


class MouseMappingContext(_Model):
    monitor: MonitorInfo
    viewport_left: int = 0
    viewport_top: int = 0
    viewport_width: int = 0
    viewport_height: int = 0
    dpi_scale: float = 1.0
    window_handle: int | None = None


def _hex_rgb(value: str) -> tuple[int, int, int]:
    text = value.lstrip("#")
    if len(text) != 6:
        raise ValueError("color must use #RRGGBB")
    return (
        int(text[0:2], 16),
        int(text[2:4], 16),
        int(text[4:6], 16),
    )
