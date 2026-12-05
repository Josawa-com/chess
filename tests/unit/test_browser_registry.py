"""Persisted browser registry tests."""

from __future__ import annotations

import json
from pathlib import Path

from chess_ai.browser.browser_models import BrowserOwnership, BrowserRuntimeState
from chess_ai.browser.browser_registry import BrowserRegistry


def _state() -> BrowserRuntimeState:
    return BrowserRuntimeState(
        owner=BrowserOwnership.MANAGED,
        endpoint="http://127.0.0.1:9222",
        user_data_dir="C:/profile",
        executable="C:/Chrome/chrome.exe",
        pid=123,
        process_creation_time=100.0,
        chrome_version="Chrome/157.0.0.0",
        selected_tab_id="ABC12345",
    )


def test_registry_round_trip(tmp_path: Path) -> None:
    registry = BrowserRegistry(tmp_path / "browser-state.json")
    registry.save(_state())
    loaded = registry.load()
    assert loaded is not None
    assert loaded.owner is BrowserOwnership.MANAGED
    assert loaded.pid == 123
    assert loaded.selected_tab_id == "ABC12345"


def test_registry_update_and_selection(tmp_path: Path) -> None:
    registry = BrowserRegistry(tmp_path / "state.json")
    registry.save(_state())
    updated = registry.set_selected_tab("FFFF9999")
    assert updated is not None and updated.selected_tab_id == "FFFF9999"
    connected = registry.mark_connected()
    assert connected is not None and connected.last_connected_at is not None
    registry.clear()
    assert registry.load() is None


def test_malformed_registry_is_ignored(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{not-json", encoding="utf-8")
    assert BrowserRegistry(path).load() is None


def test_registry_preserves_attached_ownership(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    registry = BrowserRegistry(path)
    registry.save(
        BrowserRuntimeState(
            owner=BrowserOwnership.ATTACHED,
            endpoint="http://127.0.0.1:9222",
            user_data_dir="external",
            executable="",
        )
    )
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["owner"] == "attached"
    loaded = registry.load()
    assert loaded is not None and loaded.owner is BrowserOwnership.ATTACHED
