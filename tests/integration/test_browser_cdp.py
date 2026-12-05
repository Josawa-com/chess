"""Real managed Chrome, CDP, DOM inspection, and MutationObserver integration."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from chess_ai.bootstrap import create_browser_connector
from chess_ai.browser.browser_models import BrowserOwnership
from chess_ai.browser.browser_process import WindowsProcessInspector
from chess_ai.browser.observer_models import MutationEvent, MutationEventType
from chess_ai.errors import InvalidTabError
from tests.browser_support import (
    LocalFixtureServer,
    chrome_available,
    make_settings,
)

pytestmark = [pytest.mark.integration, pytest.mark.browser, pytest.mark.live_chrome]


def test_real_chrome_is_available() -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    assert chrome_available()


async def _wait_until(predicate, timeout_s: float = 5.0) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.05)
    return predicate()


async def test_managed_chrome_cdp_inspection_and_mutation_observer(
    tmp_path: Path,
) -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")
    settings = make_settings(tmp_path)
    connector = create_browser_connector(settings)
    events: list[MutationEvent] = []
    observer = None
    try:
        with LocalFixtureServer() as server:
            launch = await connector.launch()
            assert launch.chrome_version is not None
            assert "Chrome/" in launch.chrome_version
            assert launch.state.owner is BrowserOwnership.MANAGED
            assert launch.state.pid is not None
            assert launch.tabs

            # `launch` disconnects Playwright but leaves owned Chrome running.
            await connector.connect()
            assert connector.cdp.connected is True
            assert await connector.cdp.health_check() is True

            tabs = list(await connector.list_tabs())
            assert tabs
            selected = await connector.select_tab(tabs[0].tab_id)
            assert selected.is_selected is True

            tab_id, page = await connector.open_page()
            await page.goto(
                server.base_url + "/index.html?token=secret",
                wait_until="domcontentloaded",
            )
            snapshot = await connector.inspect(tab_id)
            assert snapshot.title == "NEXUS Local Chess Test"
            assert snapshot.metadata is not None
            assert snapshot.metadata.iframe_count >= 1
            assert snapshot.metadata.canvas_count >= 1
            assert snapshot.metadata.element_count > 50
            assert snapshot.structure is not None
            assert snapshot.structure.visual_inspection_required is True
            assert snapshot.canvases
            assert "VISUAL_INSPECTION_REQUIRED" in snapshot.warnings
            assert snapshot.url.endswith("?token=%5Bredacted%5D")

            blob = json.dumps(asdict(snapshot), default=str)
            assert "super-secret-password" not in blob
            assert "secret-local-storage-token" not in blob
            assert "secret-cookie-value" not in blob
            assert "Never read me" not in blob

            observer, observed_snapshot, observed_tab = await connector.create_observer(
                on_event=events.append
            )
            assert observed_tab == tab_id
            assert observed_snapshot.canvases
            await observer.start()
            await asyncio.sleep(0.25)

            await page.evaluate("() => window.nexusFixture.addPiece('d4','wK')")
            await asyncio.sleep(0.25)
            await page.evaluate("() => window.nexusFixture.mutatePiece('e2','bQ')")
            await asyncio.sleep(0.25)
            await page.evaluate("() => window.nexusFixture.removePiece('a1')")
            await asyncio.sleep(0.25)
            await page.evaluate("() => window.nexusFixture.changeText()")
            await asyncio.sleep(0.25)
            await page.evaluate("() => window.nexusFixture.shadowMutate()")
            await asyncio.sleep(0.25)

            iframe = next((frame for frame in page.frames if "iframe.html" in frame.url), None)
            assert iframe is not None
            await iframe.evaluate("() => window.iframeMutate()")
            await asyncio.sleep(0.3)

            event_types = {event.event_type for event in events}
            assert MutationEventType.ELEMENT_ADDED in event_types
            assert MutationEventType.ELEMENT_REMOVED in event_types
            assert MutationEventType.ATTRIBUTE_CHANGED in event_types
            assert MutationEventType.TEXT_CHANGED in event_types
            assert any(event.changed_attribute == "data-piece" for event in events)
            assert any("status" in event.selector for event in events)
            assert any("shadow-button" in event.selector for event in events)

            await page.goto(server.base_url + "/nav.html", wait_until="domcontentloaded")
            assert await _wait_until(
                lambda: any(
                    event.event_type is MutationEventType.PAGE_NAVIGATED for event in events
                )
            )

            await page.close()
            assert await _wait_until(lambda: not observer.running)
            assert any(event.event_type is MutationEventType.PAGE_CLOSED for event in events)

            stats = observer.stats.to_dict()
            assert stats["emitted"] >= stats["received"] - stats["duplicates"]
            assert stats["dropped"] == 0
            assert metrics(observer) > 0

            await connector.disconnect()
            assert connector.cdp.connected is False
            probe = await connector.cdp.probe()
            assert probe.reachable is True  # disconnect must not kill Chrome

            pid = launch.state.pid
            identity = launch.state.process_creation_time
            executable = launch.state.executable
            stopped = await connector.stop()
            assert stopped.stopped is True
            assert stopped.ownership is BrowserOwnership.MANAGED
            assert stopped.pid == pid
            assert WindowsProcessInspector().is_alive(pid, identity, executable) is False
            assert (await connector.cdp.probe()).reachable is False
            assert connector.registry.load() is None
    finally:
        if observer is not None and observer.running:
            await observer.stop()
        await connector.stop()


def metrics(observer) -> int:
    return observer.stats.emitted


async def test_tab_selection_rejects_stale_ids(tmp_path: Path) -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")
    settings = make_settings(tmp_path)
    connector = create_browser_connector(settings)
    try:
        await connector.launch()
        await connector.connect()
        with pytest.raises(InvalidTabError):
            await connector.select_tab("DEADBEEFDEADBEEF")
        await connector.disconnect()
    finally:
        await connector.stop()


async def test_attached_browser_is_never_stopped(tmp_path: Path) -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")
    settings = make_settings(tmp_path)
    connector = create_browser_connector(settings)
    inspector = WindowsProcessInspector()
    launch = None
    try:
        launch = await connector.launch()
        connector.registry.clear()
        view = await connector.status_view()
        assert view.ownership is BrowserOwnership.ATTACHED
        outcome = await connector.stop()
        assert outcome.stopped is False
        assert outcome.ownership is BrowserOwnership.ATTACHED
        assert inspector.is_alive(
            launch.state.pid,
            launch.state.process_creation_time,
            launch.state.executable,
        )
        view_after = await connector.status_view()
        assert view_after.cdp_reachable is True
    finally:
        if launch is not None and launch.state.pid is not None:
            inspector.terminate_verified(
                pid=launch.state.pid,
                creation_time=launch.state.process_creation_time,
                executable=launch.state.executable,
                timeout_s=settings.browser.shutdown_timeout_seconds,
            )
        connector.registry.clear()
