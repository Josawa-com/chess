"""Storage and logging tests."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from chess_ai.core.config import LoggingSettings
from chess_ai.core.event_bus import EventBus, EventName
from chess_ai.core.logging import configure_logging, get_logger
from chess_ai.storage.database import Database


async def test_database_initializes_schema_and_persists_events(tmp_path: Path) -> None:
    database = Database(tmp_path / "chess-ai.db")
    assert await database.health_check() is False
    await database.initialize()
    assert await database.health_check() is True

    bus = EventBus()
    event = bus.emit(EventName.APP_READY, version="0.1.0")
    inserted = await database.append_event(event)
    assert inserted == 1
    assert await database.count_events() == 1
    recent = await database.recent_events()
    assert recent[0].event == EventName.APP_READY

    await database.close()
    assert await database.health_check() is False


def test_json_logging_writes_structured_line(tmp_path: Path) -> None:
    log_path = configure_logging(
        LoggingSettings(level="DEBUG", json_logs=True, console=False),
        tmp_path / "data",
    )
    assert log_path is not None
    logger = get_logger("test")
    logger.info("hello", extra={"event": "test.event", "data": {"value": 1}})
    for handler in logging.getLogger("chess_ai").handlers:
        handler.flush()
    payload = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
    assert payload["message"] == "hello"
    assert payload["event"] == "test.event"
    assert payload["data"] == {"value": 1}
