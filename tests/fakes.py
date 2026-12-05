"""Fake adapters used by contract and lifecycle tests.

They never open a browser, start Stockfish, or move the mouse.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from chess_ai.contracts import (
    BoardObservation,
    BrowserTab,
    ComponentState,
    ComponentStatus,
    DOMElementSummary,
    EngineAnalysis,
    ExecutionResult,
    MoveCommand,
    PageSnapshot,
    VerificationResult,
)


class FakeBrowserConnector:
    def __init__(self, *, state: ComponentState = ComponentState.AVAILABLE) -> None:
        self._state = state
        self.connected = False
        self.actions: list[str] = []

    async def status(self) -> ComponentStatus:
        return ComponentStatus(
            component="fake-browser",
            state=self._state,
            phase=2,
            detail="fake browser adapter",
        )

    async def connect(self) -> None:
        self.connected = True
        self.actions.append("connect")

    async def reconnect(self) -> None:
        self.connected = True
        self.actions.append("reconnect")

    async def disconnect(self) -> None:
        self.connected = False
        self.actions.append("disconnect")

    async def list_tabs(self) -> Sequence[BrowserTab]:
        return (BrowserTab(tab_id="tab1", url="https://example.test", title="Fake"),)

    async def select_tab(self, tab_id: str) -> BrowserTab:
        return BrowserTab(
            tab_id=tab_id,
            url="https://example.test",
            title="Fake",
            is_selected=True,
        )


class FakeBrowserObserver:
    async def observe(self, tab_id: str | None = None) -> PageSnapshot:
        return PageSnapshot(
            tab_id=tab_id or "tab1",
            url="https://example.test",
            title="Fake",
            text="untrusted page text",
        )


class FakePageInspector:
    async def inspect(self, tab_id: str | None = None) -> PageSnapshot:
        return PageSnapshot(
            tab_id=tab_id or "tab1",
            url="https://example.test",
            title="Fake",
            elements=(
                DOMElementSummary(
                    ref="e1",
                    role="button",
                    accessible_name="Go",
                    tag="button",
                    selector="#go",
                ),
            ),
        )


class FakeBoardObserver:
    async def observe(self) -> BoardObservation:
        return BoardObservation(
            source="fake",
            fen="8/8/8/8/8/8/8/K6k w - - 0 1",
            confidence=1.0,
            captured_at=datetime.now(UTC),
        )


class FakeChessPositionProcessor:
    def to_fen(self, observation: BoardObservation) -> str:
        return observation.fen or "8/8/8/8/8/8/8/K6k w - - 0 1"

    def validate_fen(self, fen: str) -> bool:
        return " w " in fen and "K" in fen


class FakeChessEngine:
    def __init__(self, *, state: ComponentState = ComponentState.AVAILABLE) -> None:
        self._state = state
        self.closed = False

    async def status(self) -> ComponentStatus:
        return ComponentStatus(
            component="fake-engine",
            state=self._state,
            phase=3,
            detail="fake engine adapter",
        )

    async def analyze(
        self,
        fen: str,
        *,
        time_limit_s: float | None = None,
        depth: int | None = None,
    ) -> EngineAnalysis:
        del fen, time_limit_s
        return EngineAnalysis(
            best_move_uci="e2e4",
            score_cp=24,
            mate_in=None,
            depth=depth or 12,
        )

    async def close(self) -> None:
        self.closed = True


class FakeMouseController:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, int, str]] = []

    async def move(self, x: int, y: int) -> None:
        self.calls.append(("move", x, y, ""))

    async def click(self, x: int, y: int, *, button: str = "left") -> None:
        self.calls.append(("click", x, y, button))

    async def drag(
        self,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        *,
        button: str = "left",
    ) -> None:
        self.calls.append(("drag", to_x, to_y, button))


class FakeMoveExecutor:
    async def execute(self, move: MoveCommand) -> ExecutionResult:
        return ExecutionResult(
            delivered=True,
            verified=False,
            detail=f"fake delivered {move.uci}",
            warnings=("effect_not_verified",),
        )


class FakeExecutionVerifier:
    async def verify(
        self,
        expected: MoveCommand,
        before: BoardObservation,
        after: BoardObservation,
    ) -> VerificationResult:
        return VerificationResult(
            verified=before.fen != after.fen,
            detail=f"fake verified {expected.uci}",
            before_fen=before.fen,
            after_fen=after.fen,
        )
