"""Terminal identity and small visual helpers."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel

from chess_ai.version import APP_NAME, PHASE, PHASE_NAME, PROJECT_TAGLINE, __version__

console = Console()


def show_banner() -> None:
    console.print(
        Panel.fit(
            f"[bold cyan]{APP_NAME}[/bold cyan] [white]{__version__}[/white]\n"
            f"{PROJECT_TAGLINE}\n"
            f"Phase {PHASE} - {PHASE_NAME}",
            border_style="cyan",
        )
    )
