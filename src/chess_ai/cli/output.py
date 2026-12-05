"""Console presentation helpers."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.table import Table

from chess_ai.browser.browser_models import (
    BrowserLaunchOutcome,
    BrowserStatusView,
    BrowserStopOutcome,
)
from chess_ai.contracts import BrowserTab, ComponentStatus, PageSnapshot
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


def print_browser_status(view: BrowserStatusView) -> None:
    table = Table(title="Chrome / CDP")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Ownership", view.ownership.value.upper())
    table.add_row("CDP endpoint", view.endpoint)
    table.add_row("CDP reachable", "yes" if view.cdp_reachable else "no")
    table.add_row("Chrome running", "yes" if view.running else "no")
    table.add_row("Chrome version", view.chrome_version or "-")
    table.add_row("PID", str(view.pid) if view.pid else "-")
    table.add_row("User data dir", view.user_data_dir)
    table.add_row("Selected tab", view.selected_tab_id or "-")
    table.add_row("Detail", view.detail)
    for warning in view.warnings:
        table.add_row("Warning", warning)
    console.print(table)


def print_launch_outcome(outcome: BrowserLaunchOutcome) -> None:
    table = Table(title="Managed Chrome launch")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Result", "[green]LAUNCHED[/green]")
    table.add_row("Ownership", outcome.state.owner.value.upper())
    table.add_row("PID", str(outcome.state.pid) if outcome.state.pid else "-")
    table.add_row("Endpoint", outcome.state.endpoint)
    table.add_row("Chrome version", outcome.chrome_version or "-")
    table.add_row("Profile", outcome.state.user_data_dir)
    table.add_row("Tabs", str(len(outcome.tabs)))
    table.add_row("Selected tab", outcome.state.selected_tab_id or "-")
    console.print(table)


def print_tabs(tabs: list[BrowserTab]) -> None:
    table = Table(title="Chrome tabs")
    table.add_column("TAB ID", style="bold")
    table.add_column("URL", overflow="fold")
    table.add_column("TITLE", overflow="fold")
    table.add_column("LOADING", no_wrap=True)
    table.add_column("SELECTED", no_wrap=True)
    for tab in tabs:
        table.add_row(
            tab.tab_id,
            tab.url,
            tab.title,
            "-" if tab.is_loading is None else ("yes" if tab.is_loading else "no"),
            "yes" if tab.is_selected else "",
        )
    console.print(table)


def print_page_inspection(snapshot: PageSnapshot) -> None:
    meta = snapshot.metadata
    if meta is not None:
        info = Table(title="Page information", show_header=False)
        info.add_column("Field", style="bold cyan", no_wrap=True)
        info.add_column("Value", overflow="fold")
        info.add_row("Tab ID", snapshot.tab_id)
        info.add_row("Title", snapshot.title or "(untitled)")
        info.add_row("URL", snapshot.url)
        info.add_row("Ready state", meta.ready_state)
        info.add_row("Viewport", f"{meta.viewport_width}x{meta.viewport_height}")
        info.add_row("Document", f"{meta.document_width}x{meta.document_height}")
        info.add_row("Elements", str(meta.element_count))
        console.print(info)

    structure = snapshot.structure
    if structure is not None:
        table = Table(title="DOM structure")
        table.add_column("Metric", style="bold")
        table.add_column("Count", justify="right")
        values = {
            "elements": structure.total_elements,
            "interactive": structure.interactive_elements,
            "iframes": structure.iframes,
            "canvases": structure.canvases,
            "svgs": structure.svgs,
            "buttons": structure.buttons,
            "links": structure.links,
            "headings": structure.headings,
            "images": structure.images,
            "inputs": structure.inputs,
            "tables": structure.tables,
            "dialogs": structure.dialogs,
            "main landmarks": structure.main_landmarks,
            "navigation landmarks": structure.navigation_landmarks,
        }
        for name, count in values.items():
            table.add_row(name, str(count))
        console.print(table)

    elements = Table(title=f"UI elements (showing {min(len(snapshot.elements), 20)})")
    elements.add_column("TAG", no_wrap=True)
    elements.add_column("TYPE", no_wrap=True)
    elements.add_column("ROLE", no_wrap=True)
    elements.add_column("NAME", overflow="fold")
    elements.add_column("SELECTOR", overflow="fold")
    elements.add_column("VISIBLE", no_wrap=True)
    for element in snapshot.elements[:20]:
        elements.add_row(
            element.tag,
            element.input_type or "-",
            element.role,
            element.accessible_name or element.text,
            element.selector,
            "yes" if element.visible else "no",
        )
    console.print(elements)

    if snapshot.canvases:
        console.print(
            "[bold yellow]VISUAL_INSPECTION_REQUIRED:[/bold yellow] "
            "canvas contents cannot be read through the DOM. "
            f"{len(snapshot.canvases)} canvas element(s) found."
        )
    if snapshot.truncated:
        console.print("[yellow]Inspection output was truncated by the element limit.[/yellow]")
    console.print(f"Warnings: {', '.join(snapshot.warnings) or '-'}")


def print_stop_outcome(outcome: BrowserStopOutcome) -> None:
    table = Table(title="Browser stop")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Ownership", outcome.ownership.value.upper())
    table.add_row("Stopped", "yes" if outcome.stopped else "no")
    table.add_row("PID", str(outcome.pid) if outcome.pid else "-")
    table.add_row("Reason", outcome.reason)
    console.print(table)


def print_observer_stats(stats: dict[str, Any], *, title: str = "Observer statistics") -> None:
    table = Table(title=title)
    table.add_column("Metric", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    for key in (
        "running",
        "stop_requested",
        "pid",
        "tab_id",
        "started_at",
        "updated_at",
        "received",
        "emitted",
        "duplicates",
        "dropped",
        "errors",
        "queue_size",
        "queue_peak",
        "last_event_at",
    ):
        if key in stats:
            table.add_row(key, str(stats[key]))
    by_type = stats.get("by_type")
    if isinstance(by_type, dict):
        table.add_row("by_type", ", ".join(f"{name}={count}" for name, count in by_type.items()))
    console.print(table)


def _state_style(value: str) -> str:
    if value == "AVAILABLE":
        return f"[green]{value}[/green]"
    if value == "ERROR":
        return f"[red]{value}[/red]"
    return f"[yellow]{value}[/yellow]"
