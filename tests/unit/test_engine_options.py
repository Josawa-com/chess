"""Direct UCI option validation tests."""

from __future__ import annotations

import pytest

from chess_ai.core.config import EngineSettings
from chess_ai.engine.engine_models import EngineOptionSpec
from chess_ai.engine.engine_options import apply_engine_options
from chess_ai.errors import EngineConfigurationError


class _FakeEngine:
    def __init__(self) -> None:
        self.applied: dict[str, object] = {}

    async def configure(self, payload: dict[str, object]) -> None:
        self.applied.update(payload)


def _spec(name: str, *, min_value: int, max_value: int) -> EngineOptionSpec:
    return EngineOptionSpec(
        name=name,
        type="spin",
        default=min_value,
        min=min_value,
        max=max_value,
    )


async def test_threads_and_hash_bounds_are_validated() -> None:
    engine = _FakeEngine()
    specs = (
        _spec("Threads", min_value=1, max_value=4),
        _spec("Hash", min_value=16, max_value=1024),
        EngineOptionSpec(name="MultiPV", type="spin", default=1, min=1, max=3),
        EngineOptionSpec(name="UCI_ShowWDL", type="check", default=False),
    )
    application = await apply_engine_options(
        engine,
        EngineSettings(threads=2, hash_mb=128),
        specs,
    )
    assert application.applied == {"Threads": 2, "Hash": 128, "UCI_ShowWDL": True}
    assert application.warnings == ()


async def test_out_of_range_threads_is_rejected() -> None:
    engine = _FakeEngine()
    with pytest.raises(EngineConfigurationError):
        await apply_engine_options(
            engine,
            EngineSettings(threads=8),
            (_spec("Threads", min_value=1, max_value=4),),
        )


async def test_missing_options_produce_warnings() -> None:
    engine = _FakeEngine()
    application = await apply_engine_options(
        engine,
        EngineSettings(threads=2, hash_mb=128),
        (),
    )
    assert engine.applied == {}
    assert application.warnings
    assert any("Threads" in warning for warning in application.warnings)


async def test_multipv_above_engine_limit_is_rejected() -> None:
    engine = _FakeEngine()
    with pytest.raises(EngineConfigurationError):
        await apply_engine_options(
            engine,
            EngineSettings(multipv=8),
            (EngineOptionSpec(name="MultiPV", type="spin", default=1, min=1, max=3),),
        )
