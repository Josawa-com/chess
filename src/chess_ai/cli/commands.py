"""Typer command surface for NEXUS CHESS AI."""

from __future__ import annotations

import asyncio
import json
import platform
import sys
import time
from collections.abc import Coroutine
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from typing import Any, NoReturn

import typer
from rich.live import Live
from rich.table import Table

from chess_ai.bootstrap import create_application, create_browser_connector
from chess_ai.browser.observer_output import ObserverRenderer, stats_payload
from chess_ai.cli import output
from chess_ai.cli.terminal_ui import show_banner
from chess_ai.contracts import ComponentStatus
from chess_ai.core.config import Settings, load_settings
from chess_ai.core.orchestrator import HealthCheck, HealthReport, HealthStatus
from chess_ai.errors import ChessAIError
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.version import APP_NAME, PHASE, PROJECT_TAGLINE, __version__

app = typer.Typer(
    name="chess-ai",
    help=(
        f"{APP_NAME}: {PROJECT_TAGLINE}. "
        "Phase 2 adds real Chrome/CDP observation; chess analysis and input remain out of scope."
    ),
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect validated configuration.", no_args_is_help=True)
browser_app = typer.Typer(help="Manage Chrome/CDP and observe DOM changes.", no_args_is_help=True)
engine_app = typer.Typer(help="Inspect local Stockfish integration state.", no_args_is_help=True)
app.add_typer(config_app, name="config")
app.add_typer(browser_app, name="browser")
app.add_typer(engine_app, name="engine")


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


def _fail(exc: ChessAIError, *, code: int = 1) -> NoReturn:
    output.print_error(exc.code.upper(), exc.message)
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
        "\n[dim]Phase 2 observes Chrome read-only over CDP. Stockfish and mouse "
        "execution are not implemented.[/dim]"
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
    """Report real Stockfish configuration and availability, without starting it."""
    settings = _settings()
    application = create_application(settings)
    status = _run(application.components.engine.status())
    if as_json:
        output.print_json(_status_payload(status))
        return
    output.print_component_status("Stockfish", status)
    output.console.print("\n[dim]No engine process was started by this command.[/dim]")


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
        )
    ]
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
