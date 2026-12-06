"""Position confidence scoring for browser-derived observations."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness


class ConfidenceLevel(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


class PositionConfidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float
    level: ConfidenceLevel
    analysis_ready: bool
    reasons: tuple[str, ...] = ()


def confidence_for(observation: BoardObservation) -> PositionConfidence:
    score = observation.observation_confidence
    if observation.observation_completeness is ObservationCompleteness.COMPLETE:
        level = ConfidenceLevel.HIGH if score >= 0.9 else ConfidenceLevel.MEDIUM
        return PositionConfidence(
            score=score,
            level=level,
            analysis_ready=observation.analysis_ready,
            reasons=("verified_fen_or_history",),
        )
    if observation.observation_completeness is ObservationCompleteness.INCOMPLETE:
        return PositionConfidence(
            score=score,
            level=ConfidenceLevel.LOW,
            analysis_ready=False,
            reasons=("missing_position_metadata",),
        )
    if observation.observation_completeness is ObservationCompleteness.POSITION_DESYNC:
        return PositionConfidence(
            score=0.0,
            level=ConfidenceLevel.NONE,
            analysis_ready=False,
            reasons=("replay_or_fen_disagrees_with_observed_pieces",),
        )
    return PositionConfidence(
        score=0.0,
        level=ConfidenceLevel.NONE,
        analysis_ready=False,
        reasons=("invalid_observation",),
    )
