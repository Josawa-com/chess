"""Stable observation and event-driven monitor tests."""

from __future__ import annotations

import chess
import pytest

from chess_ai.browser.observer_models import MutationEvent, MutationEventType
from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.core.config import GameSettings
from chess_ai.errors import PositionUnstableError
from chess_ai.game.game_monitor import GameMonitor


def _obs(history: list[str]) -> BoardObservation:
    board = chess.Board()
    for move in history:
        board.push_san(move)
    return BoardObservation(
        source_tab_id="tab",
        source_url="http://127.0.0.1:8765",
        current_fen=board.fen(),
        move_history=history,
        observation_confidence=1.0,
        observation_completeness=ObservationCompleteness.COMPLETE,
        board_orientation="white",
    )


class FakeAdapter:
    def __init__(self, observations: list[BoardObservation]) -> None:
        self._observations = observations
        self._index = 0

    async def observe(self, snapshot: object) -> BoardObservation:
        del snapshot
        if not self._observations:
            raise RuntimeError("no observations")
        item = self._observations[self._index % len(self._observations)]
        self._index += 1
        return item


class FakeObserver:
    def __init__(self, on_event) -> None:
        self.on_event = on_event
        self.started = False

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.started = False

    def trigger(self) -> None:
        self.on_event(
            MutationEvent.create(
                tab_id="tab",
                event_type=MutationEventType.ATTRIBUTE_CHANGED,
            )
        )


class FakeConnector:
    def __init__(self) -> None:
        self.observer: FakeObserver | None = None

    async def create_observer(self, *, tab_id=None, on_event=None):
        self.observer = FakeObserver(on_event)
        return self.observer, object(), tab_id or "tab"

    async def inspect(self, tab_id=None):
        del tab_id
        return object()


def _settings(**updates: object) -> GameSettings:
    base = {
        "stable_observations": 2,
        "stable_interval_ms": 50,
        "observation_timeout_s": 0.6,
        "idle_poll_ms": 250,
    }
    return GameSettings.model_validate({**base, **updates})


async def test_two_consistent_observations_confirm_a_stable_position() -> None:
    connector = FakeConnector()
    adapter = FakeAdapter([_obs([])])
    monitor = GameMonitor(connector, adapter, _settings(), tab_id="tab")  # type: ignore[arg-type]
    await monitor.start()
    try:
        observation, snapshot = await monitor.stable_observation()
        assert observation.current_fen == chess.Board().fen()
        assert snapshot.position_id.startswith("pos_")
    finally:
        await monitor.stop()


async def test_alternating_positions_never_become_stable() -> None:
    connector = FakeConnector()
    adapter = FakeAdapter([_obs([]), _obs(["e4"])])
    monitor = GameMonitor(
        connector,
        adapter,
        _settings(observation_timeout_s=0.25),  # type: ignore[arg-type]
        tab_id="tab",
    )
    await monitor.start()
    try:
        with pytest.raises(PositionUnstableError):
            await monitor.stable_observation()
    finally:
        await monitor.stop()


async def test_dom_event_wakes_the_monitor() -> None:
    connector = FakeConnector()
    monitor = GameMonitor(
        connector,
        FakeAdapter([_obs([])]),  # type: ignore[arg-type]
        _settings(),
        tab_id="tab",
    )
    await monitor.start()
    try:
        assert connector.observer is not None
        connector.observer.trigger()
        assert await monitor.wait_for_event(0.2) is True
    finally:
        await monitor.stop()
