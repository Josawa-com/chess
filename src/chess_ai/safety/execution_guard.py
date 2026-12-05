"""Central guard that every mutating execution path must call."""

from __future__ import annotations

from dataclasses import dataclass

from chess_ai.core.config import Settings
from chess_ai.errors import EmergencyStopActiveError, ExecutionBlockedError
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.permission_manager import PermissionManager, PermissionScope
from chess_ai.version import PHASE


@dataclass(frozen=True, slots=True)
class GuardDecision:
    allowed: bool
    code: str
    reason: str

    def require(self) -> None:
        if not self.allowed:
            raise ExecutionBlockedError(self.reason, details={"guard": self.code})


class ExecutionGuard:
    """Fail-closed gate for browser input, mouse, and future move execution."""

    def __init__(
        self,
        settings: Settings,
        emergency_stop: EmergencyStop,
        permissions: PermissionManager | None = None,
    ) -> None:
        self._settings = settings
        self._emergency_stop = emergency_stop
        self._permissions = permissions or PermissionManager(settings)

    def evaluate(self, action: str, *, dry_run: bool = False) -> GuardDecision:
        if self._settings.safety.emergency_stop_enabled:
            status = self._emergency_stop.status()
            if status.engaged:
                return GuardDecision(
                    allowed=False,
                    code="emergency_stop_active",
                    reason=f"emergency stop is engaged ({status.reason or 'unknown'})",
                )

        mode = self._settings.execution.mouse_execution_mode
        if mode == "disabled":
            return GuardDecision(
                allowed=False,
                code="execution_disabled",
                reason="execution is disabled by configuration",
            )

        if dry_run or mode == "dry_run":
            return GuardDecision(
                allowed=True,
                code="dry_run_only",
                reason="dry-run planning is allowed; no system input will be sent",
            )

        if not self._permissions.is_granted(PermissionScope.EXECUTE_MOUSE):
            return GuardDecision(
                allowed=False,
                code="permission_denied",
                reason="mouse execution permission is not granted",
            )

        if PHASE < 4:
            return GuardDecision(
                allowed=False,
                code="not_implemented",
                reason=f"{action} is not implemented in Phase {PHASE}",
            )

        return GuardDecision(allowed=True, code="allowed", reason="execution is allowed")

    def require(self, action: str) -> None:
        decision = self.evaluate(action)
        if not decision.allowed:
            if decision.code == "emergency_stop_active":
                raise EmergencyStopActiveError(decision.reason, details={"guard": decision.code})
            raise ExecutionBlockedError(decision.reason, details={"guard": decision.code})
