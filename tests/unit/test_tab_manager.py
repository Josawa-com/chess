"""Stable tab selection and selected-page resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from chess_ai.browser.browser_models import BrowserOwnership, BrowserRuntimeState
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.browser.cdp_manager import PageBinding
from chess_ai.browser.tab_manager import TabManager
from chess_ai.contracts import BrowserTab
from chess_ai.errors import InvalidTabError


class FakeCDP:
    def __init__(self, tabs: list[BrowserTab], pages: list[tuple[str, Any]]) -> None:
        self._tabs = tabs
        self._pages = pages

    async def tabs(self, *, selected_tab_id: str | None = None) -> list[BrowserTab]:
        return [
            BrowserTab(
                tab_id=tab.tab_id,
                url=tab.url,
                title=tab.title,
                is_selected=tab.tab_id == selected_tab_id,
                is_loading=False,
            )
            for tab in self._tabs
        ]

    async def page_bindings(self) -> list[PageBinding]:
        return [PageBinding(tab_id=tab_id, page=page) for tab_id, page in self._pages]


def _manager(tmp_path: Path, cdp: FakeCDP) -> tuple[TabManager, BrowserRegistry]:
    registry = BrowserRegistry(tmp_path / "state.json")
    registry.save(
        BrowserRuntimeState(
            owner=BrowserOwnership.ATTACHED,
            endpoint="http://127.0.0.1:9222",
            user_data_dir="external",
            executable="",
        )
    )
    return TabManager(cdp, registry), registry  # type: ignore[arg-type]


async def test_list_tabs_redacts_urls_and_uses_target_ids(tmp_path: Path) -> None:
    tabs = [
        BrowserTab("AAAA1111", "http://127.0.0.1/?token=secret", "Board"),
        BrowserTab("BBBB2222", "http://127.0.0.1/other", "Other"),
    ]
    manager, _ = _manager(tmp_path, FakeCDP(tabs, []))
    listed = await manager.list_tabs()
    assert [tab.tab_id for tab in listed] == ["AAAA1111", "BBBB2222"]
    assert "secret" not in listed[0].url
    assert "redacted" in listed[0].url


async def test_select_tab_persists_stable_id(tmp_path: Path) -> None:
    tabs = [BrowserTab("AAAA1111", "http://127.0.0.1/", "Board")]
    manager, registry = _manager(tmp_path, FakeCDP(tabs, []))
    selected = await manager.select_tab("AAAA1111")
    assert selected.is_selected is True
    state = registry.load()
    assert state is not None and state.selected_tab_id == "AAAA1111"


async def test_select_unknown_tab_fails(tmp_path: Path) -> None:
    manager, _ = _manager(tmp_path, FakeCDP([], []))
    with pytest.raises(InvalidTabError):
        await manager.select_tab("DEADBEEF")


async def test_selected_page_uses_existing_selection(tmp_path: Path) -> None:
    page = object()
    manager, registry = _manager(
        tmp_path,
        FakeCDP(
            [BrowserTab("AAAA1111", "http://127.0.0.1/", "Board")],
            [("AAAA1111", page)],
        ),
    )
    registry.set_selected_tab("AAAA1111")
    tab_id, resolved = await manager.selected_page()
    assert tab_id == "AAAA1111"
    assert resolved is page


async def test_single_page_is_selected_when_none_stored(tmp_path: Path) -> None:
    page = object()
    manager, registry = _manager(
        tmp_path,
        FakeCDP(
            [BrowserTab("AAAA1111", "http://127.0.0.1/", "Board")],
            [("AAAA1111", page)],
        ),
    )
    tab_id, _ = await manager.selected_page()
    assert tab_id == "AAAA1111"
    state = registry.load()
    assert state is not None and state.selected_tab_id == "AAAA1111"


async def test_multiple_pages_require_explicit_selection(tmp_path: Path) -> None:
    manager, _ = _manager(
        tmp_path,
        FakeCDP(
            [
                BrowserTab("AAAA1111", "http://127.0.0.1/", "Board"),
                BrowserTab("BBBB2222", "http://127.0.0.1/2", "Other"),
            ],
            [("AAAA1111", object()), ("BBBB2222", object())],
        ),
    )
    with pytest.raises(InvalidTabError, match="no tab is selected"):
        await manager.selected_page()


async def test_stale_selection_is_cleared(tmp_path: Path) -> None:
    manager, registry = _manager(
        tmp_path,
        FakeCDP(
            [BrowserTab("BBBB2222", "http://127.0.0.1/2", "Other")],
            [("BBBB2222", object())],
        ),
    )
    registry.set_selected_tab("DEADBEEF")
    with pytest.raises(InvalidTabError, match="no longer available"):
        await manager.selected_page()
    state = registry.load()
    assert state is not None and state.selected_tab_id is None
