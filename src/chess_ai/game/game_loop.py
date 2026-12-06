"""Bounded Phase 5 cycle runner; delegates concrete work to the orchestrator."""

from __future__ import annotations

from typing import Protocol

from chess_ai.chess.board_observation import BoardObservation
from chess_ai.execution.execution_models import ExecutionResult
from chess_ai.game.game_context import GameContext
from chess_ai.game.game_models import (
    CycleMetrics,
    GameMode,
    GameTermination,
    MoveDecision,
    PositionChange,
    PositionSnapshot,
    SessionConfig,
)


class GameHost(Protocol):
    @property
    def context(self) -> GameContext: ...

    @property
    def config(self) -> SessionConfig: ...

    @property
    def monitor(self) -> object: ...

    @property
    def mode(self) -> GameMode: ...

    @property
    def is_player_turn(self) -> bool: ...

    async def before_cycle(self) -> bool: ...

    async def observe_stable(self) -> tuple[BoardObservation, PositionSnapshot]: ...

    async def reconcile(self, observation: BoardObservation) -> bool: ...

    async def wait_for_opponent(self) -> PositionChange: ...

    async def analyze(self) -> MoveDecision: ...

    async def validate(self, decision: MoveDecision) -> bool: ...

    async def execute(self, decision: MoveDecision) -> ExecutionResult: ...

    async def verify(
        self,
        decision: MoveDecision,
        result: ExecutionResult,
    ) -> bool: ...

    async def accept_execution(
        self,
        decision: MoveDecision,
        result: ExecutionResult,
    ) -> None: ...

    async def record_analysis_only(self, decision: MoveDecision) -> None: ...

    async def fail_cycle(self, reason: str, *, pause: bool = True) -> None: ...

    async def finish_game(
        self,
        termination: GameTermination,
        detail: str = "",
    ) -> None: ...


class GameLoop:
    def __init__(self, host: GameHost) -> None:
        self._host = host
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    async def run(self) -> None:
        self._running = True
        try:
            while await self._host.before_cycle():
                context = self._host.context
                if context.record.cycle_count >= self._host.config.max_cycles:
                    await self._host.finish_game(
                        GameTermination.MAX_PLIES,
                        "maximum cycle count reached",
                    )
                    return
                if context.record.ply >= self._host.config.max_plies:
                    await self._host.finish_game(
                        GameTermination.MAX_PLIES,
                        "maximum ply count reached",
                    )
                    return
                await self.run_cycle()
        finally:
            self._running = False

    async def run_cycle(self) -> None:
        host = self._host
        context = host.context
        context.note_cycle(_new_metrics(context.record.cycle_count + 1))
        observation, _snapshot = await host.observe_stable()
        if await host.reconcile(observation):
            return

        if not host.is_player_turn:
            await host.wait_for_opponent()
            return

        if host.mode is GameMode.OBSERVE_ONLY:
            await host.wait_for_opponent()
            return

        decision = await host.analyze()
        if not await host.validate(decision):
            await host.fail_cycle("candidate move failed final validation")
            return

        if host.mode is GameMode.ANALYSIS_ONLY:
            await host.record_analysis_only(decision)
            await host.wait_for_opponent()
            return

        result = await host.execute(decision)
        verified = await host.verify(decision, result)
        if not verified:
            await host.fail_cycle(
                f"execution not verified: {result.status.value}: {result.detail}",
                pause=result.status.value != "REJECTED",
            )
            return
        await host.accept_execution(decision, result)
        await host.wait_for_opponent()


def _new_metrics(cycle: int) -> CycleMetrics:
    return CycleMetrics(cycle=cycle)
