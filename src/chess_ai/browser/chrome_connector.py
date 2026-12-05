"""Chrome/CDP service used by the CLI and application health checks."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from chess_ai.browser.browser_models import (
    BrowserLaunchOutcome,
    BrowserOwnership,
    BrowserRuntimeState,
    BrowserStatusView,
    BrowserStopOutcome,
    BrowserTab,
    ChromeInstallation,
)
from chess_ai.browser.browser_process import BrowserProcessManager, ChromeLocator
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.browser.cdp_manager import CDPManager
from chess_ai.browser.dom_observer import DOMObserver, EventCallback
from chess_ai.browser.observer_control import ObserverControl
from chess_ai.browser.page_inspector import PageInspector
from chess_ai.browser.tab_manager import TabManager
from chess_ai.contracts import ComponentState, ComponentStatus, PageSnapshot
from chess_ai.core.config import BrowserSettings
from chess_ai.core.logging import get_logger
from chess_ai.errors import ChromeNotFoundError

log = get_logger("browser.connector")


class ChromeConnector:
    """Connect to managed or attached Chrome over loopback-only CDP."""

    def __init__(
        self,
        settings: BrowserSettings,
        *,
        state_dir: Path,
        registry: BrowserRegistry | None = None,
        cdp: CDPManager | None = None,
        process_manager: BrowserProcessManager | None = None,
        tab_manager: TabManager | None = None,
        inspector: PageInspector | None = None,
        observer_control: ObserverControl | None = None,
    ) -> None:
        self._settings = settings
        self._state_dir = state_dir
        self._registry = registry or BrowserRegistry(state_dir / "browser-state.json")
        self._cdp = cdp or CDPManager(settings)
        self._processes = process_manager or BrowserProcessManager(
            settings, self._registry, cdp=self._cdp
        )
        self._tabs = tab_manager or TabManager(self._cdp, self._registry)
        self._inspector = inspector or PageInspector(self._tabs, settings)
        self._observer_control = observer_control or ObserverControl(
            state_dir / "observer-state.json"
        )

    @property
    def registry(self) -> BrowserRegistry:
        return self._registry

    @property
    def cdp(self) -> CDPManager:
        return self._cdp

    @property
    def observer_control(self) -> ObserverControl:
        return self._observer_control

    @property
    def connected(self) -> bool:
        return self._cdp.connected

    @property
    def ownership(self) -> BrowserOwnership:
        state = self._registry.load()
        return state.owner if state else BrowserOwnership.NONE

    async def status(self) -> ComponentStatus:
        view = await self.status_view()
        details = {
            "ownership": view.ownership.value,
            "endpoint": view.endpoint,
            "user_data_dir": view.user_data_dir,
            "running": str(view.running).lower(),
            "cdp_reachable": str(view.cdp_reachable).lower(),
            "pid": str(view.pid or ""),
            "chrome_version": view.chrome_version or "",
            "selected_tab_id": view.selected_tab_id or "",
        }
        if view.cdp_reachable:
            return ComponentStatus(
                component="chrome-cdp",
                state=ComponentState.AVAILABLE,
                phase=2,
                detail=view.detail,
                details=details,
            )
        installation = _try_discover(ChromeLocator(self._settings.chrome_executable))
        if installation is None:
            return ComponentStatus(
                component="chrome-cdp",
                state=ComponentState.NOT_CONFIGURED,
                phase=2,
                detail="NOT_CONFIGURED: Chrome was not found and no CDP endpoint is reachable.",
                details=details,
            )
        return ComponentStatus(
            component="chrome-cdp",
            state=ComponentState.NOT_RUNNING,
            phase=2,
            detail=view.detail,
            details={**details, "chrome_executable": str(installation.path)},
        )

    async def status_view(self) -> BrowserStatusView:
        state = self._registry.load()
        process_alive = False
        if state is not None and state.owner is BrowserOwnership.MANAGED:
            process_alive = self._processes.is_owned_alive(state)
            if not process_alive:
                log.warning(
                    "managed Chrome registry is stale; clearing",
                    extra={"event": "browser.registry_stale", "data": {"pid": state.pid}},
                )
                self._registry.clear()
                state = None

        probe = await self._cdp.probe()
        if not probe.reachable and state is not None and state.owner is BrowserOwnership.ATTACHED:
            self._registry.clear()
            state = None
        if probe.reachable:
            ownership = (
                BrowserOwnership.MANAGED
                if state is not None and state.owner is BrowserOwnership.MANAGED
                else BrowserOwnership.ATTACHED
            )
            return BrowserStatusView(
                ownership=ownership,
                running=True,
                cdp_reachable=True,
                endpoint=probe.endpoint,
                user_data_dir=state.user_data_dir
                if state
                else str(self._settings.user_data_dir or ""),
                chrome_version=probe.browser_version,
                pid=state.pid if state else None,
                selected_tab_id=state.selected_tab_id if state else None,
                detail=(
                    "CDP endpoint is reachable. Playwright connects on demand and "
                    "disconnect leaves Chrome running."
                ),
            )

        if state is not None and process_alive:
            return BrowserStatusView(
                ownership=BrowserOwnership.MANAGED,
                running=True,
                cdp_reachable=False,
                endpoint=self._settings.cdp_endpoint,
                user_data_dir=state.user_data_dir,
                pid=state.pid,
                selected_tab_id=state.selected_tab_id,
                detail=(
                    "managed Chrome process is alive but its CDP endpoint did not respond; "
                    "run 'chess-ai browser stop' before launching again"
                ),
            )

        installation = _try_discover(ChromeLocator(self._settings.chrome_executable))
        return BrowserStatusView(
            ownership=state.owner if state else BrowserOwnership.NONE,
            running=False,
            cdp_reachable=False,
            endpoint=self._settings.cdp_endpoint,
            user_data_dir=str(self._settings.user_data_dir or ""),
            chrome_version=None,
            pid=state.pid if state else None,
            selected_tab_id=state.selected_tab_id if state else None,
            detail=(
                f"Chrome is installed at {installation.path} but the managed instance is not "
                "running. Run 'chess-ai browser launch'."
                if installation
                else "Chrome is not installed and no CDP endpoint is reachable."
            ),
        )

    async def ensure_managed_session_state(self) -> BrowserRuntimeState | None:
        """Record an attached browser so tab selection can persist."""
        state = self._registry.load()
        if (
            state is not None
            and state.owner is BrowserOwnership.MANAGED
            and not self._processes.is_owned_alive(state)
        ):
            self._registry.clear()
            state = None
        if state is not None:
            return state
        probe = await self._cdp.probe()
        if not probe.reachable:
            return None
        attached = BrowserRuntimeState(
            owner=BrowserOwnership.ATTACHED,
            endpoint=probe.endpoint,
            user_data_dir="external-profile-unknown",
            executable="",
            chrome_version=probe.browser_version,
        )
        self._registry.save(attached)
        return attached

    async def connect(self) -> None:
        await self.ensure_managed_session_state()
        await self._cdp.connect()
        self._registry.mark_connected()

    async def reconnect(self) -> None:
        await self._cdp.disconnect()
        await self.connect()

    async def disconnect(self) -> None:
        await self._cdp.disconnect()
        self._registry.mark_disconnected()

    async def launch(self) -> BrowserLaunchOutcome:
        try:
            outcome = await self._processes.launch()
            await self.connect()
            tabs = await self.list_tabs()
            state = self._registry.load()
            if tabs and state and not state.selected_tab_id:
                self._registry.set_selected_tab(tabs[0].tab_id)
            await self.disconnect()
            return BrowserLaunchOutcome(
                state=self._registry.load() or outcome.state,
                chrome_version=outcome.chrome_version,
                tabs=tuple(tabs),
            )
        except BaseException:
            # Never leave a partially launched owned browser behind, including
            # when the operator interrupts the launch command.
            try:
                await self._processes.stop_owned()
            except Exception:
                log.exception("cleanup after launch failure also failed")
            raise

    async def stop(self) -> BrowserStopOutcome:
        await self._cdp.disconnect()
        state = self._registry.load()
        if state is None:
            probe = await self._cdp.probe()
            if probe.reachable:
                return BrowserStopOutcome(
                    stopped=False,
                    ownership=BrowserOwnership.ATTACHED,
                    reason=(
                        "CDP endpoint is reachable but no managed ownership is recorded; "
                        "attached Chrome was not stopped"
                    ),
                )
        return await self._processes.stop_owned()

    async def list_tabs(self) -> Sequence[BrowserTab]:
        await self.connect_if_needed()
        return await self._tabs.list_tabs()

    async def select_tab(self, tab_id: str) -> BrowserTab:
        await self.connect_if_needed()
        return await self._tabs.select_tab(tab_id)

    async def inspect(self, tab_id: str | None = None) -> PageSnapshot:
        await self.connect_if_needed()
        return await self._inspector.inspect(tab_id)

    async def create_observer(
        self,
        *,
        tab_id: str | None = None,
        on_event: EventCallback | None = None,
    ) -> tuple[DOMObserver, PageSnapshot, str]:
        await self.connect_if_needed()
        resolved_tab, page = await self._tabs.selected_page(tab_id)
        snapshot = await self._inspector.inspect_page(resolved_tab, page)
        observer = DOMObserver(
            page,
            tab_id=resolved_tab,
            settings=self._settings.observer,
            on_event=on_event,
        )
        return observer, snapshot, resolved_tab

    async def connect_if_needed(self) -> None:
        if not self._cdp.connected:
            await self.connect()

    async def open_page(self, tab_id: str | None = None) -> tuple[str, Any]:
        await self.connect_if_needed()
        return await self._tabs.selected_page(tab_id)

    def discover(self) -> ChromeInstallation:
        return self._processes.discover_installation()


def _try_discover(locator: ChromeLocator) -> ChromeInstallation | None:
    try:
        return locator.discover()
    except ChromeNotFoundError:
        return None
