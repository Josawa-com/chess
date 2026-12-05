"""Bounded queue, dedupe, throttle, and observer shutdown tests."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

import chess_ai.browser.dom_observer as dom_observer_module
from chess_ai.browser.dom_observer import DOMObserver
from chess_ai.browser.observer_models import MutationEvent, MutationEventType
from chess_ai.core.config import ObserverSettings


class FakeMonitor:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True


class FakePage:
    def __init__(self) -> None:
        self.listeners: dict[str, Any] = {}

    def is_closed(self) -> bool:
        return False

    def on(self, name: str, handler: Any) -> None:
        self.listeners[name] = handler

    def remove_listener(self, name: str, handler: Any) -> None:
        del handler
        self.listeners.pop(name, None)


def _observer() -> tuple[DOMObserver, FakePage, list[MutationEvent]]:
    page = FakePage()
    emitted: list[MutationEvent] = []
    observer = DOMObserver(
        page,
        tab_id="ABCD1234",
        settings=ObserverSettings(
            batch_interval_ms=25,
            max_events_per_batch=20,
            queue_size=25,
            dedupe_window_ms=1000,
            max_events_per_second=500,
        ),
        on_event=emitted.append,
    )
    observer._monitor = FakeMonitor()  # type: ignore[assignment]
    return observer, page, emitted


async def test_observer_deduplicates_and_stops() -> None:
    observer, page, emitted = _observer()
    await observer.start()
    assert observer.running is True
    assert page.listeners
    raw = {
        "event_type": "TEXT_CHANGED",
        "selector": "#status",
        "new_value": "ready",
    }
    observer._enqueue_batch([raw, raw])
    await asyncio.sleep(0.2)
    assert len(emitted) == 1
    assert observer.stats.duplicates == 1
    await observer.stop()
    assert observer.running is False
    assert page.listeners == {}


async def test_queue_limit_drops_oldest_batch() -> None:
    observer, _, _ = _observer()
    observer._running = True
    for index in range(26):
        observer._enqueue_batch([{"event_type": "TEXT_CHANGED", "new_value": str(index)}])
    assert observer.stats.dropped == 1
    assert observer.stats.queue_size == 25


async def test_throttle_uses_configured_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    observer, _, _ = _observer()
    sleeps: list[float] = []
    ticks = iter([0.0, 0.0, 2.0])

    def monotonic() -> float:
        return next(ticks, 2.0)

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(dom_observer_module, "time", SimpleNamespace(monotonic=monotonic))
    monkeypatch.setattr(dom_observer_module, "asyncio", SimpleNamespace(sleep=fake_sleep))
    observer._window_start = 0.0
    observer._window_count = 10**9
    await observer._throttle()
    assert sleeps
    assert sleeps[0] >= 0.0


def test_health_snapshot_shape() -> None:
    observer, _, _ = _observer()
    snapshot = observer.stats
    assert hasattr(snapshot, "received")
    assert snapshot.queue_size == 0
    assert observer.recent_events() == ()


def test_event_type_is_string_enum() -> None:
    assert MutationEventType.TEXT_CHANGED.value == "TEXT_CHANGED"
    assert MutationEventType("DOM_CHANGE") is MutationEventType.DOM_CHANGE
