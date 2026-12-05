"""Rich terminal rendering for real-time browser observation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from rich.console import Group, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from chess_ai.browser.dom_observer import DOMObserver
from chess_ai.browser.observer_models import MutationEvent, MutationEventType
from chess_ai.contracts import BrowserOwnership, PageSnapshot


class ObserverRenderer:
    """Render only state supplied by a live CDP connection."""

    def __init__(
        self,
        *,
        ownership: BrowserOwnership,
        endpoint: str,
        tab_id: str,
        page: PageSnapshot,
        observer: DOMObserver,
        seconds_remaining: float | None = None,
    ) -> None:
        self.ownership = ownership
        self.endpoint = endpoint
        self.tab_id = tab_id
        self.page = page
        self.observer = observer
        self.seconds_remaining = seconds_remaining

    def set_page(self, page: PageSnapshot) -> None:
        self.page = page

    def set_remaining(self, seconds: float | None) -> None:
        self.seconds_remaining = seconds

    def render(self) -> RenderableType:
        stats = self.observer.stats
        status = Table.grid(padding=(0, 2))
        status.add_column(style="bold cyan", no_wrap=True)
        status.add_column()
        status.add_row("CONNECTION", "[green]CONNECTED[/green]")
        status.add_row("CHROME", self.ownership.value.upper())
        status.add_row("ENDPOINT", self.endpoint)
        status.add_row("OBSERVER", "[green]ACTIVE[/green]")
        if self.seconds_remaining is not None:
            status.add_row("AUTO STOP", f"{max(0, self.seconds_remaining):.0f}s")

        page_table = Table.grid(padding=(0, 2))
        page_table.add_column(style="bold cyan", no_wrap=True)
        page_table.add_column()
        page_table.add_row("TAB ID", self.tab_id)
        page_table.add_row("TITLE", self.page.title or "(untitled)")
        page_table.add_row("URL", self.page.url)
        page_table.add_row(
            "STATUS",
            (self.page.metadata.ready_state.upper() if self.page.metadata else "UNKNOWN"),
        )
        page_table.add_row("ELEMENTS", str(len(self.page.elements)))

        events = Table(title="DOM observation", expand=True)
        events.add_column("TIME", width=8, no_wrap=True)
        events.add_column("EVENT", width=19, no_wrap=True)
        events.add_column("SELECTOR / FRAME", overflow="fold")
        events.add_column("DETAIL", overflow="fold")
        recent = self.observer.recent_events(14)
        if not recent:
            events.add_row("-", "WAITING", "No mutation event yet", "Observer is running")
        for event in recent:
            events.add_row(
                event.timestamp.astimezone().strftime("%H:%M:%S"),
                _styled_type(event),
                event.selector or event.frame_url or event.element_tag or "-",
                _detail(event),
            )

        stats_table = Table.grid(padding=(0, 2))
        stats_table.add_column(style="bold cyan", no_wrap=True)
        stats_table.add_column()
        stats_table.add_row(
            "EVENTS",
            f"received={stats.received} emitted={stats.emitted} "
            f"duplicates={stats.duplicates} dropped={stats.dropped} errors={stats.errors}",
        )
        stats_table.add_row(
            "QUEUE",
            f"size={stats.queue_size} peak={stats.queue_peak} "
            f"last={_time(stats.last_event_at)}",
        )
        if self.page.canvases:
            canvas = self.page.canvases[0]
            stats_table.add_row(
                "CANVAS",
                f"[yellow]VISUAL_INSPECTION_REQUIRED[/yellow] "
                f"{canvas.width}x{canvas.height} @ {canvas.selector}",
            )

        footer = Text("Press CTRL+C to stop observation. Chrome is left running.", style="dim")
        return Panel(
            Group(status, "", page_table, "", events, "", stats_table, "", footer),
            title="NEXUS CHESS AI - BROWSER MONITOR",
            border_style="cyan",
        )


def _styled_type(event: MutationEvent) -> Text:
    colors = {
        MutationEventType.ELEMENT_ADDED: "green",
        MutationEventType.ELEMENT_REMOVED: "red",
        MutationEventType.ATTRIBUTE_CHANGED: "yellow",
        MutationEventType.TEXT_CHANGED: "magenta",
        MutationEventType.PAGE_NAVIGATED: "cyan",
        MutationEventType.PAGE_CLOSED: "red",
        MutationEventType.OBSERVER_ERROR: "bold red",
        MutationEventType.DOM_CHANGE: "blue",
    }
    return Text(event.event_type.value, style=colors.get(event.event_type, "white"))


def _detail(event: MutationEvent) -> str:
    parts: list[str] = []
    if event.changed_attribute:
        parts.append(f"{event.changed_attribute}: {event.old_value} -> {event.new_value}")
    elif event.short_text_summary:
        parts.append(event.short_text_summary)
    if event.element_tag:
        parts.append(f"<{event.element_tag}>")
    return " | ".join(parts) or "-"


def _time(value: datetime | None) -> str:
    return value.astimezone().strftime("%H:%M:%S") if value else "-"


def stats_payload(observer: DOMObserver) -> dict[str, Any]:
    return observer.stats.to_dict()
