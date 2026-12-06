"""Execution result persistence tests."""

from __future__ import annotations

from pathlib import Path

from chess_ai.execution.execution_models import ExecutionResult, ExecutionStatus
from chess_ai.execution.execution_store import ExecutionStore


def _result() -> ExecutionResult:
    return ExecutionResult(
        status=ExecutionStatus.SUCCESS,
        delivered=True,
        verified=True,
        move_uci="e2e4",
        move_san="e4",
        before_fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        expected_fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
        observed_fen="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
        detail="expected board state reached",
    )


def test_result_round_trips_with_context(tmp_path: Path) -> None:
    store = ExecutionStore(tmp_path / "last-execution.json")
    store.save(
        _result(),
        calibration_id="cal_x",
        tab_id="tab-1",
        origin="http://127.0.0.1:8765",
    )
    payload = store.load()
    assert payload is not None
    assert payload["calibration_id"] == "cal_x"
    assert payload["tab_id"] == "tab-1"
    assert payload["origin"] == "http://127.0.0.1:8765"
    result = ExecutionResult.model_validate(payload["result"])
    assert result.status is ExecutionStatus.SUCCESS
    assert result.verified is True


def test_missing_store_returns_none(tmp_path: Path) -> None:
    assert ExecutionStore(tmp_path / "missing.json").load() is None


def test_invalid_store_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{}", encoding="utf-8")
    assert ExecutionStore(path).load() is None

    path.write_text('{"result": {"status": "NOPE"}}', encoding="utf-8")
    assert ExecutionStore(path).load() is None


def test_save_is_atomic_and_overwrites(tmp_path: Path) -> None:
    path = tmp_path / "last-execution.json"
    store = ExecutionStore(path)
    store.save(_result(), calibration_id="one", tab_id="tab", origin="http://127.0.0.1")
    store.save(_result(), calibration_id="two", tab_id="tab", origin="http://127.0.0.1")
    payload = store.load()
    assert payload is not None
    assert payload["calibration_id"] == "two"
    assert not path.with_suffix(path.suffix + ".tmp").exists()
