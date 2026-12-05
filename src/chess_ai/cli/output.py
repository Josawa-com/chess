"""Console presentation helpers."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.table import Table

from chess_ai.contracts import ComponentStatus
from chess_ai.core.orchestrator import HealthReport, HealthStatus
from chess_ai.safety.emergency_stop import EmergencyStopStatus

console = Console()


def print_json(payload: Any) -> None:
    console.print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def print_component_status(title: str, status: ComponentStatus) -> None:
    table = Table(title=title, show_header=False, box=None, pad_edge=False)
    table.add_column("field", style="bold cyan", no_wrap=True)
    table.add_column("value")
    table.add_row("State", _state_style(status.state.value.upper()))
    table.add_row("Phase", f"{status.phase}")
    table.add_row("Detail", status.detail)
    for key, value in status.details.items():
        table.add_row(key.replace("_", " ").title(), value)
    console.print(table)


def print_health(report: HealthReport) -> None:
    table = Table(title="Health checks")
    table.add_column("Check", style="bold")
    table.add_column("Status", no_wrap=True)
    table.add_column("Detail")
    for check in report.checks:
        style = {
            HealthStatus.PASS: "green",
            HealthStatus.WARN: "yellow",
            HealthStatus.FAIL: "red",
        }[check.status]
        table.add_row(check.name, f"[{style}]{check.status.value}[/{style}]", check.detail)
    console.print(table)
    verdict = "PASS" if report.ok else "FAIL"
    style = "green" if report.ok else "red"
    console.print(
        f"[{style}]RESULT: {verdict}[/{style}]  "
        f"fail={report.fail_count} warn={report.warn_count}"
    )


def print_emergency_status(status: EmergencyStopStatus, action: str) -> None:
    table = Table(title="Emergency stop", show_header=False, box=None, pad_edge=False)
    table.add_column("field", style="bold cyan", no_wrap=True)
    table.add_column("value")
    table.add_row("Action", action)
    table.add_row("Engaged", "yes" if status.engaged else "no")
    table.add_row("Reason", status.reason or "-")
    table.add_row("Latch", str(status.path) if status.path else "-")
    console.print(table)


def print_error(title: str, message: str) -> None:
    console.print(f"[bold red]{title}:[/bold red] {message}")


def _state_style(value: str) -> str:
    if value == "AVAILABLE":
        return f"[green]{value}[/green]"
    if value == "ERROR":
        return f"[red]{value}[/red]"
    return f"[yellow]{value}[/yellow]"
