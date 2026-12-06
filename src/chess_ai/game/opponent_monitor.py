"""Opponent-move detection built on stable observations and change classification."""

from __future__ import annotations

import time

from chess_ai.game.game_models import ChangeKind, PositionChange, PositionSnapshot, Side
from chess_ai.game.game_monitor import GameMonitor
from chess_ai.game.position_change_detector import (
    PositionChangeDetector,
    snapshot_from_observation,
)


class OpponentMonitor:
    def __init__(
        self,
        monitor: GameMonitor,
        detector: PositionChangeDetector,
        *,
        idle_poll_ms: int = 1000,
    ) -> None:
        self._monitor = monitor
        self._detector = detector
        self._idle_poll_ms = idle_poll_ms

    async def wait_for_change(
        self,
        previous: PositionSnapshot,
        *,
        player_color: Side,
        timeout_s: float,
    ) -> tuple[PositionSnapshot, PositionChange]:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            remaining = max(0.1, deadline - time.monotonic())
            event_seen = await self._monitor.wait_for_event(
                min(remaining, self._idle_poll_ms / 1000)
            )
            if event_seen:
                _observation, current = await self._monitor.stable_observation(
                    timeout_s=min(
                        remaining,
                        self._monitor.settings.observation_timeout_s,
                    )
                )
            else:
                # Bounded fallback polling; never a high-frequency screenshot loop.
                observation = await self._monitor.observe_once()
                if observation.current_fen is None:
                    previous = previous
                    continue
                current = snapshot_from_observation(observation)
            change = self._detector.evaluate(
                previous,
                current,
                player_color=player_color,
            )
            if change.kind in {
                ChangeKind.OPPONENT_MOVE,
                ChangeKind.GAME_OVER,
                ChangeKind.USER_INTERACTION,
                ChangeKind.ILLEGAL,
            }:
                return current, change
            previous = current
        return previous, PositionChange(
            kind=ChangeKind.NONE,
            current_position_id=previous.position_id,
            current_fen=previous.fen,
            detail="no opponent move before timeout",
        )
