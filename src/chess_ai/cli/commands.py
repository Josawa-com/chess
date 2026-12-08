"""Typer command surface for NEXUS CHESS AI."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import platform
import secrets
import sys
import time
import webbrowser
from collections.abc import Coroutine
from contextlib import suppress
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, NoReturn

import chess
import typer
from rich.live import Live
from rich.table import Table

from chess_ai.bootstrap import (
    create_application,
    create_browser_connector,
    create_game_orchestrator,
)
from chess_ai.browser.browser_process import ChromeLocator
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.browser.observer_output import ObserverRenderer, stats_payload
from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.board_store import BoardStateStore
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.observation_reconciler import reconcile
from chess_ai.chess.position_confidence import confidence_for
from chess_ai.cli import output
from chess_ai.cli.terminal_ui import show_banner
from chess_ai.contracts import ComponentStatus
from chess_ai.core.config import Settings, load_settings
from chess_ai.core.orchestrator import HealthCheck, HealthReport, HealthStatus
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.analysis_models import AnalysisBundle
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.engine.engine_models import EngineHealth, EngineInfo, SearchLimit
from chess_ai.engine.stockfish_engine import StockfishEngine
from chess_ai.errors import (
    CalibrationError,
    ChessAIError,
    ExecutionDeniedError,
    GameStateError,
    ObservationIncompleteError,
)
from chess_ai.execution.authorization import (
    ExecutionAuditor,
    ExecutionAuthorizer,
    issue_local_authorization,
)
from chess_ai.execution.execution_models import (
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
)
from chess_ai.execution.execution_store import ExecutionStore
from chess_ai.execution.execution_verifier import ExecutionVerifier
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.execution.mouse_diagnostics import (
    WindowsWindowInspector,
    activate_window,
)
from chess_ai.execution.mouse_models import (
    ExecutionTarget,
    MousePoint,
    WindowMetrics,
)
from chess_ai.execution.move_executor import MoveExecutor
from chess_ai.game.game_models import (
    ControlAction,
    GameMode,
    GameSessionRecord,
    PlayerColor,
    SessionConfig,
    SessionStatus,
)
from chess_ai.game.session_manager import SessionManager
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.browser_viewport import read_viewport_metrics, viewport_snapshot
from chess_ai.perception.calibration_models import ViewportSnapshot
from chess_ai.perception.perception_manager import PerceptionManager
from chess_ai.perception.perception_models import (
    BoardDetection,
    Orientation,
    PerceptionStatus,
)
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.perception.square_detector import SquareDetector
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.storage.database import Database, DatabaseStatus
from chess_ai.trainer.server import TrainerServer, lan_urls
from chess_ai.version import APP_NAME, PHASE, PROJECT_TAGLINE, __version__

app = typer.Typer(
    name="chess-ai",
    help=(
        f"{APP_NAME}: {PROJECT_TAGLINE}. "
        "Phase 6 is the 1.0.0 hardening and Windows release: reliable local "
        "sessions over the Phase 1-5 browser, chess, Stockfish, perception, "
        "execution, and game-loop stack."
    ),
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect validated configuration.", no_args_is_help=True)
browser_app = typer.Typer(help="Manage Chrome/CDP and observe DOM changes.", no_args_is_help=True)
engine_app = typer.Typer(help="Manage the local Stockfish UCI process.", no_args_is_help=True)
board_app = typer.Typer(help="Inspect and reconcile browser chess positions.", no_args_is_help=True)
perception_app = typer.Typer(help="Capture and recognize the board locally.", no_args_is_help=True)
mouse_app = typer.Typer(help="Inspect Windows mouse/DPI mapping.", no_args_is_help=True)
execution_app = typer.Typer(help="Guarded local fixture move execution.", no_args_is_help=True)
session_app = typer.Typer(help="Phase 5 game session control and reports.", no_args_is_help=True)
database_app = typer.Typer(
    help="Inspect, verify, and back up local SQLite data.",
    no_args_is_help=True,
)
app.add_typer(config_app, name="config")
app.add_typer(browser_app, name="browser")
app.add_typer(engine_app, name="engine")
app.add_typer(board_app, name="board")
app.add_typer(perception_app, name="perception")
app.add_typer(mouse_app, name="mouse")
app.add_typer(execution_app, name="execution")
app.add_typer(session_app, name="session")
app.add_typer(database_app, name="database")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"{APP_NAME} {__version__} (Phase {PHASE})")
        raise typer.Exit()


@app.callback()
def _root(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """NEXUS CHESS AI command line interface."""
    del version


def _settings() -> Settings:
    try:
        return load_settings()
    except ChessAIError as exc:
        _fail(exc, code=2)


def _trainer_lan_token(settings: Settings) -> str:
    """Return a stable LAN access token stored in the per-user data directory."""
    path = settings.data_dir / "trainer-token.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(12)
    path.write_text(token + "\n", encoding="utf-8")
    return token


def _fail(exc: ChessAIError, *, code: int = 1) -> NoReturn:
    output.print_error(exc.code.upper(), exc.message)
    raise typer.Exit(code=code)


def _handle_exception(exc: Exception, *, code: int, label: str) -> NoReturn:
    if isinstance(exc, ChessAIError):
        _fail(exc, code=code)
    output.print_error(label, str(exc))
    raise typer.Exit(code=code)


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coroutine)


def _status_payload(status: ComponentStatus) -> dict[str, Any]:
    payload = asdict(status)
    payload["state"] = status.state.value
    payload["details"] = dict(status.details)
    return payload


@app.command("info")
def info() -> None:
    """Show application identity and honest implementation status."""
    settings = _settings()
    application = create_application(settings)
    snapshot = _run(application.snapshot())
    show_banner()
    table = Table(show_header=False, box=None, pad_edge=False)
    table.add_column("field", style="bold cyan", no_wrap=True)
    table.add_column("value")
    table.add_row("Application", snapshot.app_name)
    table.add_row("Version", snapshot.version)
    table.add_row("Phase", f"{snapshot.phase} - {snapshot.phase_name}")
    table.add_row("Lifecycle", snapshot.state.value)
    table.add_row("Working directory", str(Path.cwd()))
    table.add_row("Data directory", str(snapshot.data_dir))
    table.add_row("Database", str(snapshot.database_path))
    table.add_row("Execution mode", snapshot.execution_mode)
    table.add_row("Emergency stop", "ENGAGED" if snapshot.emergency_engaged else "clear")
    table.add_row(
        "Chrome/CDP",
        f"{snapshot.browser.state.value.upper()} (Phase {snapshot.browser.phase})",
    )
    table.add_row(
        "Stockfish",
        f"{snapshot.engine.state.value.upper()} (Phase {snapshot.engine.phase})",
    )
    output.console.print(table)
    output.console.print(
        "\n[dim]Phase 6 release 1.0.0: hardened local sessions, diagnostics, "
        "benchmarks, database tools, and portable Windows CLI packaging.[/dim]"
    )


@config_app.command("show")
def config_show(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Show resolved configuration with secret-like keys redacted."""
    settings = _settings()
    payload = settings.safe_dump()
    if as_json:
        output.print_json(payload)
        return

    table = Table(title="Resolved configuration")
    table.add_column("Setting", style="bold cyan")
    table.add_column("Value")
    for key, value in _flatten(payload):
        table.add_row(key, value)
    output.console.print(table)


def _flatten(value: Any, prefix: str = "") -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(_flatten(item, name))
    elif isinstance(value, list):
        rows.append((prefix, json.dumps(value, ensure_ascii=False)))
    else:
        rows.append((prefix, str(value)))
    return rows


