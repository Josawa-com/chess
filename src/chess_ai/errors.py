"""Application error types with stable, user-safe codes."""

from __future__ import annotations

from typing import Any


class ChessAIError(Exception):
    """Base error for expected application failures."""

    code = "chess_ai_error"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return payload


class ConfigurationError(ChessAIError):
    """The configuration is missing, invalid, or unsafe."""

    code = "configuration_error"


class FeatureNotAvailableError(ChessAIError):
    """A known feature exists in the roadmap but is not implemented yet."""

    code = "feature_not_available"


class ExecutionBlockedError(ChessAIError):
    """Execution was denied by a safety or phase boundary."""

    code = "execution_blocked"


class EmergencyStopActiveError(ExecutionBlockedError):
    """The persisted emergency-stop latch is engaged."""

    code = "emergency_stop_active"


class InvalidStateTransition(ChessAIError):
    """A lifecycle transition is not allowed."""

    code = "invalid_state_transition"


class ApplicationStartupError(ChessAIError):
    """The application failed to initialize."""

    code = "application_startup_error"


class StorageError(ChessAIError):
    """SQLite initialization or access failed."""

    code = "storage_error"


class ChromeNotFoundError(ChessAIError):
    """No usable Chrome executable could be found."""

    code = "chrome_not_found"


class BrowserLaunchError(ChessAIError):
    """The managed Chrome process could not be launched."""

    code = "browser_launch_error"


class BrowserConnectionError(ChessAIError):
    """A CDP or Playwright connection failed."""

    code = "browser_connection_error"


class BrowserNotRunningError(ChessAIError):
    """No reachable CDP endpoint is available."""

    code = "browser_not_running"


class BrowserOwnershipError(ChessAIError):
    """An operation would touch a browser the application does not own."""

    code = "browser_ownership_error"


class InvalidTabError(ChessAIError):
    """A tab identifier is missing, malformed, or no longer valid."""

    code = "invalid_tab"


class ObserverError(ChessAIError):
    """The DOM observer could not start or continue safely."""

    code = "observer_error"


class StockfishNotFoundError(ChessAIError):
    """No verified Stockfish executable could be found."""

    code = "stockfish_not_found"


class EngineStartupError(ChessAIError):
    """The UCI engine could not start or complete its handshake."""

    code = "engine_startup_error"


class EngineNotReadyError(ChessAIError):
    """An analysis was requested before the engine became ready."""

    code = "engine_not_ready"


class EngineTimeoutError(ChessAIError):
    """An engine operation exceeded its configured timeout."""

    code = "engine_timeout"


class EngineCrashError(ChessAIError):
    """The engine process exited unexpectedly."""

    code = "engine_crash"


class EngineConfigurationError(ChessAIError):
    """A requested UCI option is unsupported or outside its bounds."""

    code = "engine_configuration_error"


class InvalidFenError(ChessAIError):
    """FEN parsing, validation, or normalization failed."""

    code = "invalid_fen"


class InvalidPgnError(ChessAIError):
    """PGN parsing or replay failed."""

    code = "invalid_pgn"


class IllegalMoveError(ChessAIError):
    """A SAN/UCI move is illegal in the current position."""

    code = "illegal_move"


class PositionDesyncError(ChessAIError):
    """Observed board content does not match replayed position state."""

    code = "position_desync"


class ObservationIncompleteError(ChessAIError):
    """A position is not complete enough for safe analysis."""

    code = "observation_incomplete"


class PerceptionError(ChessAIError):
    """Screenshot, detection, recognition, or calibration failed."""

    code = "perception_error"


class CalibrationError(ChessAIError):
    """Board calibration is missing, stale, or invalid."""

    code = "calibration_error"


class ExecutionDeniedError(ChessAIError):
    """A sandbox, origin, calibration, or authorization check denied execution."""

    code = "execution_denied"


class ExecutionVerificationError(ChessAIError):
    """The observed post-move position did not match the expected position."""

    code = "execution_verification_error"


class GameStateError(ChessAIError):
    """A game action is invalid in the current session or phase."""

    code = "game_state_error"


class InvalidGameTransition(GameStateError):
    """The requested state-machine transition is not explicitly allowed."""

    code = "invalid_game_transition"


class SessionConflictError(GameStateError):
    """Another active session already owns the requested target."""

    code = "session_conflict"


class PlayerColorAmbiguousError(GameStateError):
    """Player color could not be resolved without guessing."""

    code = "player_color_ambiguous"


class PositionUnstableError(GameStateError):
    """The board did not become stable enough for analysis."""

    code = "position_unstable"


class StaleAnalysisError(GameStateError):
    """Analysis results belong to a position that has since changed."""

    code = "stale_analysis"


class AnalysisFailedError(GameStateError):
    """Stockfish failed, timed out, or produced no decision."""

    code = "analysis_failed"


class DuplicateActionError(GameStateError):
    """The same non-idempotent action was already requested for this position."""

    code = "duplicate_action"


class SessionControlError(GameStateError):
    """A pause/resume/stop control request could not be applied safely."""

    code = "session_control_error"

