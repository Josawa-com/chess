"""Event bus tests."""

from __future__ import annotations

from chess_ai.core.event_bus import Event, EventBus, EventName


async def test_exact_subscription_receives_event() -> None:
    bus = EventBus()
    received = []

    async def handler(event: object) -> None:
        received.append(event)

    bus.subscribe(EventName.APP_READY, handler)
    await bus.publish(bus.emit(EventName.APP_READY, version="x"))
    assert len(received) == 1
    assert bus.publish_count == 1


async def test_wildcard_subscription_receives_every_event() -> None:
    bus = EventBus()
    names: list[str] = []

    def handler(event: Event) -> None:
        names.append(event.name)

    bus.subscribe("*", handler)
    await bus.publish(bus.emit(EventName.APP_STARTING))
    await bus.publish(bus.emit(EventName.APP_READY))
    assert names == [EventName.APP_STARTING, EventName.APP_READY]


async def test_failing_subscriber_is_isolated() -> None:
    bus = EventBus()
    delivered = []

    async def broken(event: object) -> None:
        raise RuntimeError("subscriber failure")

    async def healthy(event: object) -> None:
        delivered.append(event)

    bus.subscribe("*", broken)
    bus.subscribe("*", healthy)
    count = await bus.publish(bus.emit(EventName.HEALTH_CHECKED))
    assert count == 2
    assert len(delivered) == 1


async def test_unsubscribe() -> None:
    bus = EventBus()
    received = []

    def handler(event: object) -> None:
        received.append(event)

    subscription = bus.subscribe("*", handler)
    bus.unsubscribe(subscription)
    await bus.publish(bus.emit(EventName.APP_READY))
    assert received == []
    assert bus.subscriber_count == 0


async def test_history_is_bounded_and_keeps_latest() -> None:
    bus = EventBus(history_size=2)
    await bus.publish(bus.emit("one"))
    await bus.publish(bus.emit("two"))
    await bus.publish(bus.emit("three"))
    assert [event.name for event in bus.history] == ["two", "three"]
