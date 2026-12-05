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
