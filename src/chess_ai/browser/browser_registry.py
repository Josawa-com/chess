"""Cross-process browser ownership registry."""

from __future__ import annotations

import dataclasses
import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from chess_ai.browser.browser_models import BrowserRuntimeState
from chess_ai.core.logging import get_logger

log = get_logger("browser.registry")


class BrowserRegistry:
    """Persist managed/attached browser state across short-lived CLI calls."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> BrowserRuntimeState | None:
        with self._lock:
            if not self._path.is_file():
                return None
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("registry payload is not an object")
                return BrowserRuntimeState.from_dict(raw)
            except (OSError, ValueError, TypeError) as exc:
                log.warning(
                    "browser registry is unreadable; ignoring it",
                    extra={"event": "browser.registry_invalid", "data": {"error": str(exc)}},
                )
                return None

    def save(self, state: BrowserRuntimeState) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(state.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(self._path)

    def update(self, **changes: Any) -> BrowserRuntimeState | None:
        with self._lock:
            state = self.load()
            if state is None:
                return None
            updated = dataclasses.replace(state, **cast(Any, changes))
            self.save(updated)
            return updated

    def mark_connected(self) -> BrowserRuntimeState | None:
        return self.update(last_connected_at=datetime.now(UTC))

    def mark_disconnected(self) -> BrowserRuntimeState | None:
        return self.update(last_disconnected_at=datetime.now(UTC))

    def set_selected_tab(self, tab_id: str | None) -> BrowserRuntimeState | None:
        return self.update(selected_tab_id=tab_id)

    def clear(self) -> None:
        with self._lock:
            try:
                self._path.unlink(missing_ok=True)
            except OSError as exc:
                log.warning(
                    "browser registry could not be removed",
                    extra={"event": "browser.registry_clear_failed", "data": {"error": str(exc)}},
                )

    def write_identity(self, state: BrowserRuntimeState) -> None:
        """Compatibility alias kept explicit for process startup."""
        self.save(state)

    def new_state_path(self) -> Path:
        """Return a sibling path for another process (useful for diagnostics)."""
        return Path(os.fspath(self._path))
