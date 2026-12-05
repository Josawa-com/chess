"""In-process async event bus with isolated subscribers and bounded history."""

from __future__ import annotations

import asyncio
import fnmatch
import inspect
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import count
from typing import Any
from uuid import uuid4

from chess_ai.core.logging import get_logger

log = get_logger("events")

Handler = Callable[["Event"], Awaitable[None] | None]


class EventName:
    APP_STARTING = "app.starting"
    APP_READY = "app.ready"
    APP_STOPPING = "app.stopping"
    APP_STOPPED = "app.stopped"
    APP_ERROR = "app.error"
    HEALTH_CHECKED = "health.checked"
    EMERGENCY_ENGAGED = "safety.emergency_stop"
    EMERGENCY_CLEARED = "safety.emergency_cleared"


@dataclass(frozen=True, slots=True)
class Event:
    name: str
    event_id: str = field(default_factory=lambda: f"evt_{uuid4().hex}")
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Subscription:
    token: int
    pattern: str


class EventBus:
    """Small pub/sub bus.

    Subscriber errors are logged and isolated: observation must never be able to
    break the operation that produced it. Patterns support ``*`` wildcards.
    """

    WILDCARD = "*"

    def __init__(self, *, history_size: int = 256) -> None:
        self._subscribers: list[tuple[Subscription, Handler]] = []
        self._tokens = count(1)
        self._history: deque[Event] = deque(maxlen=max(1, history_size))
        self._published = 0

    def subscribe(self, pattern: str, handler: Handler) -> Subscription:
        subscription = Subscription(token=next(self._tokens), pattern=pattern)
        self._subscribers.append((subscription, handler))
        return subscription

    def unsubscribe(self, subscription: Subscription) -> bool:
        for index, (candidate, _) in enumerate(self._subscribers):
            if candidate == subscription:
                self._subscribers.pop(index)
                return True
        return False

    async def publish(self, event: Event) -> int:
        self._history.append(event)
        self._published += 1
        handlers = [
            handler
            for subscription, handler in tuple(self._subscribers)
            if fnmatch.fnmatchcase(event.name, subscription.pattern)
        ]
        delivered = 0
        for handler in handlers:
            delivered += 1
            try:
                result = handler(event)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                log.exception(
                    "event handler failed",
                    extra={"event": event.name, "handler": getattr(handler, "__qualname__", "?")},
                )
        return delivered

    def emit(self, name: str, **payload: Any) -> Event:
        return Event(name=name, payload=payload)

    async def drain(self) -> None:
        """Compatibility hook for scheduled delivery; this bus delivers inline."""
        await asyncio.sleep(0)

    @property
    def history(self) -> tuple[Event, ...]:
        return tuple(self._history)

    @property
    def publish_count(self) -> int:
        return self._published

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)
