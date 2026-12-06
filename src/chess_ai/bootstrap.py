"""Composition root for real Phase 1 adapters."""

from __future__ import annotations

from chess_ai.browser.chrome_connector import ChromeConnector
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.core.config import Settings, load_settings
from chess_ai.core.event_bus import EventBus
from chess_ai.core.orchestrator import Application, PlatformComponents
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.stockfish_engine import StockfishEngine
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.game.orchestrator import GameOrchestrator
from chess_ai.game.session_manager import SessionManager
from chess_ai.perception.perception_manager import PerceptionManager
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


def create_game_orchestrator(
    settings: Settings | None = None,
    *,
    database: Database | None = None,
    connector: ChromeConnector | None = None,
    perception: PerceptionManager | None = None,
    analysis: AnalysisManager | None = None,
    mouse: WindowsMouseController | None = None,
) -> GameOrchestrator:
    """Compose the Phase 5 orchestrator without starting browser or engine."""

    resolved = settings or load_settings()
    resolved.ensure_directories()
    emergency = EmergencyStop(resolved.emergency_stop_path)
    guard = ExecutionGuard(resolved, emergency)
    resolved_database = database or Database(resolved.database_path)
    return GameOrchestrator(
        resolved,
        connector=connector or create_browser_connector(resolved),
        adapter=LocalFixtureChessAdapter(resolved.chess),
        perception=perception
        or PerceptionManager(
            resolved.perception,
            resolved.chess,
            data_dir=resolved.data_dir,
        ),
        analysis=analysis or AnalysisManager(resolved.engine),
        mouse=mouse
        or WindowsMouseController(resolved.execution, guard=guard),
        session_manager=SessionManager(
            resolved_database,
            data_dir=resolved.data_dir,
        ),
        guard=guard,
        emergency_stop=emergency,
    )
