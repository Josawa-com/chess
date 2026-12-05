"""Data models for real-time DOM observation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4


class MutationEventType(StrEnum):
    DOM_CHANGE = "DOM_CHANGE"
    ELEMENT_ADDED = "ELEMENT_ADDED"
    ELEMENT_REMOVED = "ELEMENT_REMOVED"
    ATTRIBUTE_CHANGED = "ATTRIBUTE_CHANGED"
    TEXT_CHANGED = "TEXT_CHANGED"
    PAGE_NAVIGATED = "PAGE_NAVIGATED"
    PAGE_CLOSED = "PAGE_CLOSED"
    OBSERVER_ERROR = "OBSERVER_ERROR"


@dataclass(frozen=True, slots=True)
class MutationEvent:
    """Bounded summary of one observed mutation; never full HTML."""

    event_id: str
    timestamp: datetime
    tab_id: str
    event_type: MutationEventType
    element_tag: str = ""
    element_id: str = ""
    element_class: str = ""
    selector: str = ""
    changed_attribute: str = ""
    old_value: str = ""
    new_value: str = ""
    short_text_summary: str = ""
    event_source: str = "mutation_observer"
    frame_url: str = ""

    @classmethod
    def create(
        cls,
        *,
        tab_id: str,
        event_type: MutationEventType,
        **values: str,
    ) -> MutationEvent:
        return cls(
            event_id=f"evt_{uuid4().hex}",
            timestamp=datetime.now(UTC),
            tab_id=tab_id,
            event_type=event_type,
            **values,
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["timestamp"] = self.timestamp.isoformat()
        payload["event_type"] = self.event_type.value
        return payload

    @property
    def dedupe_key(self) -> tuple[str, ...]:
        return (
            self.tab_id,
            self.event_type.value,
            self.selector,
            self.changed_attribute,
            self.old_value,
            self.new_value,
            self.short_text_summary,
        )


@dataclass(slots=True)
class ObserverStats:
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_event_at: datetime | None = None
    received: int = 0
    emitted: int = 0
    duplicates: int = 0
    dropped: int = 0
    errors: int = 0
    queue_size: int = 0
    queue_peak: int = 0
    by_type: dict[str, int] = field(default_factory=dict)

    def record_received(self, count: int) -> None:
        self.received += count

    def record_emitted(self, event: MutationEvent) -> None:
        self.emitted += 1
        self.last_event_at = event.timestamp
        key = event.event_type.value
        self.by_type[key] = self.by_type.get(key, 0) + 1

    def record_duplicate(self) -> None:
        self.duplicates += 1

    def record_drop(self) -> None:
        self.dropped += 1

    def record_error(self) -> None:
        self.errors += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at.isoformat(),
            "last_event_at": self.last_event_at.isoformat() if self.last_event_at else None,
            "received": self.received,
            "emitted": self.emitted,
            "duplicates": self.duplicates,
            "dropped": self.dropped,
            "errors": self.errors,
            "queue_size": self.queue_size,
            "queue_peak": self.queue_peak,
            "by_type": dict(self.by_type),
        }