@browser_app.command("launch")
def browser_launch(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Launch a dedicated managed Chrome and verify CDP attachment."""
    settings = _settings()
    connector = create_browser_connector(settings)
    try:
        outcome = _run(connector.launch())
    except ChessAIError as exc:
        _fail(exc)
    except KeyboardInterrupt:
        output.print_error("INTERRUPTED", "launch was interrupted")
        raise typer.Exit(code=130) from None
    if as_json:
        output.print_json(
            {
                "state": outcome.state.to_dict(),
                "chrome_version": outcome.chrome_version,
                "tabs": [asdict(tab) for tab in outcome.tabs],
            }
        )
        return
    output.print_launch_outcome(outcome)


@browser_app.command("status")
def browser_status(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Show real CDP reachability, ownership, PID, and selected tab."""
    settings = _settings()
    connector = create_browser_connector(settings)
    view = _run(connector.status_view())
    if as_json:
        output.print_json(view.to_dict())
        return
    output.print_browser_status(view)


@browser_app.command("disconnect")
def browser_disconnect(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Close the CDP connection without stopping Chrome."""
    settings = _settings()
    connector = create_browser_connector(settings)
    _run(connector.disconnect())
    view = _run(connector.status_view())
    if as_json:
        output.print_json({"disconnected": True, "browser": view.to_dict()})
        return
    output.console.print("[green]CDP connection closed.[/green] Chrome is left running.")
    output.print_browser_status(view)


@browser_app.command("stop")
def browser_stop(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Stop only the Chrome instance owned by NEXUS CHESS AI."""
    settings = _settings()
    connector = create_browser_connector(settings)
    outcome = _run(connector.stop())
    if as_json:
        payload = asdict(outcome)
        payload["ownership"] = outcome.ownership.value
        output.print_json(payload)
        return
    output.print_stop_outcome(outcome)
    if not outcome.stopped and outcome.ownership.value == "attached":
        output.console.print(
            "[yellow]Attached Chrome was not stopped. Only the CDP connection is ours.[/yellow]"
        )


@browser_app.command("tabs")
def browser_tabs(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """List tabs with stable CDP target identifiers."""
    settings = _settings()
    connector = create_browser_connector(settings)

    async def _tabs() -> list[Any]:
        try:
            await connector.connect()
            return list(await connector.list_tabs())
        finally:
            await connector.disconnect()

    try:
        tabs = _run(_tabs())
    except ChessAIError as exc:
        _fail(exc)
    if as_json:
        output.print_json([asdict(tab) for tab in tabs])
        return
    output.print_tabs(tabs)


@browser_app.command("select")
def browser_select(
    tab: str = typer.Option(..., "--tab", help="Stable CDP tab id from 'browser tabs'."),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Select the read-only observation target without changing the page."""
    settings = _settings()
    connector = create_browser_connector(settings)

    async def _select() -> Any:
        try:
            await connector.connect()
            return await connector.select_tab(tab)
        finally:
            await connector.disconnect()

    try:
        result = _run(_select())
    except ChessAIError as exc:
        _fail(exc)
    if as_json:
        output.print_json(asdict(result))
        return
    output.console.print(f"[green]Selected tab:[/green] {result.tab_id}")
    output.console.print(f"URL: {result.url}")
    output.console.print(f"Title: {result.title}")


@browser_app.command("inspect")
def browser_inspect(
    tab: str | None = typer.Option(None, "--tab", help="Stable CDP tab id to inspect."),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Inspect page metadata, DOM structure, UI elements, and canvas state."""
    settings = _settings()
    connector = create_browser_connector(settings)

    async def _inspect() -> Any:
        try:
            return await connector.inspect(tab)
        finally:
            await connector.disconnect()

    try:
        snapshot = _run(_inspect())
    except ChessAIError as exc:
        _fail(exc)
    if as_json:
        payload = asdict(snapshot)
        payload["captured_at"] = snapshot.captured_at.isoformat()
        output.print_json(payload)
        return
    output.print_page_inspection(snapshot)


@browser_app.command("observe")
def browser_observe(
    tab: str | None = typer.Option(None, "--tab", help="Stable CDP tab id to observe."),
    seconds: int = typer.Option(
        0,
        "--seconds",
        min=0,
        help="Stop after N seconds; 0 = until Ctrl+C.",
    ),
    stats: bool = typer.Option(False, "--stats", help="Show last-known observer statistics."),
    stop: bool = typer.Option(False, "--stop", help="Request a running observer to stop."),
) -> None:
    """Observe DOM mutations in real time and print bounded events."""
    settings = _settings()
    connector = create_browser_connector(settings)
    control = connector.observer_control

    if stats and stop:
        output.print_error("ARGUMENT_ERROR", "use either --stats or --stop, not both")
        raise typer.Exit(code=2)
    if stats:
        state = control.load()
        if state is None:
            output.console.print("[yellow]No observer state exists yet.[/yellow]")
            return
        payload = state.to_dict()
        merged = {
            **payload.get("stats", {}),
            "running": state.running,
            "stop_requested": state.stop_requested,
            "pid": state.pid,
            "tab_id": state.tab_id,
        }
        output.print_observer_stats(merged)
        return
    if stop:
        state = control.request_stop()
        output.console.print(
            "[green]Stop requested.[/green] "
            f"running={state.running} tab={state.tab_id or '-'}"
        )
        return

    async def _observe() -> dict[str, Any] | None:
        observer = None
        try:
            observer, snapshot, resolved_tab = await connector.create_observer(tab_id=tab)
            ownership = connector.ownership
            control.start(tab_id=resolved_tab)
            renderer = ObserverRenderer(
                ownership=ownership,
                endpoint=settings.browser.cdp_endpoint,
                tab_id=resolved_tab,
                page=snapshot,
                observer=observer,
            )
            await observer.start()
            deadline = time.monotonic() + seconds if seconds > 0 else None
            last_stats_write = 0.0
            with Live(
                renderer.render(),
                console=output.console,
                refresh_per_second=4,
                transient=False,
            ) as live:
                while observer.running:
                    now = time.monotonic()
                    if deadline is not None and now >= deadline:
                        break
                    if control.is_stop_requested():
                        break
                    remaining = max(0.0, deadline - now) if deadline is not None else None
                    renderer.set_remaining(remaining)
                    live.update(renderer.render())
                    if now - last_stats_write >= 1.0:
                        control.update_stats(observer.stats.to_dict(), running=True)
                        last_stats_write = now
                    await asyncio.sleep(0.2)
            return stats_payload(observer)
        finally:
            if observer is not None:
                with suppress(Exception):
                    await observer.stop()
                with suppress(Exception):
                    control.mark_stopped(stats=observer.stats.to_dict())
            await connector.disconnect()

    try:
        final_stats = _run(_observe())
    except KeyboardInterrupt:
        output.console.print("\n[yellow]Observer stopped by user.[/yellow]")
        state = control.load()
        if state is not None:
            output.print_observer_stats(
                {**state.stats, "running": state.running, "tab_id": state.tab_id}
            )
        raise typer.Exit(code=0) from None
    except ChessAIError as exc:
        _fail(exc)
    if final_stats is not None:
        output.print_observer_stats(final_stats, title="Final observer statistics")
    output.console.print("[dim]Observer stopped. Chrome is left running.[/dim]")


@engine_app.command("status")
def engine_status(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Report real Stockfish discovery and process state, without starting it."""
    settings = _settings()
    engine = StockfishEngine(settings.engine)
    status = _run(engine.status())
    if as_json:
        output.print_json(_status_payload(status))
        return
    output.print_component_status("Stockfish", status)
    output.console.print(
        "\n[dim]A persistent engine process starts only for analysis or engine test.[/dim]"
    )


@engine_app.command("locate")
def engine_locate(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Find and hash-verify a Stockfish executable without running it."""
    settings = _settings()
    try:
        installation = _run(StockfishEngine(settings.engine).locate())
    except ChessAIError as exc:
        _fail(exc)
    if as_json:
        output.print_json(
            {
                "path": str(installation.path),
                "source": installation.source,
                "sha256": installation.sha256,
                "pe_header": installation.pe_header,
                "verified_checksum": installation.verified_checksum,
            }
        )
        return
    output.print_engine_location(
        path=str(installation.path),
        source=installation.source,
        sha256=installation.sha256,
        pe_header=installation.pe_header,
        verified_checksum=installation.verified_checksum,
    )


@engine_app.command("test")
def engine_test(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Start Stockfish, complete UCI handshake, and show actual options."""
    settings = _settings()
    engine = StockfishEngine(settings.engine)

    async def _test() -> tuple[EngineInfo, EngineHealth]:
        try:
            info = await engine.start()
            health = await engine.health()
            return info, health
        finally:
            await engine.close()

    try:
        info, health = _run(_test())
    except ChessAIError as exc:
        _fail(exc)
    if as_json:
        output.print_json(
            {
                "info": info.model_dump(mode="json"),
                "health": health.model_dump(mode="json"),
            }
        )
        return
    output.print_engine_info(info, health)
    output.print_engine_options(info.options)


@engine_app.command("configure")
def engine_configure(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Validate configured Threads/Hash/MultiPV against the actual engine."""
    settings = _settings()
    engine = StockfishEngine(settings.engine)

    async def _configure() -> tuple[EngineInfo, EngineHealth]:
        try:
            info = await engine.start()
            health = await engine.health()
            return info, health
        finally:
            await engine.close()

    try:
        info, health = _run(_configure())
    except ChessAIError as exc:
        _fail(exc)
    if as_json:
        output.print_json(
            {
                "info": info.model_dump(mode="json"),
                "health": health.model_dump(mode="json"),
            }
        )
        return
    output.print_engine_info(info, health)


@board_app.command("status")
def board_status() -> None:
    """Show the last persisted browser board observation."""
    settings = _settings()
    stored = BoardStateStore(settings.data_dir / "board-state.json").load()
    if stored is None:
        output.console.print(
            "[yellow]No board observation is stored.[/yellow] Run 'chess-ai board observe'."
        )
        return
    output.print_board_observation(stored.observation)
    confidence = confidence_for(stored.observation)
    output.console.print(
        f"Confidence level: [bold]{confidence.level.value}[/bold] "
        f"({confidence.score:.2f}) analysis_ready={confidence.analysis_ready}"
    )
    if stored.reconciliation is not None:
        output.print_reconciliation(stored.reconciliation)


@board_app.command("fen")
def board_fen() -> None:
    """Print the last validated board FEN with completeness warnings."""
    settings = _settings()
    stored = BoardStateStore(settings.data_dir / "board-state.json").load()
    if stored is None or not stored.observation.current_fen:
        output.print_error("BOARD_NOT_AVAILABLE", "no stored board FEN; run board observe first")
        raise typer.Exit(code=1)
    output.console.print(stored.observation.current_fen)
    if stored.observation.observation_completeness is not ObservationCompleteness.COMPLETE:
        output.console.print(
            "[yellow]WARNING:[/yellow] this FEN is "
            f"{stored.observation.observation_completeness.value}; it is not a fully verified "
            "game position for move execution."
        )


@board_app.command("validate")
def board_validate(
    fen: str = typer.Option(..., "--fen", help="FEN to validate."),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Validate all FEN fields and detect illegal positions."""
    settings = _settings()
    validation = FenManager(settings.chess).validate(fen)
    if as_json:
        output.print_json(validation.model_dump(mode="json"))
    else:
        output.print_fen_validation(validation)
    if not validation.valid:
        raise typer.Exit(code=1)


@board_app.command("observe")
def board_observe() -> None:
    """Read one board observation through the Phase 2 browser boundary."""
    settings = _settings()
    adapter = LocalFixtureChessAdapter(settings.chess)
    connector = create_browser_connector(settings)

    async def _observe() -> BoardObservation:
        try:
            await connector.connect()
            snapshot = await connector.inspect()
            if not adapter.supports(snapshot):
                raise ObservationIncompleteError(
                    "no chess page adapter supports this page",
                    details={"title": snapshot.title, "url": snapshot.url},
                )
            return await adapter.observe(snapshot)
        finally:
            await connector.disconnect()

    try:
        observation = _run(_observe())
    except ChessAIError as exc:
        _fail(exc)
    store = BoardStateStore(settings.data_dir / "board-state.json")
    store.save(observation)
    output.print_board_observation(observation)
    confidence = confidence_for(observation)
    output.console.print(
        f"Confidence: [bold]{confidence.level.value}[/bold] "
        f"analysis_ready={confidence.analysis_ready}"
    )
    if not observation.analysis_ready:
        output.console.print(
            "[yellow]Position is not fully verified; analysis is exploratory only.[/yellow]"
        )


@board_app.command("reconcile")
def board_reconcile() -> None:
    """Compare the stored position with a fresh browser observation."""
    settings = _settings()
    store = BoardStateStore(settings.data_dir / "board-state.json")
    stored = store.load()
    if stored is None or not stored.observation.current_fen:
        output.print_error("BOARD_NOT_AVAILABLE", "run 'chess-ai board observe' first")
        raise typer.Exit(code=1)
    adapter = LocalFixtureChessAdapter(settings.chess)
    connector = create_browser_connector(settings)

    async def _observe() -> BoardObservation:
        try:
            await connector.connect()
            snapshot = await connector.inspect()
            if not adapter.supports(snapshot):
                raise ObservationIncompleteError(
                    "no chess page adapter supports this page",
                    details={"title": snapshot.title, "url": snapshot.url},
                )
            return await adapter.observe(snapshot)
        finally:
            await connector.disconnect()

    try:
        current = _run(_observe())
    except ChessAIError as exc:
        _fail(exc)
    board = FenManager(settings.chess).parse(stored.observation.current_fen)
    result = reconcile(
        board=board,
        observed_pieces=current.piece_positions,
        observed_side=current.side_to_move,
        observed_fen=current.current_fen,
        fen_manager=FenManager(settings.chess),
        completeness=current.observation_completeness,
    )
    output.print_reconciliation(result)
    store.save(current, result)
    if result.resync_required:
        output.console.print(
            "[red]POSITION_DESYNC:[/red] do not analyze or execute. Run board observe "
            "again after the page stabilizes."
        )
        raise typer.Exit(code=2)


@app.command("analyze")
def analyze(
    fen: str | None = typer.Option(None, "--fen", help="FEN to analyze."),
    pgn: str | None = typer.Option(None, "--pgn", help="PGN file to analyze."),
    file: str | None = typer.Option(None, "--file", help="FEN or PGN file to analyze."),
    time_limit: float | None = typer.Option(None, "--time", min=0.05, max=300),
    depth: int | None = typer.Option(None, "--depth", min=1, max=100),
    nodes: int | None = typer.Option(None, "--nodes", min=1),
    multipv: int = typer.Option(1, "--multipv", min=1, max=3),
) -> None:
    """Analyze a FEN, PGN file, or auto-detected position file."""
    settings = _settings()
    sources = [value is not None for value in (fen, pgn, file)]
    if sum(sources) != 1:
        output.print_error("ARGUMENT_ERROR", "use exactly one of --fen, --pgn, or --file")
        raise typer.Exit(code=2)

    pgn_text: str | None = None
    fen_text: str | None = fen
    if pgn is not None:
        pgn_text = _read_text_file(Path(pgn), settings.chess.max_pgn_chars)
    if file is not None:
        path = Path(file)
        raw = _read_text_file(path, settings.chess.max_pgn_chars)
        if path.suffix.lower() == ".pgn" or raw.lstrip().startswith("[Event "):
            pgn_text = raw
        else:
            fen_text = raw.strip()

    engine_settings = settings.engine.model_copy(update={"multipv": multipv})
    engine = StockfishEngine(engine_settings)
    limit = (
        None
        if time_limit is None and depth is None and nodes is None
        else SearchLimit(time_s=time_limit, depth=depth, nodes=nodes)
    )

    async def _analyze() -> tuple[AnalysisBundle, EngineHealth]:
        try:
            if pgn_text is not None:
                bundle = await engine.analysis.analyze_pgn(
                    pgn_text,
                    limit=limit,
                    multipv=multipv,
                )
            else:
                if fen_text is None:
                    raise ObservationIncompleteError("no FEN or PGN source was provided")
                bundle = await engine.analysis.analyze_fen(
                    fen_text.strip(),
                    limit=limit,
                    multipv=multipv,
                )
            health = await engine.health()
            return bundle, health
        finally:
            await engine.close()

    try:
        bundle, health = _run(_analyze())
    except ChessAIError as exc:
        _fail(exc)
    output.print_analysis(bundle, health)


def _read_text_file(path: Path, max_chars: int) -> str:
    if not path.is_file():
        output.print_error("FILE_NOT_FOUND", str(path))
        raise typer.Exit(code=2)
    if path.stat().st_size > max_chars * 4:
        output.print_error("FILE_TOO_LARGE", f"{path} exceeds the configured input limit")
        raise typer.Exit(code=2)
    return path.read_text(encoding="utf-8", errors="strict")[:max_chars]


@perception_app.command("status")
def perception_status(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Show capture, monitor, calibration, and vision thresholds."""
    settings = _settings()
    manager = _perception_manager(settings)
    payload = manager.status()
    if as_json:
        output.print_json(payload)
        return
    output.print_monitors(manager.capture.list_monitors())
    calibration = manager.calibration.load()
    output.console.print(
        f"Theme: [bold]{manager.theme.name}[/bold] | "
        f"board threshold: {settings.perception.board_confidence_threshold:.2f} | "
        f"piece threshold: {settings.perception.piece_confidence_threshold:.2f}"
    )
    if calibration:
        output.print_calibration(calibration)
    else:
        output.console.print(
            "[yellow]No calibration stored.[/yellow] Run "
            "'chess-ai perception calibrate'."
        )


@perception_app.command("snapshot")
def perception_snapshot(
    monitor: str | None = typer.Option(None, "--monitor", help="Monitor id."),
    output_path: Annotated[
        Path | None,
        typer.Option("--output", help="PNG output path."),
    ] = None,
) -> None:
    """Capture the screen or one monitor to a documented test/data path."""
    settings = _settings()
    manager = _perception_manager(settings)
    try:
        frame, monitor_info = manager.snapshot(monitor)
    except (ChessAIError, ValueError) as exc:
        _handle_exception(exc, code=1, label="PERCEPTION_ERROR")
        raise typer.Exit(code=1) from None
    path = output_path or (
        settings.data_dir
        / "perception"
        / "snapshots"
        / f"snapshot-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.png"
    )
    try:
        manager.capture.save_png(frame, path)
    except ChessAIError as exc:
        _fail(exc)
    output.console.print(f"[green]Screenshot:[/green] {path}")
    output.console.print(
        f"Monitor={monitor_info.monitor_id} size={frame.width}x{frame.height} "
        f"origin={frame.left},{frame.top} dpi_scale={frame.dpi_scale}"
    )


@perception_app.command("detect")
def perception_detect(
    monitor: str | None = typer.Option(None, "--monitor", help="Monitor id."),
    orientation: str = typer.Option("white", "--orientation", help="white or black."),
    overlay: Annotated[
        Path | None,
        typer.Option("--overlay", help="Write 8x8 overlay PNG."),
    ] = None,
) -> None:
    """Capture and detect an 8x8 board with OpenCV."""
    settings = _settings()
    manager = _perception_manager(settings)
    try:
        frame, monitor_info = manager.snapshot(monitor)
        detection = manager.detect(frame, monitor_info, orientation=_orientation(orientation))
    except (ChessAIError, ValueError) as exc:
        _handle_exception(exc, code=1, label="PERCEPTION_ERROR")
        raise typer.Exit(code=1) from None
    output.print_board_detection(detection)
    if overlay is not None and detection.detected:
        output_path = overlay
        if detection.bbox:
            geometry = BoardGeometry(
                *detection.bbox,
                orientation=_orientation(orientation),
                monitor_id=detection.monitor_id,
                dpi_scale=frame.dpi_scale,
            )
            overlay_image = geometry.overlay(frame.image)
            import cv2

            output_path.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(output_path), overlay_image)
            output.console.print(f"Overlay: {output_path}")
    if not detection.detected:
        raise typer.Exit(code=1)


@perception_app.command("board")
def perception_board(
    monitor: str | None = typer.Option(None, "--monitor", help="Monitor id."),
    orientation: str = typer.Option("white", "--orientation", help="white or black."),
) -> None:
    """Detect the board and recognize all pieces from screenshot pixels."""
    settings = _settings()
    manager = _perception_manager(settings)
    try:
        frame, monitor_info = manager.snapshot(monitor)
        detection = manager.detect(frame, monitor_info, orientation=_orientation(orientation))
        visual = manager.recognize_visual(
            frame,
            detection,
            orientation=_orientation(orientation),
        )
    except (ChessAIError, ValueError) as exc:
        _handle_exception(exc, code=1, label="PERCEPTION_ERROR")
        raise typer.Exit(code=1) from None
    output.print_board_detection(detection)
    output.print_visual_board(visual)
    if visual.status is not PerceptionStatus.VALID:
        raise typer.Exit(code=1)


@perception_app.command("calibrate")
def perception_calibrate(
    monitor: str | None = typer.Option(None, "--monitor", help="Monitor id."),
    orientation: str = typer.Option("white", "--orientation", help="white or black."),
    bbox: str | None = typer.Option(None, "--bbox", help="Manual board box: x,y,w,h."),
    viewport_width: int = typer.Option(0, "--viewport-width"),
    viewport_height: int = typer.Option(0, "--viewport-height"),
    dpr: float = typer.Option(1.0, "--dpr", min=0.5, max=4.0),
) -> None:
    """Store and verify a board calibration with an 8x8 overlay."""
    settings = _settings()
    manager = _perception_manager(settings)
    try:
        frame, monitor_info = manager.snapshot(monitor)
        selected_orientation = _orientation(orientation)
        if bbox:
            geometry = BoardGeometry(
                *_parse_bbox(bbox),
                orientation=selected_orientation,
                monitor_id=monitor_info.monitor_id,
                dpi_scale=monitor_info.scale,
            )
            grid = SquareDetector(manager.theme).validate(frame.image, geometry)
            if not grid.valid:
                raise CalibrationError(
                    "manual bbox does not form a valid 8x8 board",
                    details={"grid": grid.model_dump()},
                )
            detection = BoardDetection(
                detected=True,
                status=PerceptionStatus.VALID,
                bbox=(geometry.left, geometry.top, geometry.width, geometry.height),
                corners=geometry.corners,
                confidence=0.8,
                square_width=geometry.square_width,
                square_height=geometry.square_height,
                monitor_id=monitor_info.monitor_id,
                theme=manager.theme.name,
                grid=grid,
            )
        else:
            detection = manager.detect(
                frame,
                monitor_info,
                orientation=selected_orientation,
            )
        viewport = ViewportSnapshot(
            width=viewport_width,
            height=viewport_height,
            device_scale_factor=dpr,
        )
        calibration = manager.calibration.create(
            detection=detection,
            monitor=monitor_info,
            frame=frame,
            orientation=selected_orientation,
            viewport=viewport,
            theme=manager.theme.name,
        )
        overlay_path = (
            settings.data_dir
            / "perception"
            / f"{calibration.calibration_id}-overlay.png"
        )
        manager.calibration.write_overlay(calibration, frame, overlay_path)
    except (ChessAIError, ValueError) as exc:
        _handle_exception(exc, code=1, label="PERCEPTION_ERROR")
        raise typer.Exit(code=1) from None
    output.print_calibration(calibration)
    output.console.print(f"Overlay: {overlay_path}")
    output.console.print(f"Calibration file: {manager.calibration.path}")


@perception_app.command("validate")
def perception_validate(
    monitor: str | None = typer.Option(None, "--monitor", help="Monitor id."),
) -> None:
    """Recapture and prove that the stored calibration is still valid."""
    settings = _settings()
    manager = _perception_manager(settings)
    calibration = manager.calibration.load()
    if calibration is None:
        output.print_error("CALIBRATION_ERROR", "no calibration stored")
        raise typer.Exit(code=1)
    try:
        frame, monitor_info = manager.snapshot(monitor or calibration.monitor_id)
        detection = manager.detect(
            frame,
            monitor_info,
            orientation=calibration.orientation,
        )
        validation = manager.calibration.validate(
            calibration,
            monitor=monitor_info,
            frame=frame,
            detection=detection,
        )
        overlay_path = settings.data_dir / "perception" / "calibration-validation.png"
        manager.calibration.write_overlay(calibration, frame, overlay_path)
    except ChessAIError as exc:
        _fail(exc)
    output.print_calibration_validation(validation)
    output.console.print(f"Overlay: {overlay_path}")
    if not validation.valid:
        raise typer.Exit(code=1)


def _origin_for_url(url: str) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _parse_point(value: str) -> MousePoint:
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 2:
        raise ValueError("point must be x,y")
    return MousePoint(x=parts[0], y=parts[1])


def _parse_bbox(value: str) -> tuple[int, int, int, int]:
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must be x,y,width,height")
    if parts[2] <= 0 or parts[3] <= 0:
        raise ValueError("bbox width and height must be positive")
    return parts[0], parts[1], parts[2], parts[3]


def _orientation(value: str) -> Orientation:
    normalized = value.strip().lower()
    if normalized == "white":
        return "white"
    if normalized == "black":
        return "black"
    raise ValueError("orientation must be white or black")


def _perception_manager(settings: Settings) -> PerceptionManager:
    return PerceptionManager(
        settings.perception,
        settings.chess,
        data_dir=settings.data_dir,
    )


def _mouse_controller(settings: Settings) -> WindowsMouseController:
    application = create_application(settings)
    return WindowsMouseController(
        settings.execution,
        guard=application.components.execution_guard,
    )


@mouse_app.command("status")
def mouse_status() -> None:
    """Show mouse execution mode, guard state, and pressed buttons."""
    settings = _settings()
    application = create_application(settings)
    controller = WindowsMouseController(
        settings.execution,
        guard=application.components.execution_guard,
    )
    status = controller.status()
    output.print_json(status)
    decision = application.components.execution_guard.evaluate("mouse status")
    output.console.print(f"Guard: {decision.code} - {decision.reason}")


@mouse_app.command("diagnostics")
def mouse_diagnostics() -> None:
    """Show monitors, cursor, DPI, and managed Chrome window mapping."""
    settings = _settings()
    inspector = WindowsWindowInspector()
    diagnostics = inspector.diagnostics()
    windows: list[WindowMetrics] = []
    state = BrowserRegistry(settings.data_dir / "browser-state.json").load()
    if state is not None and state.pid is not None:
        metrics = inspector.find_window_for_pid(state.pid)
        if metrics is not None:
            windows.append(metrics)
    output.print_mouse_diagnostics(diagnostics, windows)


@execution_app.command("status")
def execution_status() -> None:
    """Show execution mode, origin allowlist, and calibration status."""
    settings = _settings()
    application = create_application(settings)
    decision = application.components.execution_guard.evaluate("execution status")
    calibration = _perception_manager(settings).calibration.load()
    table = Table(title="Execution status")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Mode", settings.execution.mouse_execution_mode)
    table.add_row("Guard", f"{decision.code}: {decision.reason}")
    table.add_row("Allowed origins", ", ".join(settings.execution.allowed_origins))
    table.add_row("Click strategy", settings.execution.click_strategy)
    table.add_row("Calibration", calibration.calibration_id if calibration else "none")
    table.add_row("Calibration state", calibration.state.value if calibration else "-")
    table.add_row("Rate limit", f"{settings.execution.max_actions_per_minute}/min")
    output.console.print(table)


@execution_app.command("test")
def execution_test(
    target: str = typer.Option("local-fixture", "--target"),
    uci: str = typer.Option(..., "--uci", help="Legal UCI move on the current fixture."),
    promote_widget: str | None = typer.Option(
        None,
        "--promotion-widget",
        help="Optional x,y screen point for a promotion button.",
    ),
) -> None:
    """Execute one explicitly authorized move on the localhost fixture."""
    settings = _settings()
    if target != "local-fixture":
        output.print_error("EXECUTION_DENIED", "Phase 4 supports only --target local-fixture")
        raise typer.Exit(code=2)
    if settings.execution.mouse_execution_mode != "enabled":
        output.print_error(
            "EXECUTION_DISABLED",
            "set CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE=enabled only for local tests",
        )
        raise typer.Exit(code=2)
    application = create_application(settings)
    calibrations = _perception_manager(settings).calibration
    calibration = calibrations.load()
    if calibration is None:
        output.print_error("CALIBRATION_ERROR", "run 'chess-ai perception calibrate' first")
        raise typer.Exit(code=2)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    authorizer = ExecutionAuthorizer(
        settings.execution,
        application.components.execution_guard,
    )
    mouse = WindowsMouseController(
        settings.execution,
        guard=application.components.execution_guard,
    )
    executor = MoveExecutor(
        settings.execution,
        mouse=mouse,
        calibration_manager=calibrations,
        authorizer=authorizer,
        auditor=ExecutionAuditor(settings.data_dir / "execution-audit.jsonl"),
    )
    store = ExecutionStore(settings.data_dir / "last-execution.json")
    promotion_point = _parse_point(promote_widget) if promote_widget else None

    async def _execute_local() -> ExecutionResult:
        try:
            await connector.connect()
            tab_id, page = await connector.open_page()
            await page.bring_to_front()
            state = BrowserRegistry(settings.data_dir / "browser-state.json").load()
            inspector = WindowsWindowInspector()
            window = (
                inspector.find_window_for_pid(state.pid)
                if state is not None and state.pid is not None
                else None
            )
            if window is not None:
                activate_window(window.hwnd)
            await asyncio.sleep(0.5)
            snapshot = await connector.inspect(tab_id)
            if not adapter.supports(snapshot):
                raise ObservationIncompleteError("current tab is not the local chess fixture")
            observation = await adapter.observe(snapshot)
            if not observation.analysis_ready or not observation.current_fen:
                raise ObservationIncompleteError("fixture board is not fully verified")
            origin = _origin_for_url(page.url)
            from urllib.parse import urlparse

            if (urlparse(origin).hostname or "").lower() not in {
                "127.0.0.1",
                "localhost",
                "::1",
            }:
                raise ExecutionDeniedError("execution is loopback-only")
            manager = _perception_manager(settings)
            frame, monitor = manager.snapshot(calibration.monitor_id)
            detection = manager.detect(
                frame,
                monitor,
                orientation=calibration.orientation,
            )
            viewport = viewport_snapshot(await read_viewport_metrics(page))
            validation = calibrations.validate(
                calibration,
                monitor=monitor,
                frame=frame,
                detection=detection,
                viewport=viewport,
            )
            if not validation.valid:
                raise CalibrationError(
                    "calibration is stale",
                    details={"reasons": list(validation.reasons)},
                )
            observation = observation.model_copy(
                update={"calibration_id": calibration.calibration_id}
            )
            target_obj = ExecutionTarget(
                target_id=target,
                origin=origin,
                tab_id=tab_id,
                process_id=state.pid if state else None,
                window_handle=window.hwnd if window is not None else None,
                title="",
            )
            authorization = issue_local_authorization(
                target_obj,
                ttl_seconds=settings.execution.authorization_ttl_seconds,
            )
            fen = observation.current_fen
            if not fen:
                raise ObservationIncompleteError("fixture FEN is unavailable")
            board = FenManager(settings.chess).parse(fen)
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                raise ChessAIError("UCI move is illegal on the current fixture position")
            source = chess.square_name(move.from_square)
            destination = chess.square_name(move.to_square)
            board_after = board.copy()
            san = board_after.san(move)
            board_after.push(move)
            request = ExecutionRequest(
                target=target_obj,
                authorization=authorization,
                calibration_id=calibration.calibration_id,
                board_fen=fen,
                uci=uci,
                san=san,
                source_square=source,
                destination_square=destination,
                promotion=move.uci()[-1] if move.promotion else None,
                promotion_widget_point=promotion_point,
                expected_fen_after=board_after.fen(),
            )

            async def observe_after() -> BoardObservation:
                current = await connector.inspect(tab_id)
                return await adapter.observe(current)

            result = await executor.execute(
                request,
                observation=observation,
                calibration_validation=validation,
                current_origin=origin,
                current_tab_id=tab_id,
                monitor=monitor,
                process_id=target_obj.process_id,
                observe_after=observe_after,
            )
            store.save(
                result,
                calibration_id=calibration.calibration_id,
                tab_id=tab_id,
                origin=origin,
            )
            return result
        finally:
            await connector.disconnect()

    try:
        result = _run(_execute_local())
    except (ChessAIError, ValueError) as exc:
        _handle_exception(exc, code=2, label="EXECUTION_ERROR")
        raise typer.Exit(code=2) from None
    output.print_execution_result(result)
    if result.status is not ExecutionStatus.SUCCESS:
        raise typer.Exit(code=1)


@execution_app.command("verify")
def execution_verify() -> None:
    """Compare the latest observed fixture position with the last expected FEN."""
    settings = _settings()
    store = ExecutionStore(settings.data_dir / "last-execution.json")
    payload = store.load()
    if payload is None:
        output.print_error("EXECUTION_ERROR", "no previous execution result")
        raise typer.Exit(code=1)
    result_data = payload["result"]
    result = ExecutionResult.model_validate(result_data)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)

    async def _observe() -> BoardObservation:
        try:
            await connector.connect()
            snapshot = await connector.inspect()
            if not adapter.supports(snapshot):
                raise ObservationIncompleteError("current tab is not the fixture")
            return await adapter.observe(snapshot)
        finally:
            await connector.disconnect()

    try:
        actual = _run(_observe())
    except ChessAIError as exc:
        _fail(exc)
    verification = ExecutionVerifier().verify(
        before_fen=result.before_fen,
        expected_fen_after=result.expected_fen_after or result.before_fen,
        actual=actual,
        expected_move_uci=result.move_uci,
    )
    output.console.print(
        f"Verification: [bold]{verification.status.value}[/bold] verified={verification.verified} "
        f"{verification.detail}"
    )
    if not verification.verified:
        raise typer.Exit(code=1)


@execution_app.command("stop")
def execution_stop() -> None:
    """Engage emergency stop and release all mouse buttons immediately."""
    settings = _settings()
    emergency = EmergencyStop(settings.emergency_stop_path)
    emergency.engage("execution_stop")
    mouse = WindowsMouseController(settings.execution)
    released = mouse.release_all()
    output.print_json(
        {
            "emergency_stop": "engaged",
            "mouse_buttons_released": released,
            "pressed_buttons": list(mouse.backend.pressed_buttons()),
        }
    )


@execution_app.command("reset")
def execution_reset() -> None:
    """Clear emergency stop only after all mouse buttons are released."""
    settings = _settings()
    mouse = WindowsMouseController(settings.execution)
    released = mouse.release_all()
    pressed = tuple(mouse.backend.pressed_buttons())
    if not released or pressed:
        output.print_error(
            "EXECUTION_NOT_SAFE",
            f"mouse buttons remain pressed: {', '.join(pressed) or 'release failure'}",
        )
        raise typer.Exit(code=1)
    emergency = EmergencyStop(settings.emergency_stop_path)
    cleared = emergency.clear()
    output.print_json(
        {
            "mouse_buttons_released": True,
            "emergency_stop_cleared": cleared,
        }
    )


@app.command("start")
def start_session(
    color: str = typer.Option("auto", "--color", help="white, black, or auto."),
    target: str = typer.Option(
        "local-fixture",
        "--target",
        help="local-fixture or remote observe target.",
    ),
    mode: str = typer.Option("observe", "--mode", help="observe, analyze, or execute."),
    url: Annotated[str | None, typer.Option("--url", help="Target page URL.")] = None,
    max_cycles: int = typer.Option(0, "--max-cycles", help="0 uses configured limit."),
    analysis_time: float = typer.Option(
        0.0,
        "--analysis-time",
        help="Seconds; 0 uses configured default.",
    ),
) -> None:
    """Start a Phase 5 autonomous session on an authorized target."""

    settings = _settings()
    try:
        requested_color = PlayerColor.parse(color)
        requested_mode = GameMode.parse(mode)
    except ValueError as exc:
        output.print_error("GAME_CONFIGURATION_ERROR", str(exc))
        raise typer.Exit(code=2) from None
    if requested_mode is GameMode.AUTHORIZED_SANDBOX_EXECUTION:
        if target != "local-fixture":
            output.print_error(
                "EXECUTION_DENIED",
                "engine-assisted execution is limited to --target local-fixture",
            )
            raise typer.Exit(code=2)
        if settings.execution.mouse_execution_mode != "enabled":
            output.print_error(
                "EXECUTION_DISABLED",
                "set CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE=enabled for a sandbox session",
            )
            raise typer.Exit(code=2)
    fixture_url = url or (settings.game.fixture_url if target == "local-fixture" else None)
    if fixture_url is None:
        output.print_error("GAME_CONFIGURATION_ERROR", "remote observe sessions require --url")
        raise typer.Exit(code=2)
    origin = _origin_for_url(fixture_url)
    if requested_mode is GameMode.AUTHORIZED_SANDBOX_EXECUTION:
        from urllib.parse import urlparse

        if (urlparse(origin).hostname or "").lower() not in {"127.0.0.1", "localhost", "::1"}:
            output.print_error("EXECUTION_DENIED", "execution origin must be loopback")
            raise typer.Exit(code=2)
    config = SessionConfig(
        target_id=target,
        origin=origin,
        player_color=requested_color,
        mode=requested_mode,
        fixture_url=fixture_url if target == "local-fixture" else None,
        max_cycles=max_cycles or settings.game.max_cycles,
        max_plies=settings.game.max_plies,
        analysis_time_s=analysis_time or settings.game.analysis_time_s,
        multipv=settings.game.multipv,
        auto_calibrate=settings.game.auto_calibrate_local,
    )
    database = Database(settings.database_path)
    orchestrator = create_game_orchestrator(settings, database=database)

    async def _run_start() -> GameSessionRecord:
        await database.initialize()
        try:
            context = await orchestrator.start(config)
            output.print_session_view(
                context.record,
                browser_connected=True,
                observer_active=True,
            )
            if not orchestrator.finished:
                await orchestrator.run()
            else:
                await orchestrator.shutdown()
            return orchestrator.context.record
        finally:
            await database.close()

    try:
        record = _run(_run_start())
    except KeyboardInterrupt:
        output.console.print("[yellow]Interrupted; session stopped safely.[/yellow]")
        raise typer.Exit(code=130) from None
    except (ChessAIError, GameStateError, ValueError) as exc:
        _handle_exception(exc, code=2, label="SESSION_ERROR")
    output.print_session_view(record)
    if record.status is SessionStatus.ERROR:
        raise typer.Exit(code=1)


@session_app.command("status")
def session_status(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Show the latest persisted session status."""

    settings = _settings()
    database = Database(settings.database_path)
    manager = SessionManager(database, data_dir=settings.data_dir)

    async def _load() -> GameSessionRecord | None:
        await database.initialize()
        try:
            payload = await manager.latest()
            return GameSessionRecord.model_validate(payload) if payload else None
        finally:
            await database.close()

    record = _run(_load())
    if record is None:
        output.print_error("SESSION_ERROR", "no game session has been recorded")
        raise typer.Exit(code=1)
    if as_json:
        output.print_json(record.model_dump(mode="json"))
        return
    active = manager.active()
    output.print_session_view(
        record,
        browser_connected=active is not None,
        observer_active=active is not None,
    )


@session_app.command("position")
def session_position(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Show the latest persisted FEN and position identity."""

    record = _latest_session_record()
    payload = {
        "session_id": record.session_id,
        "fen": record.current_fen,
        "position_id": record.position_id,
        "ply": record.ply,
        "side_to_move": (
            "white"
            if record.current_fen and record.current_fen.split(" ")[1] == "w"
            else "black"
        ),
        "status": record.status.value,
        "phase": record.phase.value,
    }
    if as_json:
        output.print_json(payload)
        return
    table = Table(title="Session position")
    table.add_column("Field", style="bold cyan")
    table.add_column("Value", overflow="fold")
    for key, value in payload.items():
        table.add_row(key, str(value))
    output.console.print(table)


@session_app.command("history")
def session_history() -> None:
    """Show persisted executed/analysis move history."""

    settings = _settings()
    database = Database(settings.database_path)
    manager = SessionManager(database, data_dir=settings.data_dir)

    async def _load() -> tuple[GameSessionRecord | None, list[object]]:
        await database.initialize()
        try:
            payload = await manager.latest()
            if payload is None:
                return None, []
            record = GameSessionRecord.model_validate(payload)
            return record, list(await manager.moves(record.session_id))
        finally:
            await database.close()

    record, moves = _run(_load())
    if record is None:
        output.print_error("SESSION_ERROR", "no game session has been recorded")
        raise typer.Exit(code=1)
    output.print_session_moves(moves)


@session_app.command("logs")
def session_logs() -> None:
    """Show persisted Phase 5 session events."""

    settings = _settings()
    database = Database(settings.database_path)
    manager = SessionManager(database, data_dir=settings.data_dir)

    async def _load() -> tuple[GameSessionRecord | None, list[object]]:
        await database.initialize()
        try:
            payload = await manager.latest()
            if payload is None:
                return None, []
            record = GameSessionRecord.model_validate(payload)
            return record, list(await manager.events(record.session_id))
        finally:
            await database.close()

    record, events = _run(_load())
    if record is None:
        output.print_error("SESSION_ERROR", "no game session has been recorded")
        raise typer.Exit(code=1)
    output.print_session_events(events)


@session_app.command("report")
def session_report() -> None:
    """Render a complete report from the latest persisted session."""

    record = _latest_session_record()
    settings = _settings()
    database = Database(settings.database_path)
    manager = SessionManager(database, data_dir=settings.data_dir)

    async def _load() -> tuple[list[object], list[object]]:
        await database.initialize()
        try:
            return list(await manager.moves(record.session_id)), list(
                await manager.events(record.session_id)
            )
        finally:
            await database.close()

    moves, events = _run(_load())
    output.print_session_view(record)
    output.print_session_moves(moves)
    output.print_session_events(events, limit=40)


@session_app.command("observe")
def session_observe() -> None:
    """Observe the current board through the Phase 2/3 adapter."""

    settings = _settings()
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)

    async def _observe() -> BoardObservation:
        try:
            await connector.connect()
            snapshot = await connector.inspect()
            return await adapter.observe(snapshot)
        finally:
            await connector.disconnect()

    try:
        observation = _run(_observe())
    except (ChessAIError, ValueError) as exc:
        _handle_exception(exc, code=2, label="OBSERVATION_ERROR")
    table = Table(title="Session observation")
    table.add_column("Field", style="bold cyan")
    table.add_column("Value", overflow="fold")
    table.add_row("Completeness", observation.observation_completeness.value)
    table.add_row("Confidence", f"{observation.observation_confidence:.3f}")
    table.add_row("Side to move", observation.side_to_move or "-")
    table.add_row("Orientation", observation.board_orientation or "-")
    table.add_row("FEN", observation.current_fen or "-")
    table.add_row("Moves", ", ".join(observation.move_history) or "-")
    table.add_row("Warnings", ", ".join(observation.warnings) or "-")
    output.console.print(table)
    if not observation.analysis_ready:
        raise typer.Exit(code=1)


@session_app.command("analyze")
def session_analyze(
    analysis_time: float = typer.Option(
        0.0,
        "--analysis-time",
        help="Seconds; 0 uses configured default.",
    ),
) -> None:
    """Run Stockfish on the latest persisted session position."""

    record = _latest_session_record()
    if not record.current_fen:
        output.print_error("SESSION_ERROR", "latest session has no validated FEN")
        raise typer.Exit(code=1)
    settings = _settings()
    manager = AnalysisManager(settings.engine)

    async def _analyze() -> AnalysisBundle:
        try:
            return await manager.analyze_fen(
                record.current_fen or "",
                limit=SearchLimit(
                    time_s=analysis_time or settings.game.analysis_time_s
                ),
                multipv=settings.game.multipv,
            )
        finally:
            await manager.close()

    try:
        bundle = _run(_analyze())
    except ChessAIError as exc:
        _handle_exception(exc, code=2, label="ANALYSIS_FAILED")
    output.print_analysis(bundle)


@session_app.command("pause")
def session_pause() -> None:
    """Request a graceful pause of the active session."""

    _send_session_control(ControlAction.PAUSE, "cli pause")


@session_app.command("resume")
def session_resume() -> None:
    """Request a graceful resume of the active session."""

    _send_session_control(ControlAction.RESUME, "cli resume")


@session_app.command("stop")
def session_stop() -> None:
    """Request a graceful stop of the active session."""

    _send_session_control(ControlAction.STOP, "cli stop")


@session_app.command("emergency-stop")
def session_emergency_stop() -> None:
    """Engage the latch, stop the active session, and release mouse buttons."""

    settings = _settings()
    emergency = EmergencyStop(settings.emergency_stop_path)
    emergency.engage("session emergency-stop")
    with suppress(typer.Exit):
        _send_session_control(ControlAction.STOP, "session emergency-stop")
    mouse = WindowsMouseController(settings.execution)
    released = mouse.release_all()
    output.print_json(
        {
            "emergency_stop": "engaged",
            "mouse_buttons_released": released,
            "pressed_buttons": list(mouse.backend.pressed_buttons()),
        }
    )


def _send_session_control(action: ControlAction, reason: str) -> None:
    settings = _settings()
    database = Database(settings.database_path)
    manager = SessionManager(database, data_dir=settings.data_dir)
    async def _send() -> str | None:
        await database.initialize()
        try:
            active_session = manager.active()
            if active_session is None:
                return None
            manager.request_control(
                action,
                session_id=active_session.session_id,
                reason=reason,
            )
            return active_session.session_id
        finally:
            await database.close()

    session_id = _run(_send())
    if session_id is None:
        output.print_error("SESSION_ERROR", "no active session process was found")
        raise typer.Exit(code=1)
    output.console.print(
        f"[green]{action.value}[/green] requested for session {session_id}"
    )


def _latest_session_record() -> GameSessionRecord:
    settings = _settings()
    database = Database(settings.database_path)
    manager = SessionManager(database, data_dir=settings.data_dir)

    async def _load() -> GameSessionRecord | None:
        await database.initialize()
        try:
            payload = await manager.latest()
            return GameSessionRecord.model_validate(payload) if payload else None
        finally:
            await database.close()

    record = _run(_load())
    if record is None:
        output.print_error("SESSION_ERROR", "no game session has been recorded")
        raise typer.Exit(code=1)
    return record


@config_app.command("validate")
def config_validate() -> None:
    """Validate configuration without connecting to Chrome or Stockfish."""

    try:
        settings = _settings()
    except ChessAIError as exc:
        _fail(exc, code=2)
    if not settings.data_dir.exists():
        output.print_error("CONFIG_WARNING", f"data directory will be created: {settings.data_dir}")
    output.console.print(
        f"[green]Configuration valid.[/green] data_dir={settings.data_dir} "
        f"database={settings.database_path}"
    )


@database_app.command("status")
def database_status(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Show schema, integrity, size, and row counts for the local database."""

    settings = _settings()
    database = Database(settings.database_path)

    async def _status() -> DatabaseStatus:
        await database.initialize()
        try:
            return await database.status()
        finally:
            await database.close()

    status = _run(_status())
    payload = {
        "path": str(status.path),
        "exists": status.exists,
        "size_bytes": status.size_bytes,
        "schema_version": status.schema_version,
        "integrity": status.integrity,
        "ok": status.ok,
        "tables": dict(status.tables),
    }
    if as_json:
        output.print_json(payload)
    else:
        table = Table(title="Database status")
        table.add_column("Field", style="bold cyan")
        table.add_column("Value", overflow="fold")
        for key, value in payload.items():
            table.add_row(key, str(value))
        output.console.print(table)
    if not status.ok:
        raise typer.Exit(code=1)


@database_app.command("verify")
def database_verify() -> None:
    """Run SQLite integrity/foreign-key checks and verify the schema version."""

    settings = _settings()
    database = Database(settings.database_path)

    async def _verify() -> DatabaseStatus:
        await database.initialize()
        try:
            return await database.verify()
        finally:
            await database.close()

    status = _run(_verify())
    output.print_json(
        {
            "path": str(status.path),
            "ok": status.ok,
            "integrity": status.integrity,
            "schema_version": status.schema_version,
            "tables": dict(status.tables),
        }
    )
    if not status.ok:
        raise typer.Exit(code=1)


@database_app.command("backup")
def database_backup(
    output_path: Annotated[
        Path | None,
        typer.Option("--output", help="Backup file path."),
    ] = None,
) -> None:
    """Create an integrity-checked SQLite backup without deleting live data."""

    settings = _settings()
    database = Database(settings.database_path)
    destination = output_path or (
        settings.data_dir
        / "backups"
        / f"chess-ai-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.db"
    )

    async def _backup() -> Path:
        await database.initialize()
        try:
            return await database.backup(destination)
        finally:
            await database.close()

    try:
        path = _run(_backup())
    except ChessAIError as exc:
        _fail(exc, code=1)
    output.console.print(f"[green]Backup written:[/green] {path}")


@app.command("diagnostics")
def diagnostics() -> None:
    """Print a privacy-safe release diagnostic bundle."""

    settings = _settings()
    database = Database(settings.database_path)

    async def _db() -> DatabaseStatus:
        try:
            await database.initialize()
            return await database.status()
        finally:
            await database.close()

    db_status = _run(_db())
    chrome: dict[str, object]
    try:
        chrome_installation = ChromeLocator(
            settings.browser.chrome_executable
        ).discover()
        chrome = {
            "available": True,
            "version_unknown": False,
            "path": str(chrome_installation.path),
        }
    except Exception:
        chrome = {"available": False}
    engine: dict[str, object]
    try:
        engine_installation = EngineLocator(settings.engine).discover()
        engine = {
            "available": True,
            "path": str(engine_installation.path),
            "sha256": engine_installation.sha256,
            "verified_checksum": engine_installation.verified_checksum,
        }
    except Exception:
        engine = {"available": False}
    monitors: list[dict[str, object]] = []
    with suppress(Exception):
        monitors = [item.model_dump() for item in ScreenCapture().list_monitors()]
    emergency = EmergencyStop(settings.emergency_stop_path).status()
    payload = {
        "version": __version__,
        "phase": PHASE,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "data_dir": str(settings.data_dir),
        "logs_dir": str(settings.logs_dir),
        "database": {
            "path": str(db_status.path),
            "ok": db_status.ok,
            "integrity": db_status.integrity,
            "schema_version": db_status.schema_version,
        },
        "monitors": monitors,
        "chrome": chrome,
        "stockfish": engine,
        "execution_mode": settings.execution.mouse_execution_mode,
        "game_mode": settings.game.mode,
        "emergency_stop": {
            "engaged": emergency.engaged,
            "reason": emergency.reason,
        },
    }
    output.print_json(payload)


@app.command("logs")
def logs(
    lines: int = typer.Option(80, "--lines", min=1, max=5000),
) -> None:
    """Show the tail of the structured application log."""

    settings = _settings()
    path = settings.logs_dir / settings.logging.file_name
    if not path.is_file():
        output.print_error("LOGS_ERROR", f"log file does not exist: {path}")
        raise typer.Exit(code=1)
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in content[-max(1, min(lines, 5000)):]:
        output.console.print(line, markup=False, highlight=False)


@app.command("benchmark")
def benchmark(
    cycles: int = typer.Option(100, "--cycles", min=1, max=1000),
    execute: bool = typer.Option(
        False,
        "--execute/--no-execute",
        help="Include real authorized mouse execution in live cycles.",
    ),
    live: bool = typer.Option(
        True,
        "--live/--no-live",
        help="Run the local fixture/Chrome/Stockfish pipeline.",
    ),
    output_path: Annotated[
        Path | None,
        typer.Option("--output", help="JSON output path."),
    ] = None,
) -> None:
    """Run component and real local-fixture benchmarks; save JSON/CSV evidence."""

    settings = _settings()
    if execute and settings.execution.mouse_execution_mode != "enabled":
        output.print_error(
            "EXECUTION_DISABLED",
            "set CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE=enabled for --execute",
        )
        raise typer.Exit(code=2)
    from performance.benchmark_runner import BenchmarkRunner
    from performance.performance_report import print_report, save_csv, save_json

    runner = BenchmarkRunner(
        settings,
        cycles=cycles,
        execute=execute,
        live=live,
    )
    try:
        result = _run(runner.run())
    except ChessAIError as exc:
        _fail(exc, code=1)
    destination = output_path or (
        settings.data_dir
        / "performance"
        / f"benchmark-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    saved = save_json(result, destination)
    save_csv(result, saved.with_suffix(".csv"))
    print_report(result.model_copy(update={"output_path": str(saved)}))
    if live and any("BLOCKED/FAILED" in note for note in result.notes):
        raise typer.Exit(code=1)


@app.command("trainer")
def trainer(
    port: int = typer.Option(8766, "--port", min=1024, max=65535),
    color: str = typer.Option("white", "--color", help="white or black."),
    time_s: float = typer.Option(3.0, "--time", min=0.5, max=30.0),
    open_browser: bool = typer.Option(
        True,
        "--open/--no-open",
        help="Open the training page in the default browser.",
    ),
    lan: bool = typer.Option(
        False,
        "--lan",
        help="Serve on the local Wi-Fi/LAN so a phone can connect (token protected).",
    ),
    lan_token: str = typer.Option(
        "",
        "--lan-token",
        help="Override the LAN access token. Default: stable per-user token.",
    ),
) -> None:
    """Start the local browser training board against Stockfish SUPER STRONG."""

    normalized = color.strip().lower()
    if normalized not in {"white", "black"}:
        output.print_error("TRAINER_ERROR", "--color must be white or black")
        raise typer.Exit(code=2)
    settings = _settings()
    token: str | None = None
    if lan:
        token = lan_token.strip() or _trainer_lan_token(settings)
    server = TrainerServer(
        settings,
        host="0.0.0.0" if lan else "127.0.0.1",
        port=port,
        time_s=time_s,
        player_color=normalized,
        access_token=token,
    )
    try:
        server.start()
    except OSError as exc:
        output.print_error("TRAINER_ERROR", f"cannot bind trainer server: {exc}")
        raise typer.Exit(code=2) from None
    url = server.base_url + "/"
    access_url = f"{url}?token={token}" if token else url
    engine_ok = bool(server.game.state()["engine_available"])
    output.console.print(f"[bold]NEXUS trainer:[/bold] {access_url}")
    if lan:
        output.console.print(
            "[bold]LAN mode:[/bold] this board is reachable from other devices "
            "on the same Wi-Fi."
        )
        for lan_url in lan_urls(server.port, token):
            output.console.print(f"  Phone/tablet: [bold]{lan_url}[/bold]")
        output.console.print(
            "[yellow]Anyone with the token URL can play. Stop with Ctrl+C when "
            "done. If the phone cannot connect, allow chess-ai.exe through "
            "Windows Firewall for private networks.[/yellow]"
        )
    output.console.print(
        f"Player: {normalized.upper()} at the top; bot: "
        f"{'BLACK' if normalized == 'white' else 'WHITE'} at the bottom."
    )
    if not engine_ok:
        output.console.print(
            "[yellow]Stockfish not found; set CHESS_AI_ENGINE__STOCKFISH_PATH "
            "before starting a bot reply.[/yellow]"
        )
    output.console.print("[dim]Press Ctrl+C to stop the local server.[/dim]")
    if open_browser:
        with suppress(Exception):
            webbrowser.open(access_url)
    try:
        server.wait_forever()
    except KeyboardInterrupt:
        output.console.print("\n[yellow]Trainer stopped.[/yellow]")
        raise typer.Exit(code=130) from None
    finally:
        server.stop()


@app.command("doctor")
def doctor() -> None:
    """Run real startup, SQLite, safety, and integration-readiness checks."""
    settings = _settings()
    checks: list[HealthCheck] = [
        HealthCheck(
            "python",
            HealthStatus.PASS
            if sys.version_info >= (3, 12)
            else HealthStatus.FAIL,
            platform.python_version(),
        ),
        HealthCheck(
            "windows",
            HealthStatus.PASS if sys.platform == "win32" else HealthStatus.FAIL,
            platform.platform(),
        ),
        HealthCheck(
            "perception_dependencies",
            HealthStatus.PASS
            if all(
                importlib.util.find_spec(name) is not None
                for name in ("cv2", "mss", "numpy", "PIL")
            )
            else HealthStatus.FAIL,
            "OpenCV, MSS, NumPy, Pillow",
        ),
        HealthCheck(
            "playwright",
            HealthStatus.PASS
            if importlib.util.find_spec("playwright") is not None
            else HealthStatus.WARN,
            "browser automation dependency",
        ),
        HealthCheck(
            "emergency_stop",
            HealthStatus.PASS
            if not EmergencyStop(settings.emergency_stop_path).status().engaged
            else HealthStatus.FAIL,
            "persisted latch clear",
        ),
        HealthCheck(
            "execution_mode",
            HealthStatus.WARN
            if settings.execution.mouse_execution_mode != "enabled"
            else HealthStatus.PASS,
            f"mouse mode: {settings.execution.mouse_execution_mode}",
        ),
    ]
    try:
        ChromeLocator(settings.browser.chrome_executable).discover()
        chrome_check = HealthCheck("chrome_binary", HealthStatus.PASS, "Chrome found")
    except Exception:
        chrome_check = HealthCheck(
            "chrome_binary",
            HealthStatus.WARN,
            "Chrome not found; browser phases unavailable",
        )
    try:
        EngineLocator(settings.engine).discover()
        engine_check = HealthCheck(
            "stockfish_binary",
            HealthStatus.PASS,
            "Stockfish found",
        )
    except Exception:
        engine_check = HealthCheck(
            "stockfish_binary",
            HealthStatus.WARN,
            "Stockfish not found; analysis unavailable",
        )
    checks.extend((chrome_check, engine_check))
    application = create_application(settings)

    async def _run_doctor() -> HealthReport:
        try:
            await application.start()
            return await application.health()
        finally:
            await application.stop()

    try:
        health = _run(_run_doctor())
    except ChessAIError as exc:
        _fail(exc, code=1)

    report = HealthReport(checks=tuple(checks) + health.checks)
    output.print_health(report)
    if not report.ok:
        raise typer.Exit(code=1)


@app.command("stop")
def stop(
    reason: str = typer.Option("cli_stop", "--reason", help="Reason recorded in the latch."),
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Engage the persisted emergency-stop latch. This is a real safety action."""
    settings = _settings()
    emergency = EmergencyStop(settings.emergency_stop_path)
    newly = emergency.engage(reason)
    status = emergency.status()
    if as_json:
        output.print_json(
            {
                "engaged": status.engaged,
                "newly_engaged": newly,
                "reason": status.reason,
                "path": str(status.path),
            }
        )
        return
    output.print_emergency_status(status, "engaged" if newly else "already engaged")


def main() -> None:
    app()
