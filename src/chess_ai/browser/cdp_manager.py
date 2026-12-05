"""Chrome DevTools Protocol connection management through Playwright."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from chess_ai.browser.browser_models import BrowserTab
from chess_ai.browser.privacy import normalize_cdp_endpoint, validate_tab_id
from chess_ai.core.config import BrowserSettings
from chess_ai.core.logging import get_logger
from chess_ai.errors import BrowserConnectionError, BrowserNotRunningError

log = get_logger("browser.cdp")


@dataclass(frozen=True, slots=True)
class CDPProbeResult:
    reachable: bool
    endpoint: str
    browser_version: str | None = None
    websocket_url: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PageBinding:
    tab_id: str
    page: Any


class CDPManager:
    """Own one Playwright CDP session at a time.

    Playwright is imported lazily so the Phase 1 CLI remains usable when the
    optional `browser` dependency group has not been installed.
    """

    def __init__(self, settings: BrowserSettings) -> None:
        self._settings = settings
        self._endpoint = normalize_cdp_endpoint(settings.cdp_endpoint)
        self._playwright: Any = None
        self._browser: Any = None
        self._chrome_version: str | None = None
        self._crashed = False

    @property
    def endpoint(self) -> str:
        return self._endpoint

    @property
    def connected(self) -> bool:
        return bool(self._browser is not None and self._browser.is_connected())

    @property
    def chrome_version(self) -> str | None:
        return self._chrome_version

    @property
    def crashed(self) -> bool:
        return self._crashed

    async def probe(self) -> CDPProbeResult:
        try:
            return await asyncio.to_thread(
                self._probe_sync,
                self._endpoint,
                self._settings.request_timeout_seconds,
            )
        except Exception as exc:
            return CDPProbeResult(
                reachable=False,
                endpoint=self._endpoint,
                error=str(exc),
            )

    @staticmethod
    def _probe_sync(endpoint: str, timeout: float) -> CDPProbeResult:
        url = endpoint.rstrip("/") + "/json/version"
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            return CDPProbeResult(reachable=False, endpoint=endpoint, error=str(exc))
        if not isinstance(payload, dict):
            return CDPProbeResult(
                reachable=False,
                endpoint=endpoint,
                error="CDP version response is not an object",
            )
        websocket = payload.get("webSocketDebuggerUrl")
        if not isinstance(websocket, str) or not websocket.startswith("ws://"):
            return CDPProbeResult(
                reachable=False,
                endpoint=endpoint,
                error="CDP did not expose a ws:// debugger URL",
            )
        return CDPProbeResult(
            reachable=True,
            endpoint=endpoint,
            browser_version=str(payload.get("Browser") or "") or None,
            websocket_url=websocket,
        )

    async def connect(self) -> None:
        if self.connected:
            return
        probe = await self.probe()
        if not probe.reachable:
            raise BrowserNotRunningError(
                "no Chrome CDP endpoint is reachable; run 'chess-ai browser launch' "
                "or start Chrome with remote debugging",
                details={
                    "endpoint": self._endpoint,
                    "error": probe.error or "unknown",
                },
            )
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise BrowserConnectionError(
                "Playwright is not installed; run 'uv sync --group browser'"
            ) from exc

        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.connect_over_cdp(
                self._endpoint,
                timeout=int(self._settings.connection_timeout_seconds * 1000),
            )
            self._chrome_version = probe.browser_version
            self._crashed = False
            self._browser.on("disconnected", self._on_disconnected)
            log.info(
                "CDP connected",
                extra={
                    "event": "browser.cdp_connected",
                    "data": {"endpoint": self._endpoint, "chrome": self._chrome_version},
                },
            )
        except Exception as exc:
            await self._shutdown_playwright()
            raise BrowserConnectionError(
                "Playwright could not attach to the Chrome CDP endpoint",
                details={"endpoint": self._endpoint, "error": str(exc)},
            ) from exc

    def _on_disconnected(self, _browser: Any = None) -> None:
        self._crashed = True
        log.warning("CDP connection disconnected", extra={"event": "browser.cdp_disconnected"})

    async def disconnect(self) -> None:
        browser = self._browser
        self._browser = None
        if browser is not None:
            try:
                # Closing a connect_over_cdp Browser disconnects Playwright; it
                # does not terminate the external Chrome process.
                await browser.close()
            except Exception:
                log.debug("CDP browser close failed", exc_info=True)
        await self._shutdown_playwright()
        log.info("CDP disconnected", extra={"event": "browser.cdp_disconnected"})

    async def _shutdown_playwright(self) -> None:
        playwright = self._playwright
        self._playwright = None
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:
                log.debug("Playwright stop failed", exc_info=True)

    async def reconnect(self) -> None:
        await self.disconnect()
        await self.connect()

    async def health_check(self) -> bool:
        if not self.connected:
            return False
        probe = await self.probe()
        return probe.reachable

    async def pages(self) -> list[Any]:
        if not self.connected:
            raise BrowserNotRunningError(
                "Playwright is not connected to Chrome",
                details={"endpoint": self._endpoint},
            )
        pages: list[Any] = []
        for context in self._browser.contexts:
            pages.extend(context.pages)
        return pages

    async def page_bindings(self) -> list[PageBinding]:
        bindings: list[PageBinding] = []
        for page in await self.pages():
            if page.is_closed():
                continue
            try:
                target_id = await self.target_id_for_page(page)
            except Exception:
                log.debug("target id lookup failed for a page", exc_info=True)
                continue
            bindings.append(PageBinding(tab_id=target_id, page=page))
        return bindings

    async def get_page(self, tab_id: str) -> Any:
        target = validate_tab_id(tab_id)
        for binding in await self.page_bindings():
            if binding.tab_id == target:
                return binding.page
        raise BrowserNotRunningError(
            "tab is no longer available",
            details={"tab_id": target},
        )

    async def first_page(self) -> tuple[str, Any]:
        bindings = await self.page_bindings()
        if not bindings:
            raise BrowserNotRunningError("Chrome has no open pages")
        return bindings[0].tab_id, bindings[0].page

    @staticmethod
    async def target_id_for_page(page: Any) -> str:
        context = page.context
        session = await context.new_cdp_session(page)
        try:
            info = await session.send("Target.getTargetInfo")
        finally:
            await session.detach()
        target_id = str(info["targetInfo"]["targetId"])
        return validate_tab_id(target_id)

    async def tabs(self, *, selected_tab_id: str | None = None) -> list[BrowserTab]:
        tabs: list[BrowserTab] = []
        for binding in await self.page_bindings():
            page = binding.page
            title = ""
            ready_state = "unknown"
            try:
                title = await asyncio.wait_for(page.title(), timeout=2.0)
            except Exception:
                title = ""
            try:
                ready_state = str(
                    await asyncio.wait_for(page.evaluate("() => document.readyState"), timeout=2.0)
                )
            except Exception:
                ready_state = "unknown"
            tabs.append(
                BrowserTab(
                    tab_id=binding.tab_id,
                    url=page.url,
                    title=title,
                    is_selected=binding.tab_id == selected_tab_id,
                    is_closed=page.is_closed(),
                    is_loading=ready_state == "loading" if ready_state != "unknown" else None,
                )
            )
        return tabs

    async def wait_until_ready(self, timeout_s: float) -> CDPProbeResult:
        deadline = asyncio.get_running_loop().time() + timeout_s
        last = await self.probe()
        while not last.reachable and asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.2)
            last = await self.probe()
        return last
