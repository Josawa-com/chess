"""Browser-derived chess board observation model."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ObservationCompleteness(StrEnum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    POSITION_DESYNC = "POSITION_DESYNC"
    INVALID = "INVALID"


class BoardObservation(BaseModel):
    """Observed board data plus explicit metadata confidence.

    A visible piece layout alone must never be presented as a fully accurate
    game position. The completeness and warnings make that distinction explicit.
    """

    model_config = ConfigDict(extra="forbid")

    source_tab_id: str
    source_url: str
    observation_timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    board_elements: int = 0
    piece_positions: dict[str, str] = Field(default_factory=dict)
    side_to_move: Literal["white", "black"] | None = None
    move_history: list[str] = Field(default_factory=list)
    initial_position: str | None = None
    current_fen: str | None = None
    board_orientation: Literal["white", "black"] | None = None
    observation_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    observation_completeness: ObservationCompleteness = ObservationCompleteness.INCOMPLETE
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, object] = Field(default_factory=dict)
    source_type: Literal["DOM", "VISION", "HYBRID"] = "DOM"
    perception_status: str = "VALID"
    calibration_id: str | None = None
    screenshot_reference: str | None = None
    board_bbox: tuple[int, int, int, int] | None = None
    uncertainty_details: dict[str, object] = Field(default_factory=dict)

    @property
    def analysis_ready(self) -> bool:
        return (
            self.observation_completeness is ObservationCompleteness.COMPLETE
            and self.observation_confidence >= 0.9
            and self.current_fen is not None
        )
