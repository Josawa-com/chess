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
    NOT_RUNNING = "not_running"
    DISABLED = "disabled"
    ERROR = "error"


class BrowserOwnership(StrEnum):
    """Who is responsible for the lifetime of a Chrome process."""

    MANAGED = "managed"
    ATTACHED = "attached"
    NONE = "none"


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
class BrowserTab:
    """A browser tab with a stable CDP target identifier."""

    tab_id: str
    url: str
    title: str
    is_selected: bool = False
    is_closed: bool = False
    is_loading: bool | None = None


# Backward-compatible name used by the Phase 1 contract tests.
BrowserTabInfo = BrowserTab


@dataclass(frozen=True, slots=True)
class DOMElementSummary:
    """Bounded, privacy-filtered summary of one DOM element."""

    ref: str
    tag: str
    selector: str
    element_id: str = ""
    classes: Sequence[str] = field(default_factory=tuple)
    data_attributes: Mapping[str, str] = field(default_factory=dict)
    aria_attributes: Mapping[str, str] = field(default_factory=dict)
    role: str = ""
    input_type: str = ""
    accessible_name: str = ""
    bounds: tuple[int, int, int, int] | None = None
    visible: bool = True
    text: str = ""


# Backward-compatible alias for code written against Phase 1.
DomElement = DOMElementSummary


@dataclass(frozen=True, slots=True)
class PageMetadata:
    """Basic page and viewport metadata."""

    url: str
    title: str
    viewport_width: int = 0
    viewport_height: int = 0
    document_width: int = 0
    document_height: int = 0
    ready_state: str = "unknown"
    element_count: int = 0
    iframe_count: int = 0
    canvas_count: int = 0
    svg_count: int = 0
    button_count: int = 0
    link_count: int = 0
    heading_count: int = 0


@dataclass(frozen=True, slots=True)
class PageStructureSummary:
    """Bounded structural summary used for UI understanding."""

    total_elements: int = 0
    interactive_elements: int = 0
    iframes: int = 0
    canvases: int = 0
    svgs: int = 0
    buttons: int = 0
    links: int = 0
    headings: int = 0
    images: int = 0
    inputs: int = 0
    tables: int = 0
    dialogs: int = 0
    navigation_landmarks: int = 0
    main_landmarks: int = 0
    visual_inspection_required: bool = False


@dataclass(frozen=True, slots=True)
class CanvasSummary:
    """Canvas geometry. Contents cannot be read through the DOM."""

    selector: str
    width: int
    height: int
    bounds: tuple[int, int, int, int] | None = None
    visual_inspection_required: bool = True


@dataclass(frozen=True, slots=True)
class PageSnapshot:
    """Read-only observation of a page. All page content is untrusted."""

    tab_id: str
    url: str
    title: str
    metadata: PageMetadata | None = None
    structure: PageStructureSummary | None = None
    elements: Sequence[DOMElementSummary] = field(default_factory=tuple)
    canvases: Sequence[CanvasSummary] = field(default_factory=tuple)
    text: str = ""
    warnings: Sequence[str] = field(default_factory=lambda: ("untrusted_content",))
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
    """Own a Chrome/CDP connection and expose stable tab selection."""

    async def status(self) -> ComponentStatus: ...

    async def connect(self) -> None: ...

    async def reconnect(self) -> None: ...

    async def disconnect(self) -> None: ...

    async def list_tabs(self) -> Sequence[BrowserTab]: ...

    async def select_tab(self, tab_id: str) -> BrowserTab: ...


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
