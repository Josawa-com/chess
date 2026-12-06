"""Application startup, health, restart, and shutdown tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from chess_ai.bootstrap import create_application
from chess_ai.contracts import ComponentState
from chess_ai.core.config import Settings
from chess_ai.core.event_bus import EventName
from chess_ai.core.orchestrator import Application, HealthStatus, PlatformComponents
from chess_ai.core.state_machine import AppState
from chess_ai.errors import ApplicationStartupError
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from chess_ai.safety.permission_manager import PermissionManager
from chess_ai.storage.database import Database
from tests.fakes import FakeBrowserConnector, FakeChessEngine


def _settings(tmp_path: Path, *, port: int | None = None) -> Settings:
    payload: dict[str, object] = {"data_dir": tmp_path / "data"}
    if port is not None:
        payload["browser"] = {
            "debug_port": port,
            "connection_timeout_seconds": 0.2,
            "request_timeout_seconds": 0.2,
        }
    return Settings.model_validate(payload)


def _unused_port() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _fake_components(settings: Settings) -> PlatformComponents:
    emergency = EmergencyStop(settings.emergency_stop_path)
    permissions = PermissionManager(settings)
    return PlatformComponents(
        database=Database(settings.database_path),
        emergency_stop=emergency,
        permissions=permissions,
        execution_guard=ExecutionGuard(settings, emergency, permissions),
        browser=FakeBrowserConnector(),
        engine=FakeChessEngine(),
    )


async def test_start_and_stop_lifecycle(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    application = create_application(settings)
    await application.start()
    assert application.state is AppState.READY
    assert application.database.initialized is True
    assert application.database.path.is_file()
    assert application.started_at is not None

    names = [event.name for event in application.events.history]
    assert EventName.APP_STARTING in names
    assert EventName.APP_READY in names
    assert await application.database.count_events() >= 1

    health = await application.health()
    assert health.ok is True
    assert any(
        check.name == "sqlite" and check.status is HealthStatus.PASS
        for check in health.checks
    )

    await application.stop()
    assert application.state is AppState.STOPPED
    assert application.database.initialized is False
    stopped_names = [event.name for event in application.events.history]
    assert EventName.APP_STOPPING in stopped_names
    assert EventName.APP_STOPPED in stopped_names


async def test_stop_is_idempotent_and_start_can_restart(tmp_path: Path) -> None:
    application = create_application(_settings(tmp_path))
    await application.stop()
    assert application.state is AppState.STOPPED
    await application.start()
    assert application.state is AppState.READY
    await application.stop()
    await application.start()
    assert application.state is AppState.READY
    await application.stop()


async def test_health_does_not_start_browser_or_engine(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    components = _fake_components(settings)
    application = Application(settings, components)
    await application.start()
    try:
        report = await application.health()
        assert report.ok is True
        assert all(check.status is not HealthStatus.FAIL for check in report.checks)
        assert components.engine.closed is False  # health does not shut it down
    finally:
        await application.stop()
    assert components.engine.closed is True
    assert components.browser.actions == ["disconnect"]


async def test_snapshot_reports_honest_component_states(tmp_path: Path) -> None:
    settings = _settings(tmp_path, port=_unused_port())
    application = create_application(settings)
    snapshot = await application.snapshot()
    assert snapshot.phase == 6
    assert snapshot.execution_mode == "disabled"
    assert snapshot.browser.state in {
        ComponentState.NOT_RUNNING,
        ComponentState.NOT_CONFIGURED,
    }
    assert snapshot.engine.state in {
        ComponentState.NOT_RUNNING,
        ComponentState.NOT_CONFIGURED,
    }


class _FailingDatabase(Database):
    async def initialize(self) -> None:
        raise RuntimeError("simulated database failure")


async def test_startup_failure_sets_error_state(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    emergency = EmergencyStop(settings.emergency_stop_path)
    permissions = PermissionManager(settings)
    components = PlatformComponents(
        database=_FailingDatabase(settings.database_path),
        emergency_stop=emergency,
        permissions=permissions,
        execution_guard=ExecutionGuard(settings, emergency, permissions),
        browser=FakeBrowserConnector(),
        engine=FakeChessEngine(),
    )
    application = Application(settings, components)
    with pytest.raises(ApplicationStartupError):
        await application.start()
    assert application.state is AppState.ERROR
    await application.stop()
    assert application.state is AppState.STOPPED
