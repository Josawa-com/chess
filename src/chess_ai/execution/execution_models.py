"""Move execution and verification models."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from chess_ai.execution.mouse_models import (
    ExecutionAuthorization,
    ExecutionTarget,
    MouseOperationResult,
    MousePoint,
)


class ExecutionStatus(StrEnum):
    SUCCESS = "SUCCESS"
    REJECTED = "REJECTED"
    POSITION_CHANGED = "POSITION_CHANGED"
    TIMEOUT = "TIMEOUT"
    UNCERTAIN = "UNCERTAIN"
    FAILED = "FAILED"


class ExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: ExecutionTarget
    authorization: ExecutionAuthorization
    calibration_id: str
    board_fen: str
    uci: str
    san: str | None = None
    source_square: str
    destination_square: str
    promotion: str | None = Field(default=None, max_length=1)
    promotion_widget_point: MousePoint | None = None
    expected_fen_after: str | None = None
    note: str = ""


class ExecutionVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ExecutionStatus
    verified: bool
    expected_fen: str | None = None
    actual_fen: str | None = None
    expected_move_uci: str | None = None
    actual_move_history: tuple[str, ...] = ()
    detail: str = ""
    warnings: tuple[str, ...] = ()


class ExecutionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ExecutionStatus
    delivered: bool
    verified: bool
    move_uci: str
    move_san: str | None = None
    before_fen: str
    expected_fen_after: str | None = None
    observed_fen: str | None = None
    detail: str = ""
    mouse_operations: tuple[MouseOperationResult, ...] = ()
    verification: ExecutionVerification | None = None
    warnings: tuple[str, ...] = ()


class AuthorizationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    reason: str
    code: str = "allowed"
    origin_scope: Literal["local", "remote", "unknown"] = "unknown"
