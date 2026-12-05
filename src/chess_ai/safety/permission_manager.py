"""Capability checks independent of browser and chess implementations."""

from __future__ import annotations

from enum import StrEnum

from chess_ai.core.config import Settings
from chess_ai.errors import ExecutionBlockedError


class PermissionScope(StrEnum):
    OBSERVE = "observe"
    ANALYZE = "analyze"
    EXECUTE_MOUSE = "execute_mouse"


class PermissionManager:
    """Grant only the minimum scopes needed by the current phase."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def is_granted(self, scope: PermissionScope) -> bool:
        if scope in (PermissionScope.OBSERVE, PermissionScope.ANALYZE):
            return True
        return (
            scope is PermissionScope.EXECUTE_MOUSE
            and self._settings.execution.mouse_execution_mode == "enabled"
        )

    def require(self, scope: PermissionScope) -> None:
        if not self.is_granted(scope):
            raise ExecutionBlockedError(
                f"permission scope is not granted: {scope.value}",
                details={"scope": scope.value},
            )

    def granted_scopes(self) -> tuple[PermissionScope, ...]:
        return tuple(scope for scope in PermissionScope if self.is_granted(scope))
