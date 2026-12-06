"""Engine health helpers used by CLI and diagnostics."""

from __future__ import annotations

from chess_ai.engine.engine_manager import EngineManager
from chess_ai.engine.engine_models import EngineHealth, EngineState


async def collect_health(manager: EngineManager) -> EngineHealth:
    return await manager.health()


def unavailable_health(detail: str) -> EngineHealth:
    return EngineHealth(state=EngineState.ERROR, ready=False, detail=detail)
