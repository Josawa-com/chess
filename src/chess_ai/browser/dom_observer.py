"""High-level DOM observation lifecycle, batching, dedupe, and statistics."""

from __future__ import annotations

import asyncio
import inspect
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from typing import Any

from chess_ai.browser.mutation_monitor import MutationMonitor, build_mutation_event
from chess_ai.browser.observer_models import (
    MutationEvent,
    MutationEventType,
    ObserverStats,
)
from chess_ai.browser.privacy import redact_url, sanitize_text
from chess_ai.core.config import ObserverSettings
from chess_ai.core.logging import get_logger

log = get_logger("browser.observer")

EventCallback = Callable[[MutationEvent], None | Awaitable[None]]


class DOMObserver:
    """Observe one page using bounded MutationObserver batches."""

    def __init__(
        self,
        page: Any,
        *,
        tab_id: str,
        settings: ObserverSettings,
        on_event: EventCallback | None = None,
    ) -> None:
        self._page = page
        self._tab_id = tab_id
        self._settings = settings
        self._on_event = on_event
        self._queue: asyncio.Queue[list[dict[str, Any]]] = asyncio.Queue(
            maxsize=settings.queue_size
        )
        self._monitor = MutationMonitor(
            page,
            tab_id=tab_id,
            settings=settings,
            on_batch=self._enqueue_batch,
        )
        self._stats = ObserverStats()
        self._recent: deque[MutationEvent] = deque(maxlen=settings.max_events_kept)
        self._consumer: asyncio.Task[None] | None = None
        self._running = False
        self._stop_event = asyncio.Event()
        self._dedupe: dict[tuple[str, ...], float] = {}
        self._window_start = time.monotonic()
        self._window_count = 0

    @property
    def tab_id(self) -> str:
        return self._tab_id

    @property
    def running(self) -> bool:
        return self._running

    @property
    def stats(self) -> ObserverStats:
        self._stats.queue_size = self._queue.qsize()
        return self._stats

    def recent_events(self, limit: int = 20) -> tuple[MutationEvent, ...]:
        return tuple(list(self._recent)[-max(1, min(limit, 200)) :])

    async def start(self) -> None:
        if self._running:
            return
        if self._page.is_closed():
            raise RuntimeError("cannot observe a closed page")
        self._running = True
        self._stats = ObserverStats()
        self._consumer = asyncio.create_task(self._consume(), name="chess-ai-dom-observer")
        self._page.on("framenavigated", self._on_frame_navigated)
        self._page.on("close", self._on_page_closed)
        self._page.on("crash", self._on_page_crash)
        try:
            await self._monitor.start()
        except Exception:
            await self.stop()
            raise
        log.info(
            "DOM observer started",
            extra={
                "event": "browser.observer_started",
                "data": {"tab_id": self._tab_id},
            },
        )

    async def stop(self) -> None:
        if not self._running and self._consumer is None:
            return
        self._running = False
        self._stop_event.set()
        try:
            self._page.remove_listener("framenavigated", self._on_frame_navigated)
            self._page.remove_listener("close", self._on_page_closed)
            self._page.remove_listener("crash", self._on_page_crash)
        except Exception:
            log.debug("page listener cleanup failed", exc_info=True)
        try:
            await self._monitor.stop()
        except Exception:
            log.debug("mutation monitor stop failed", exc_info=True)
        consumer = self._consumer
        self._consumer = None
        if consumer is not None:
            consumer.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await consumer
        self._stats.queue_size = 0
        log.info(
            "DOM observer stopped",
            extra={
                "event": "browser.observer_stopped",
                "data": {"tab_id": self._tab_id, "stats": self._stats.to_dict()},
            },
        )

    def _enqueue_batch(self, batch: list[dict[str, Any]]) -> None:
        if not self._running:
            return
        try:
            self._queue.put_nowait(batch)
        except asyncio.QueueFull:
            try:
                self._queue.get_nowait()
                self._stats.record_drop()
            except asyncio.QueueEmpty:
                pass
            try:
                self._queue.put_nowait(batch)
            except asyncio.QueueFull:
                self._stats.record_drop()
        peak = self._queue.qsize()
        self._stats.queue_peak = max(self._stats.queue_peak, peak)
        self._stats.queue_size = peak

    async def _consume(self) -> None:
        while not self._stop_event.is_set():
            try:
                batch = await asyncio.wait_for(self._queue.get(), timeout=0.5)
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            self._stats.record_received(len(batch))
            for raw in batch:
                if self._stop_event.is_set():
                    break
                event = build_mutation_event(
                    raw,
                    tab_id=self._tab_id,
                    max_text=self._settings.max_text_length,
                )
                if event is None:
                    continue
                if self._is_duplicate(event):
                    continue
                await self._throttle()
                await self._dispatch(event)
            self._stats.queue_size = self._queue.qsize()

    def _is_duplicate(self, event: MutationEvent) -> bool:
        now = time.monotonic()
        window = self._settings.dedupe_window_ms / 1000
        if window <= 0:
            return False
        key = event.dedupe_key
        previous = self._dedupe.get(key)
        if previous is not None and now - previous <= window:
            self._stats.record_duplicate()
            return True
        self._dedupe[key] = now
        if len(self._dedupe) > 2000:
            cutoff = now - window
            self._dedupe = {item: stamp for item, stamp in self._dedupe.items() if stamp >= cutoff}
        return False

    async def _throttle(self) -> None:
        now = time.monotonic()
        if now - self._window_start >= 1.0:
            self._window_start = now
            self._window_count = 0
        if self._window_count >= self._settings.max_events_per_second:
            delay = max(0.0, 1.0 - (now - self._window_start))
            await asyncio.sleep(delay)
            self._window_start = time.monotonic()
            self._window_count = 0
        self._window_count += 1

    async def _dispatch(self, event: MutationEvent) -> None:
        self._recent.append(event)
        self._stats.record_emitted(event)
        if self._on_event is None:
            return
        try:
            result = self._on_event(event)
            if inspect.isawaitable(result):
                await result
        except Exception:
            self._stats.record_error()
            log.exception(
                "observer event callback failed",
                extra={
                    "event": "browser.observer_callback_failed",
                    "data": {"event_type": event.event_type.value},
                },
            )

    async def _emit_page_event(
        self,
        event_type: MutationEventType,
        *,
        frame_url: str = "",
        text: str = "",
    ) -> None:
        if not self._running:
            return
        event = MutationEvent.create(
            tab_id=self._tab_id,
            event_type=event_type,
            frame_url=redact_url(frame_url),
            short_text_summary=sanitize_text(text, max_length=self._settings.max_text_length),
            event_source="playwright_page",
        )
        await self._dispatch(event)

    def _on_frame_navigated(self, frame: Any) -> None:
        if not self._running:
            return
        task = asyncio.create_task(
            self._emit_page_event(
                MutationEventType.PAGE_NAVIGATED,
                frame_url=getattr(frame, "url", ""),
                text="frame navigated",
            )
        )
        task.add_done_callback(_consume_task_exception)

    def _on_page_closed(self, _page: Any) -> None:
        if not self._running:
            return
        task = asyncio.create_task(self._handle_page_closed())
        task.add_done_callback(_consume_task_exception)

    async def _handle_page_closed(self) -> None:
        await self._emit_page_event(MutationEventType.PAGE_CLOSED, text="page closed")
        await self.stop()

    def _on_page_crash(self, _page: Any) -> None:
        if not self._running:
            return
        self._stats.record_error()
        task = asyncio.create_task(self._handle_page_crash())
        task.add_done_callback(_consume_task_exception)

    async def _handle_page_crash(self) -> None:
        await self._emit_page_event(MutationEventType.OBSERVER_ERROR, text="page crashed")
        await self.stop()


def _consume_task_exception(task: asyncio.Task[None]) -> None:
    try:
        task.result()
    except (asyncio.CancelledError, Exception):
        log.debug("observer page-event task failed", exc_info=True)


def event_payload(event: MutationEvent) -> Mapping[str, Any]:
    return event.to_dict()
