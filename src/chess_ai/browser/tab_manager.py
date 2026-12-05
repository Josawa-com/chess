"""Stable tab enumeration and selection for a CDP connection."""

from __future__ import annotations

from chess_ai.browser.browser_models import BrowserTab
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.browser.cdp_manager import CDPManager
from chess_ai.browser.privacy import redact_url, sanitize_identifier, validate_tab_id
from chess_ai.errors import InvalidTabError


class TabManager:
    """Use CDP target IDs, never volatile tab indexes."""

    def __init__(self, cdp: CDPManager, registry: BrowserRegistry) -> None:
        self._cdp = cdp
        self._registry = registry

    async def list_tabs(self) -> list[BrowserTab]:
        state = self._registry.load()
        selected = state.selected_tab_id if state else None
        tabs = await self._cdp.tabs(selected_tab_id=selected)
        return [
            BrowserTab(
                tab_id=tab.tab_id,
                url=redact_url(tab.url),
                title=sanitize_identifier(tab.title, max_length=200),
                is_selected=tab.is_selected,
                is_closed=tab.is_closed,
                is_loading=tab.is_loading,
            )
            for tab in tabs
        ]

    async def select_tab(self, tab_id: str) -> BrowserTab:
        target = validate_tab_id(tab_id)
        for tab in await self.list_tabs():
            if tab.tab_id == target:
                self._registry.set_selected_tab(target)
                return BrowserTab(
                    tab_id=tab.tab_id,
                    url=tab.url,
                    title=tab.title,
                    is_selected=True,
                    is_closed=tab.is_closed,
                    is_loading=tab.is_loading,
                )
        raise InvalidTabError(
            "tab id is stale or unknown; run 'chess-ai browser tabs' again",
            details={"tab_id": target},
        )

    async def selected_page(self, tab_id: str | None = None) -> tuple[str, object]:
        target: str | None
        if tab_id is not None:
            target = validate_tab_id(tab_id)
        else:
            state = self._registry.load()
            target = state.selected_tab_id if state else None

        bindings = await self._cdp.page_bindings()
        if not bindings:
            raise InvalidTabError("Chrome has no open tabs")
        if target is None:
            if len(bindings) > 1:
                raise InvalidTabError(
                    "no tab is selected; run 'chess-ai browser tabs' then "
                    "'chess-ai browser select --tab <id>'"
                )
            target = bindings[0].tab_id
            self._registry.set_selected_tab(target)

        for binding in bindings:
            if binding.tab_id == target:
                return binding.tab_id, binding.page
        self._registry.set_selected_tab(None)
        raise InvalidTabError(
            "selected tab is no longer available; select another tab",
            details={"tab_id": target},
        )
