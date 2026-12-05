"""Mutation event serialization, dedupe keys, statistics, and observer control."""

from __future__ import annotations

from pathlib import Path

from chess_ai.browser.mutation_monitor import build_mutation_event
from chess_ai.browser.observer_control import ObserverControl
from chess_ai.browser.observer_models import MutationEventType, ObserverStats


def test_attribute_event_is_serialized_and_redacted() -> None:
    event = build_mutation_event(
        {
            "event_type": "ATTRIBUTE_CHANGED",
            "element_tag": "span",
            "element_id": "piece",
            "element_class": "piece",
            "selector": "#piece",
            "changed_attribute": "data-auth-token",
            "old_value": "old-secret",
            "new_value": "new-secret",
            "short_text_summary": "wQ on e4",
        },
        tab_id="ABCD1234",
    )
    assert event is not None
    assert event.event_type is MutationEventType.ATTRIBUTE_CHANGED
    assert event.changed_attribute == "data-auth-token"
    assert event.old_value == "[redacted]"
    assert event.new_value == "[redacted]"
    assert event.event_id.startswith("evt_")


def test_text_event_preserves_safe_summary() -> None:
    event = build_mutation_event(
        {
            "event_type": "TEXT_CHANGED",
            "element_tag": "p",
            "selector": "#status",
            "old_value": "ready",
            "new_value": "mutation\ncomplete",
            "short_text_summary": "mutation\ncomplete",
        },
        tab_id="ABCD1234",
        max_text=40,
    )
    assert event is not None
    assert event.new_value == "mutation complete"
    assert event.short_text_summary == "mutation complete"


def test_unknown_event_type_falls_back_to_dom_change() -> None:
    event = build_mutation_event(
        {"event_type": "NOT_REAL", "selector": "#x"},
        tab_id="ABCD1234",
    )
    assert event is not None
    assert event.event_type is MutationEventType.DOM_CHANGE


def test_duplicate_key_contains_expected_fields() -> None:
    event = build_mutation_event(
        {
            "event_type": "ATTRIBUTE_CHANGED",
            "selector": "#piece",
            "changed_attribute": "data-square",
            "old_value": "e2",
            "new_value": "e4",
        },
        tab_id="ABCD1234",
    )
    assert event is not None
    assert "data-square" in event.dedupe_key
    assert "e4" in event.dedupe_key


def test_observer_stats_counters() -> None:
    stats = ObserverStats()
    event = build_mutation_event(
        {"event_type": "TEXT_CHANGED", "selector": "#status"},
        tab_id="ABCD1234",
    )
    assert event is not None
    stats.record_received(3)
    stats.record_emitted(event)
    stats.record_duplicate()
    stats.record_drop()
    stats.record_error()
    payload = stats.to_dict()
    assert payload["received"] == 3
    assert payload["emitted"] == 1
    assert payload["duplicates"] == 1
    assert payload["dropped"] == 1
    assert payload["errors"] == 1
    assert payload["by_type"]["TEXT_CHANGED"] == 1


def test_observer_control_stop_request_and_stats(tmp_path: Path) -> None:
    control = ObserverControl(tmp_path / "observer-state.json")
    state = control.start(tab_id="ABCD1234")
    assert state.running is True
    assert control.is_stop_requested() is False
    control.update_stats({"emitted": 5})
    requested = control.request_stop()
    assert requested.stop_requested is True
    assert control.is_stop_requested() is True
    stopped = control.mark_stopped(stats={"emitted": 6})
    assert stopped.running is False
    assert stopped.stats["emitted"] == 6
    assert stopped.stop_requested is False
