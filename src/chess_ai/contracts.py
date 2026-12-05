"""Stable interfaces shared across NEXUS CHESS AI subsystems.

Only contracts live here. Concrete browser, chess, engine, and execution code
must depend on this module, never the other way around. This keeps the domain
testable with fakes and prevents a browser adapter from implementing chess rules
or an engine from controlling the mouse.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable


class ComponentState(StrEnum):
    """Honest state of a roadmap component."""

    AVAILABLE = "available"
    NOT_CONFIGURED = "not_configured"
    NOT_IMPLEMENTED = "not_implemented"
    DISABLED = "disabled"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ComponentStatus:
    """Result of asking a component about its real state."""

    component: str
    state: ComponentState
    phase: int
    detail: str
    details: Mapping[str, str] = field(default_factory=dict)

    @property
    def implemented(self) -> bool:
        return self.state is ComponentState.AVAILABLE


@dataclass(frozen=True, slots=True)
class BrowserTabInfo:
    """A browser tab known to the connector."""

    tab_id: str
    url: str
    title: str
    active: bool = False


@dataclass(frozen=True, slots=True)
class DomElement:
    """Read-only DOM element snapshot."""

    ref: str
    role: str
    name: str
    tag: str
    attributes: Mapping[str, str] = field(default_factory=dict)
    bounds: tuple[int, int, int, int] | None = None


@dataclass(frozen=True, slots=True)
class PageSnapshot:
    """Read-only observation of a page. Content is untrusted data."""

    tab_id: str
    url: str
    title: str
    html: str = ""
    text: str = ""
    elements: Sequence[DomElement] = field(default_factory=tuple)
    captured_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    truncated: bool = False


@dataclass(frozen=True, slots=True)
class BoardObservation:
    """Raw board observation before chess-rule interpretation."""

    source: str
    captured_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    fen: str | None = None
    confidence: float = 0.0
    image_sha256: str | None = None
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MoveCommand:
    """A requested move in coordinate notation."""

    from_square: str
    to_square: str
    promotion: str | None = None

    @property
    def uci(self) -> str:
        suffix = self.promotion or ""
        return f"{self.from_square}{self.to_square}{suffix}".lower()


@dataclass(frozen=True, slots=True)
class EngineAnalysis:
    """Engine output, independent of any Stockfish implementation detail."""

    best_move_uci: str | None
    score_cp: int | None
    mate_in: int | None
    depth: int
    principal_variation: Sequence[str] = field(default_factory=tuple)
    engine_name: str = "unknown"
    elapsed_seconds: float = 0.0


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """Result of attempting to deliver a move to the platform."""

    delivered: bool
    verified: bool
    detail: str
    warnings: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class VerificationResult:
    """Result of checking that the board changed as intended."""

    verified: bool
    detail: str
    before_fen: str | None = None
    after_fen: str | None = None


@runtime_checkable
class BrowserConnector(Protocol):
    """Own a Chrome/CDP connection. Phase 2 implementation target."""

    async def status(self) -> ComponentStatus: ...

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...

    async def list_tabs(self) -> Sequence[BrowserTabInfo]: ...

    async def select_tab(self, tab_id: str) -> BrowserTabInfo: ...


@runtime_checkable
class BrowserObserver(Protocol):
    """Observe page content without mutating it."""

    async def observe(self, tab_id: str | None = None) -> PageSnapshot: ...


@runtime_checkable
class PageInspector(Protocol):
    """Inspect DOM and page metadata through the browser boundary."""

    async def inspect(self, tab_id: str | None = None) -> PageSnapshot: ...


@runtime_checkable
class BoardObserver(Protocol):
    """Produce a raw observation of a chessboard."""

    async def observe(self) -> BoardObservation: ...


@runtime_checkable
class ChessPositionProcessor(Protocol):
    """Convert observations to validated FEN without touching the browser."""

    def to_fen(self, observation: BoardObservation) -> str: ...

    def validate_fen(self, fen: str) -> bool: ...


@runtime_checkable
class ChessEngine(Protocol):
    """Local analysis engine. It must never control the mouse."""

    async def status(self) -> ComponentStatus: ...

    async def analyze(
        self,
        fen: str,
        *,
        time_limit_s: float | None = None,
        depth: int | None = None,
    ) -> EngineAnalysis: ...

    async def close(self) -> None: ...


@runtime_checkable
class MouseController(Protocol):
    """Low-level pointer delivery only; it holds no chess strategy."""

    async def move(self, x: int, y: int) -> None: ...

    async def click(self, x: int, y: int, *, button: str = "left") -> None: ...

    async def drag(
        self,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        *,
        button: str = "left",
    ) -> None: ...


@runtime_checkable
class MoveExecutor(Protocol):
    """Translate an approved move into platform actions."""

    async def execute(self, move: MoveCommand) -> ExecutionResult: ...


@runtime_checkable
class ExecutionVerifier(Protocol):
    """Verify the observed board after an execution attempt."""

    async def verify(
        self,
        expected: MoveCommand,
        before: BoardObservation,
        after: BoardObservation,
    ) -> VerificationResult: ...
