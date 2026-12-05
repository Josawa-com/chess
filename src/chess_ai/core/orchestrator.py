"""Application lifecycle, health checks, and dependency composition boundary."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from chess_ai.contracts import (
    BrowserConnector,
    ChessEngine,
    ComponentState,
    ComponentStatus,
)
from chess_ai.core.config import Settings
from chess_ai.core.event_bus import Event, EventBus, EventName, Subscription
from chess_ai.core.logging import configure_logging, get_logger
from chess_ai.core.state_machine import AppState, LifecycleStateMachine, StateChange
from chess_ai.errors import ApplicationStartupError, ChessAIError
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from chess_ai.safety.permission_manager import PermissionManager
from chess_ai.storage.database import Database
from chess_ai.version import APP_NAME, PHASE, PHASE_NAME, __version__

log = get_logger("app")


class HealthStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class HealthCheck:
    name: str
    status: HealthStatus
    detail: str


@dataclass(frozen=True, slots=True)
class HealthReport:
    checks: tuple[HealthCheck, ...]
    checked_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def ok(self) -> bool:
        return all(check.status is not HealthStatus.FAIL for check in self.checks)

    @property
    def fail_count(self) -> int:
        return sum(check.status is HealthStatus.FAIL for check in self.checks)

    @property
    def warn_count(self) -> int:
        return sum(check.status is HealthStatus.WARN for check in self.checks)


@dataclass(frozen=True, slots=True)
class PlatformComponents:
    """Injected adapters. Composition roots select real or fake implementations."""

    database: Database
    emergency_stop: EmergencyStop
    permissions: PermissionManager
    execution_guard: ExecutionGuard
    browser: BrowserConnector
    engine: ChessEngine


@dataclass(frozen=True, slots=True)
class ApplicationSnapshot:
    app_name: str
    version: str
    phase: int
    phase_name: str
    state: AppState
    data_dir: Path
    database_path: Path
    execution_mode: str
    emergency_engaged: bool
    browser: ComponentStatus
    engine: ComponentStatus
    last_error: str | None = None
    events_published: int = 0
    state_history: tuple[StateChange, ...] = field(default_factory=tuple)


class Application:
    """Owns lifecycle and *only* lifecycle.

    Browser, chess, engine, and mouse behaviour live behind injected contracts.
    Starting the application never launches Chrome, Stockfish, or the mouse.
    """

    def __init__(
        self,
        settings: Settings,
        components: PlatformComponents,
        *,
        event_bus: EventBus | None = None,
    ) -> None:
        self._settings = settings
        self._components = components
        self._events = event_bus or EventBus()
        self._state = LifecycleStateMachine(initial=AppState.STOPPED)
        self._lifecycle_lock = asyncio.Lock()
        self._subscription: Subscription | None = None
        self._started_at: datetime | None = None
        self._last_health: HealthReport | None = None

    @property
    def settings(self) -> Settings:
        return self._settings

    @property
    def state(self) -> AppState:
        return self._state.state

    @property
    def events(self) -> EventBus:
        return self._events

    @property
    def database(self) -> Database:
        return self._components.database

    @property
    def components(self) -> PlatformComponents:
        return self._components

    async def start(self) -> None:
        async with self._lifecycle_lock:
            if self._state.state is AppState.READY:
                return
            if self._state.state is AppState.STOPPING:
                raise ApplicationStartupError("cannot start while stopping")
            if self._state.state in (AppState.STOPPED, AppState.ERROR):
                self._state.transition(AppState.INITIALIZING)
            self._state.clear_error()

            log_path = configure_logging(self._settings.logging, self._settings.data_dir)
            log.info(
                "application initializing",
                extra={"event": "app.initializing", "data": {"log_path": str(log_path)}},
            )
            await self._events.publish(
                self._events.emit(EventName.APP_STARTING, version=__version__, phase=PHASE)
            )
            try:
                self._settings.ensure_directories()
                await self._components.database.initialize()
                self._subscription = self._events.subscribe(EventBus.WILDCARD, self._persist_event)
                self._started_at = datetime.now(UTC)
                self._state.transition(AppState.READY)
                await self._events.publish(
                    self._events.emit(EventName.APP_READY, version=__version__, phase=PHASE)
                )
                log.info("application ready", extra={"event": "app.ready"})
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                if self._state.state is not AppState.ERROR:
                    self._state.fail(message)
                await self._events.publish(self._events.emit(EventName.APP_ERROR, error=message))
                await self._components.database.close()
                log.exception("application startup failed")
                if isinstance(exc, ChessAIError):
                    raise
                raise ApplicationStartupError(
                    "application startup failed",
                    details={"error": message},
                ) from exc

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            if self._state.state in (AppState.STOPPED, AppState.STOPPING):
                return
            self._state.transition(AppState.STOPPING)
            await self._events.publish(self._events.emit(EventName.APP_STOPPING))
            try:
                await self._disconnect_runtime_components()
            except Exception:
                log.exception("runtime component shutdown failed")
            try:
                await self._events.publish(self._events.emit(EventName.APP_STOPPED))
            finally:
                if self._subscription is not None:
                    self._events.unsubscribe(self._subscription)
                    self._subscription = None
                await self._components.database.close()
                self._state.transition(AppState.STOPPED)
                self._started_at = None
                log.info("application stopped", extra={"event": "app.stopped"})

    async def _disconnect_runtime_components(self) -> None:
        # These are no-ops in Phase 1, but future phases must release real
        # browser/engine handles through the same shutdown path.
        await self._components.browser.disconnect()
        await self._components.engine.close()

    async def restart(self) -> None:
        await self.stop()
        await self.start()

    async def _persist_event(self, event: Event) -> None:
        await self._components.database.append_event(event)

    async def health(self) -> HealthReport:
        checks: list[HealthCheck] = []
        state_now = self._state.state
        checks.append(
            HealthCheck(
                "lifecycle",
                HealthStatus.PASS if state_now is AppState.READY else HealthStatus.FAIL,
                f"state={state_now.value}",
            )
        )

        data_dir = self._settings.data_dir
        checks.append(
            HealthCheck(
                "data-directory",
                HealthStatus.PASS if data_dir.is_dir() else HealthStatus.FAIL,
                str(data_dir),
            )
        )

        db_ok = await self._components.database.health_check()
        checks.append(
            HealthCheck(
                "sqlite",
                HealthStatus.PASS if db_ok else HealthStatus.FAIL,
                str(self._components.database.path),
            )
        )

        emergency = self._components.emergency_stop.status()
        if not self._settings.safety.emergency_stop_enabled:
            checks.append(
                HealthCheck(
                    "emergency-stop",
                    HealthStatus.WARN,
                    "emergency stop is disabled by configuration",
                )
            )
        elif emergency.engaged:
            checks.append(
                HealthCheck(
                    "emergency-stop",
                    HealthStatus.WARN,
                    f"ENGAGED: {emergency.reason or 'unknown'}",
                )
            )
        else:
            checks.append(HealthCheck("emergency-stop", HealthStatus.PASS, "clear"))

        mode = self._settings.execution.mouse_execution_mode
        checks.append(
            HealthCheck(
                "execution",
                HealthStatus.PASS if mode == "disabled" else HealthStatus.WARN,
                (
                    "disabled (safe default)"
                    if mode == "disabled"
                    else f"mode={mode}; real execution is blocked in Phase {PHASE}"
                ),
            )
        )

        browser_status = await self._components.browser.status()
        checks.append(self._component_check("browser", browser_status))
        engine_status = await self._components.engine.status()
        checks.append(self._component_check("engine", engine_status))

        guard_decision = self._components.execution_guard.evaluate("health probe")
        checks.append(
            HealthCheck(
                "execution-guard",
                HealthStatus.PASS,
                f"{guard_decision.code}: {guard_decision.reason}",
            )
        )

        report = HealthReport(checks=tuple(checks))
        self._last_health = report
        await self._events.publish(
            self._events.emit(
                EventName.HEALTH_CHECKED,
                ok=report.ok,
                fail_count=report.fail_count,
                warn_count=report.warn_count,
            )
        )
        return report

    @staticmethod
    def _component_check(name: str, status: ComponentStatus) -> HealthCheck:
        if status.state is ComponentState.AVAILABLE:
            return HealthCheck(name, HealthStatus.PASS, status.detail)
        if status.state is ComponentState.ERROR:
            return HealthCheck(name, HealthStatus.FAIL, status.detail)
        return HealthCheck(name, HealthStatus.WARN, status.detail)

    async def snapshot(self) -> ApplicationSnapshot:
        browser_status = await self._components.browser.status()
        engine_status = await self._components.engine.status()
        emergency = self._components.emergency_stop.status()
        return ApplicationSnapshot(
            app_name=APP_NAME,
            version=__version__,
            phase=PHASE,
            phase_name=PHASE_NAME,
            state=self._state.state,
            data_dir=self._settings.data_dir,
            database_path=self._settings.database_path,
            execution_mode=self._settings.execution.mouse_execution_mode,
            emergency_engaged=emergency.engaged,
            browser=browser_status,
            engine=engine_status,
            last_error=self._state.last_error,
            events_published=self._events.publish_count,
            state_history=self._state.history,
        )

    @property
    def last_health(self) -> HealthReport | None:
        return self._last_health

    async def __aenter__(self) -> Application:
        await self.start()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.stop()

    @property
    def started_at(self) -> datetime | None:
        return self._started_at

    def status_dict(self) -> dict[str, Any]:
        """Small synchronous status payload for diagnostics that do not await."""
        return {
            "app": APP_NAME,
            "version": __version__,
            "phase": PHASE,
            "state": self._state.state.value,
            "last_error": self._state.last_error,
        }
