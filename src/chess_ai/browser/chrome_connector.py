"""Chrome/CDP connector boundary.

Phase 1 reports the real configuration and executable availability. It does not
open a CDP socket, choose a tab, or pretend to be connected. The working
connection is Phase 2 work.
"""

from __future__ import annotations

from collections.abc import Sequence

from chess_ai.contracts import BrowserTabInfo, ComponentState, ComponentStatus
from chess_ai.core.config import BrowserSettings
from chess_ai.errors import FeatureNotAvailableError


class ChromeConnector:
    """Honest Phase 1 status provider for the future CDP connector."""

    def __init__(self, settings: BrowserSettings) -> None:
        self._settings = settings

    async def status(self) -> ComponentStatus:
        executable = self._settings.chrome_executable
        details = {
            "endpoint": self._settings.cdp_endpoint,
            "user_data_dir": str(self._settings.user_data_dir),
            "observation_mode": self._settings.observation_mode,
        }
        if executable is None:
            return ComponentStatus(
                component="chrome-cdp",
                state=ComponentState.NOT_CONFIGURED,
                phase=2,
                detail=(
                    "NOT_CONFIGURED: Chrome executable path is not configured. "
                    "CDP connection is not implemented in Phase 1."
                ),
                details=details,
            )
        if not executable.is_file():
            return ComponentStatus(
                component="chrome-cdp",
                state=ComponentState.NOT_CONFIGURED,
                phase=2,
                detail="NOT_CONFIGURED: configured Chrome executable does not exist.",
                details={**details, "chrome_executable": str(executable)},
            )
        return ComponentStatus(
            component="chrome-cdp",
            state=ComponentState.NOT_IMPLEMENTED,
            phase=2,
            detail=(
                "NOT_IMPLEMENTED: Chrome executable found, but CDP attach is not "
                "implemented in Phase 1. No browser was launched or connected."
            ),
            details={**details, "chrome_executable": str(executable)},
        )

    async def connect(self) -> None:
        raise FeatureNotAvailableError(
            "Chrome CDP connection is not implemented until Phase 2"
        )

    async def disconnect(self) -> None:
        # Nothing was connected in Phase 1.
        return None

    async def list_tabs(self) -> Sequence[BrowserTabInfo]:
        raise FeatureNotAvailableError("tab discovery is not implemented until Phase 2")

    async def select_tab(self, tab_id: str) -> BrowserTabInfo:
        raise FeatureNotAvailableError(
            "tab selection is not implemented until Phase 2",
            details={"tab_id": tab_id},
        )
