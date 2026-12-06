"""Analysis result models and threat annotations."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvaluationType(StrEnum):
    CENTIPAWNS = "cp"
    MATE = "mate"
    NONE = "none"


class MultiPVLine(_Model):
    rank: int
    move_uci: str
    move_san: str
    evaluation: str
    evaluation_type: EvaluationType
    score_cp_white: int | None = None
    score_cp_stm: int | None = None
    mate_in_white: int | None = None
    mate_in_stm: int | None = None
    depth: int | None = None
    selective_depth: int | None = None
    principal_variation: tuple[str, ...] = ()
    principal_variation_uci: tuple[str, ...] = ()


class AnalysisResult(_Model):
    position_fen: str
    side_to_move: Literal["white", "black"]
    best_move_uci: str | None = None
    best_move_san: str | None = None
    evaluation: str = "n/a"
    evaluation_type: EvaluationType = EvaluationType.NONE
    score_cp_white: int | None = None
    score_cp_stm: int | None = None
    mate_in_white: int | None = None
    mate_in_stm: int | None = None
    depth: int | None = None
    selective_depth: int | None = None
    nodes: int | None = None
    nodes_per_second: int | None = None
    elapsed_seconds: float = 0.0
    principal_variation: tuple[str, ...] = ()
    principal_variation_uci: tuple[str, ...] = ()
    multipv_lines: tuple[MultiPVLine, ...] = ()
    material_balance_cp: int = 0
    check: bool = False
    legal_moves: int = 0
    engine_name: str = "unknown"
    engine_version: str = "unknown"
    warnings: tuple[str, ...] = ()


class ThreatType(StrEnum):
    CURRENT_CHECK = "current_check"
    CHECKMATE = "checkmate"
    FORCED_MATE = "forced_mate"
    IMMEDIATE_CHECKMATE_THREAT = "immediate_checkmate_threat"
    TACTICAL_CONTINUATION = "tactical_continuation"
    MATERIAL_LOSS = "material_loss"
    POSSIBLE_ATTACK = "possible_attack"
    STRATEGIC_PRESSURE = "strategic_pressure"


class ThreatConfidence(StrEnum):
    CONFIRMED = "confirmed"
    POSSIBLE = "possible"


class Threat(_Model):
    threat_type: ThreatType
    severity: Literal["info", "warning", "critical"]
    confidence: ThreatConfidence
    description: str


class ThreatReport(_Model):
    threats: tuple[Threat, ...] = ()
    summary: str = "No confirmed tactical threats detected."


class PositionEvaluation(_Model):
    fen: str
    side_to_move: Literal["white", "black"]
    check: bool
    legal_moves: int
    material_balance_cp: int
    material_balance_label: str
    best_move_san: str | None = None
    evaluation: str = "n/a"
    mate_in_white: int | None = None
    depth: int | None = None
    principal_variation: tuple[str, ...] = ()
    warnings: tuple[str, ...] = Field(default_factory=tuple)


class AnalysisBundle(_Model):
    result: AnalysisResult
    threats: ThreatReport
    position: PositionEvaluation
