"""Typer command surface for NEXUS CHESS AI."""

from __future__ import annotations

import asyncio
import json
import platform
import sys
from collections.abc import Coroutine
from dataclasses import asdict
from pathlib import Path
from typing import Any, NoReturn

import typer
from rich.table import Table

from chess_ai.bootstrap import create_application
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
        "Phase 1 exposes foundation, diagnostics, configuration, and safety commands only."
    ),
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect validated configuration.", no_args_is_help=True)
browser_app = typer.Typer(help="Inspect Chrome/CDP integration state.", no_args_is_help=True)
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
        "\n[dim]Phase 1 does not launch Chrome, connect over CDP, run Stockfish, "
        "or control the mouse.[/dim]"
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


@browser_app.command("status")
def browser_status(
    as_json: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Report real Chrome/CDP configuration and availability, without connecting."""
    settings = _settings()
    application = create_application(settings)
    status = _run(application.components.browser.status())
    if as_json:
        output.print_json(_status_payload(status))
        return
    output.print_component_status("Chrome / CDP", status)
    output.console.print(
        "\n[dim]No browser was launched, attached, or inspected by this command.[/dim]"
    )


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
