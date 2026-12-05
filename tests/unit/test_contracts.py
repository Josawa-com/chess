"""Interface contracts accept independent fake adapters."""

from __future__ import annotations

from chess_ai.contracts import (
    BoardObservation,
    BoardObserver,
    BrowserConnector,
    BrowserObserver,
    ChessEngine,
    ChessPositionProcessor,
    ExecutionVerifier,
    MouseController,
    MoveCommand,
    MoveExecutor,
    PageInspector,
)
from tests.fakes import (
    FakeBoardObserver,
    FakeBrowserConnector,
    FakeBrowserObserver,
    FakeChessEngine,
    FakeChessPositionProcessor,
    FakeExecutionVerifier,
    FakeMouseController,
    FakeMoveExecutor,
    FakePageInspector,
)


def test_browser_contracts_are_satisfied_by_fakes() -> None:
    assert isinstance(FakeBrowserConnector(), BrowserConnector)
    assert isinstance(FakeBrowserObserver(), BrowserObserver)
    assert isinstance(FakePageInspector(), PageInspector)


def test_chess_and_board_contracts_are_satisfied_by_fakes() -> None:
    assert isinstance(FakeBoardObserver(), BoardObserver)
    assert isinstance(FakeChessPositionProcessor(), ChessPositionProcessor)
    assert isinstance(FakeChessEngine(), ChessEngine)


def test_execution_contracts_are_satisfied_by_fakes() -> None:
    assert isinstance(FakeMouseController(), MouseController)
    assert isinstance(FakeMoveExecutor(), MoveExecutor)
    assert isinstance(FakeExecutionVerifier(), ExecutionVerifier)


async def test_fake_board_and_engine_flow() -> None:
    observation: BoardObservation = await FakeBoardObserver().observe()
    processor = FakeChessPositionProcessor()
    fen = processor.to_fen(observation)
    assert processor.validate_fen(fen)
    analysis = await FakeChessEngine().analyze(fen)
    assert analysis.best_move_uci == "e2e4"


async def test_fake_mouse_and_move_execution_do_not_touch_os() -> None:
    mouse = FakeMouseController()
    await mouse.click(10, 20)
    result = await FakeMoveExecutor().execute(MoveCommand("e2", "e4"))
    assert mouse.calls == [("click", 10, 20, "left")]
    assert result.delivered is True
    assert result.verified is False
