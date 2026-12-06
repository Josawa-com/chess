"""Phase 5 game-session models, enums, and explicit safety states."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Side = Literal["white", "black"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GameMode(StrEnum):
    OBSERVE_ONLY = "OBSERVE_ONLY"
    ANALYSIS_ONLY = "ANALYSIS_ONLY"
    AUTHORIZED_SANDBOX_EXECUTION = "AUTHORIZED_SANDBOX_EXECUTION"

    @classmethod
    def parse(cls, value: str) -> GameMode:
        normalized = value.strip().lower().replace("-", "_")
        aliases = {
            "observe": cls.OBSERVE_ONLY,
            "observe_only": cls.OBSERVE_ONLY,
            "analyze": cls.ANALYSIS_ONLY,
            "analysis": cls.ANALYSIS_ONLY,
            "analysis_only": cls.ANALYSIS_ONLY,
            "execute": cls.AUTHORIZED_SANDBOX_EXECUTION,
            "execution": cls.AUTHORIZED_SANDBOX_EXECUTION,
            "authorized_sandbox_execution": cls.AUTHORIZED_SANDBOX_EXECUTION,
        }
        if normalized not in aliases:
            raise ValueError(f"unknown game mode: {value}")
        return aliases[normalized]


class PlayerColor(StrEnum):
    WHITE = "WHITE"
    BLACK = "BLACK"
    AUTO = "AUTO"

    @classmethod
    def parse(cls, value: str) -> PlayerColor:
        normalized = value.strip().upper()
        if normalized in {item.value for item in cls}:
            return cls(normalized)
        raise ValueError(f"unknown player color: {value}")

    @property
    def side(self) -> Side | None:
        if self is PlayerColor.WHITE:
            return "white"
        if self is PlayerColor.BLACK:
            return "black"
        return None


class GamePhase(StrEnum):
    IDLE = "IDLE"
    INITIALIZING = "INITIALIZING"
    CONNECTING_BROWSER = "CONNECTING_BROWSER"
    DETECTING_BOARD = "DETECTING_BOARD"
    DETECTING_COLOR = "DETECTING_COLOR"
    WAITING_FOR_OPPONENT = "WAITING_FOR_OPPONENT"
    OBSERVING_POSITION = "OBSERVING_POSITION"
    RECONCILING_POSITION = "RECONCILING_POSITION"
    ANALYZING = "ANALYZING"
    VALIDATING_MOVE = "VALIDATING_MOVE"
    AWAITING_EXECUTION_AUTHORIZATION = "AWAITING_EXECUTION_AUTHORIZATION"
    EXECUTING = "EXECUTING"
    VERIFYING_EXECUTION = "VERIFYING_EXECUTION"
    RECOVERING = "RECOVERING"
    PAUSED = "PAUSED"
    GAME_FINISHED = "GAME_FINISHED"
    ERROR = "ERROR"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"


class SessionStatus(StrEnum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    FINISHED = "FINISHED"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class GameTermination(StrEnum):
    NONE = "NONE"
    CHECKMATE = "CHECKMATE"
    STALEMATE = "STALEMATE"
    INSUFFICIENT_MATERIAL = "INSUFFICIENT_MATERIAL"
    SEVENTY_FIVE_MOVE = "SEVENTY_FIVE_MOVE"
    FIVEFOLD_REPETITION = "FIVEFOLD_REPETITION"
    CLAIMABLE_DRAW = "CLAIMABLE_DRAW"
    PLATFORM_RESIGNATION = "PLATFORM_RESIGNATION"
    PLATFORM_TIMEOUT = "PLATFORM_TIMEOUT"
    PLATFORM_ABANDONED = "PLATFORM_ABANDONED"
    MAX_PLIES = "MAX_PLIES"
    USER_STOP = "USER_STOP"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    ERROR = "ERROR"


class PositionStatus(StrEnum):
    VALID = "VALID"
    INCOMPLETE = "INCOMPLETE"
    POSITION_DESYNC = "POSITION_DESYNC"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


class ChangeKind(StrEnum):
    NONE = "NONE"
    TRANSIENT = "TRANSIENT"
    OPPONENT_MOVE = "OPPONENT_MOVE"
    UNSTABLE = "UNSTABLE"
    ILLEGAL = "ILLEGAL"
    USER_INTERACTION = "USER_INTERACTION"
    GAME_OVER = "GAME_OVER"


class InterferenceKind(StrEnum):
    MOUSE_MOVED = "MOUSE_MOVED"
    TAB_CHANGED = "TAB_CHANGED"
    PAGE_NAVIGATED = "PAGE_NAVIGATED"
    BOARD_MOVED = "BOARD_MOVED"
    ZOOM_CHANGED = "ZOOM_CHANGED"
    MONITOR_CHANGED = "MONITOR_CHANGED"
    CALIBRATION_STALE = "CALIBRATION_STALE"
    UNEXPECTED_POSITION = "UNEXPECTED_POSITION"
    BROWSER_DISCONNECTED = "BROWSER_DISCONNECTED"
    ENGINE_CRASH = "ENGINE_CRASH"


class InterferenceSeverity(StrEnum):
    WARNING = "WARNING"
    PAUSE = "PAUSE"
    STOP = "STOP"


class RecoveryAction(StrEnum):
    CONTINUE = "CONTINUE"
    RESYNC = "RESYNC"
    PAUSE = "PAUSE"
    STOP = "STOP"


class ControlAction(StrEnum):
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    STOP = "STOP"


class SessionConfig(_Model):
    """Immutable inputs for one started session."""

    target_id: str = "local-fixture"
    origin: str
    tab_id: str | None = None
    player_color: PlayerColor = PlayerColor.AUTO
    mode: GameMode = GameMode.OBSERVE_ONLY
    fixture_url: str | None = None
    max_cycles: int = Field(default=200, ge=1, le=2000)
    max_plies: int = Field(default=400, ge=1, le=4000)
    analysis_time_s: float = Field(default=1.5, gt=0, le=60)
    multipv: int = Field(default=1, ge=1, le=3)
    auto_calibrate: bool = True
    confirmation_color: Side | None = None


class ColorDetection(_Model):
    color: Side | None
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: tuple[str, ...] = ()
    ambiguous: bool = False
    requires_confirmation: bool = False
    detail: str = ""


class TurnState(_Model):
    side_to_move: Side
    player_color: Side
    is_player_turn: bool
    ply: int
    game_over: bool = False
    claimable_draw: bool = False
    detail: str = ""


class PositionSnapshot(_Model):
    fen: str
    side_to_move: Side
    position_id: str
    fingerprint: str
    ply: int
    move_history: tuple[str, ...] = ()
    completeness: str = "COMPLETE"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    orientation: Side | None = None
    tab_id: str = ""
    url: str = ""
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    warnings: tuple[str, ...] = ()


class PositionChange(_Model):
    kind: ChangeKind
    previous_position_id: str | None = None
    current_position_id: str | None = None
    previous_fen: str | None = None
    current_fen: str | None = None
    added_moves: tuple[str, ...] = ()
    detail: str = ""


class Interference(_Model):
    kind: InterferenceKind
    severity: InterferenceSeverity
    detail: str = ""
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MoveDecision(_Model):
    session_id: str
    position_id: str
    fen: str
    side_to_move: Side
    move_uci: str
    move_san: str
    evaluation: str
    score_cp_stm: int | None = None
    mate_in_stm: int | None = None
    depth: int | None = None
    elapsed_seconds: float = 0.0
    engine_name: str = "unknown"
    multipv: int = 1
    analysis_started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    analysis_finished_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    warnings: tuple[str, ...] = ()


class ExecutionAttempt(_Model):
    idempotency_key: str
    session_id: str
    position_id: str
    move_uci: str
    status: str
    delivered: bool = False
    verified: bool = False
    detail: str = ""
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None


class GameEvent(_Model):
    event_type: str
    phase: GamePhase
    payload: dict[str, object] = Field(default_factory=dict)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CycleMetrics(_Model):
    cycle: int
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    observation_ms: float = 0.0
    stable_confirmation_ms: float = 0.0
    reconciliation_ms: float = 0.0
    analysis_ms: float = 0.0
    validation_ms: float = 0.0
    authorization_ms: float = 0.0
    execution_ms: float = 0.0
    verification_ms: float = 0.0
    total_ms: float = 0.0


class GameSessionRecord(_Model):
    session_id: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    status: SessionStatus = SessionStatus.IDLE
    phase: GamePhase = GamePhase.IDLE
    mode: GameMode = GameMode.OBSERVE_ONLY
    target_id: str = "local-fixture"
    origin: str = ""
    tab_id: str = ""
    player_color: Side | None = None
    requested_color: PlayerColor = PlayerColor.AUTO
    initial_fen: str | None = None
    current_fen: str | None = None
    position_id: str | None = None
    ply: int = 0
    move_count: int = 0
    opponent_moves: tuple[str, ...] = ()
    executed_moves: tuple[str, ...] = ()
    termination: GameTermination = GameTermination.NONE
    termination_detail: str = ""
    last_event: str = ""
    last_error: str = ""
    recovery_count: int = 0
    cycle_count: int = 0
    analysis_count: int = 0
    execution_count: int = 0
    metrics: tuple[CycleMetrics, ...] = ()
    warnings: tuple[str, ...] = ()
    metadata: dict[str, object] = Field(default_factory=dict)

    def touch(self) -> None:
        self.updated_at = datetime.now(UTC)
