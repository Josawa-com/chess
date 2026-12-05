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
