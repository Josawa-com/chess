"""Event-driven stable board observation with bounded polling fallback."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any

from chess_ai.browser.observer_models import MutationEvent
from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.browser_position_adapter import ChessPageAdapter
from chess_ai.core.config import GameSettings
from chess_ai.errors import PositionUnstableError
from chess_ai.game.game_models import PositionSnapshot
from chess_ai.game.position_change_detector import snapshot_from_observation


class GameMonitor:
    """Observe DOM events, then confirm a stable position before analysis."""

    def __init__(
        self,
        connector: Any,
        adapter: ChessPageAdapter,
        settings: GameSettings,
        *,
        tab_id: str | None = None,
    ) -> None:
        self._connector = connector
        self._adapter = adapter
        self._settings = settings
        self._tab_id = tab_id
        self._observer: Any | None = None
        self._event = asyncio.Event()
        self._event_count = 0
        self._started = False
        self._last_event_at: datetime | None = None

    @property
    def tab_id(self) -> str | None:
        return self._tab_id

    @property
    def running(self) -> bool:
        return self._started

    @property
    def settings(self) -> GameSettings:
        return self._settings

    @property
    def event_count(self) -> int:
        return self._event_count

    @property
    def last_event_at(self) -> datetime | None:
        return self._last_event_at

    @property
    def observer_stats(self) -> dict[str, object] | None:
        stats = getattr(self._observer, "stats", None)
        if stats is None:
            return None
        payload = stats.to_dict()
        return payload if isinstance(payload, dict) else None

    async def start(self) -> None:
        if self._started:
            return
        observer, _snapshot, resolved = await self._connector.create_observer(
            tab_id=self._tab_id,
            on_event=self._on_event,
        )
        self._observer = observer
        self._tab_id = resolved
        await observer.start()
        self._started = True

    async def stop(self) -> None:
        observer = self._observer
        self._observer = None
        self._started = False
        if observer is not None:
            await observer.stop()

    async def observe_once(self) -> BoardObservation:
        snapshot = await self._connector.inspect(self._tab_id)
        return await self._adapter.observe(snapshot)

    async def stable_observation(
        self,
        *,
        timeout_s: float | None = None,
    ) -> tuple[BoardObservation, PositionSnapshot]:
        timeout = timeout_s or self._settings.observation_timeout_s
        deadline = time.monotonic() + timeout
        last_fingerprint: str | None = None
        consistent = 0
        last_observation: BoardObservation | None = None
        last_snapshot: PositionSnapshot | None = None
        while time.monotonic() < deadline:
            observation = await self.observe_once()
            if observation.observation_completeness is ObservationCompleteness.COMPLETE:
                snapshot = snapshot_from_observation(observation)
                if snapshot.fingerprint == last_fingerprint:
                    consistent += 1
                else:
                    consistent = 1
                    last_fingerprint = snapshot.fingerprint
                last_observation = observation
                last_snapshot = snapshot
                if consistent >= self._settings.stable_observations:
                    return observation, snapshot
            else:
                consistent = 0
                last_fingerprint = None
                last_observation = observation
            await asyncio.sleep(self._settings.stable_interval_ms / 1000)
        raise PositionUnstableError(
            "position did not become stable before timeout",
            details={
                "timeout_s": timeout,
                "last_completeness": (
                    last_observation.observation_completeness.value
                    if last_observation
                    else "none"
                ),
                "last_fingerprint": last_fingerprint,
                "last_snapshot": last_snapshot.model_dump() if last_snapshot else None,
            },
        )

    async def wait_for_event(self, timeout_s: float) -> bool:
        try:
            await asyncio.wait_for(self._event.wait(), timeout=timeout_s)
        except TimeoutError:
            return False
        self._event.clear()
        return True

    def _on_event(self, event: MutationEvent) -> None:
        self._event_count += 1
        self._last_event_at = event.timestamp
        self._event.set()
