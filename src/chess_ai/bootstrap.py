"""Composition root for real Phase 1 adapters."""

from __future__ import annotations

from chess_ai.browser.chrome_connector import ChromeConnector
from chess_ai.core.config import Settings, load_settings
from chess_ai.core.event_bus import EventBus
from chess_ai.core.orchestrator import Application, PlatformComponents
from chess_ai.engine.stockfish_engine import StockfishEngine
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from chess_ai.safety.permission_manager import PermissionManager
from chess_ai.storage.database import Database


def create_browser_connector(settings: Settings | None = None) -> ChromeConnector:
    resolved = settings or load_settings()
    return ChromeConnector(resolved.browser, state_dir=resolved.data_dir)


def create_application(
    settings: Settings | None = None,
    *,
    components: PlatformComponents | None = None,
    event_bus: EventBus | None = None,
) -> Application:
    """Build the application without connecting to Chrome or Stockfish."""
    resolved = settings or load_settings()
    if components is None:
        emergency = EmergencyStop(resolved.emergency_stop_path)
        permissions = PermissionManager(resolved)
        components = PlatformComponents(
            database=Database(resolved.database_path),
            emergency_stop=emergency,
            permissions=permissions,
            execution_guard=ExecutionGuard(resolved, emergency, permissions),
            browser=create_browser_connector(resolved),
            engine=StockfishEngine(resolved.engine),
        )
    return Application(resolved, components, event_bus=event_bus or EventBus())
