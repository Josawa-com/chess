"""Browser domain models shared by process, CDP, tab, and CLI layers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chess_ai.contracts import (
    BrowserOwnership,
    BrowserTab,
    CanvasSummary,
    DOMElementSummary,
    PageMetadata,
    PageSnapshot,
    PageStructureSummary,
)


@dataclass(frozen=True, slots=True)
class ChromeInstallation:
    """A discovered Chrome executable and where it came from."""

    path: Path
    source: str


@dataclass(frozen=True, slots=True)
class ProcessIdentity:
    """PID plus creation time to avoid killing a recycled PID."""

    pid: int
    creation_time: float | None = None


@dataclass(frozen=True, slots=True)
class BrowserRuntimeState:
    """Persisted state shared by separate CLI invocations."""

    owner: BrowserOwnership
    endpoint: str
    user_data_dir: str
    executable: str
    pid: int | None = None
    process_creation_time: float | None = None
    chrome_version: str | None = None
    started_at: datetime | None = None
    selected_tab_id: str | None = None
    last_connected_at: datetime | None = None
    last_disconnected_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["owner"] = self.owner.value
        payload["started_at"] = self.started_at.isoformat() if self.started_at else None
        payload["last_connected_at"] = (
            self.last_connected_at.isoformat() if self.last_connected_at else None
        )
        payload["last_disconnected_at"] = (
            self.last_disconnected_at.isoformat() if self.last_disconnected_at else None
        )
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> BrowserRuntimeState:
        return cls(
            owner=BrowserOwnership(str(payload.get("owner", "none"))),
            endpoint=str(payload.get("endpoint", "")),
            user_data_dir=str(payload.get("user_data_dir", "")),
            executable=str(payload.get("executable", "")),
            pid=_optional_int(payload.get("pid")),
            process_creation_time=_optional_float(payload.get("process_creation_time")),
            chrome_version=_optional_str(payload.get("chrome_version")),
            started_at=_optional_datetime(payload.get("started_at")),
            selected_tab_id=_optional_str(payload.get("selected_tab_id")),
            last_connected_at=_optional_datetime(payload.get("last_connected_at")),
            last_disconnected_at=_optional_datetime(payload.get("last_disconnected_at")),
        )


@dataclass(frozen=True, slots=True)
class BrowserStatusView:
    """Detailed, human-facing browser status."""

    ownership: BrowserOwnership
    running: bool
    cdp_reachable: bool
    endpoint: str
    user_data_dir: str
    chrome_version: str | None = None
    pid: int | None = None
    selected_tab_id: str | None = None
    detail: str = ""
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ownership": self.ownership.value,
            "running": self.running,
            "cdp_reachable": self.cdp_reachable,
            "endpoint": self.endpoint,
            "user_data_dir": self.user_data_dir,
            "chrome_version": self.chrome_version,
            "pid": self.pid,
            "selected_tab_id": self.selected_tab_id,
            "detail": self.detail,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True, slots=True)
class BrowserLaunchOutcome:
    """Evidence returned immediately after a managed launch."""

    state: BrowserRuntimeState
    chrome_version: str | None
    tabs: tuple[BrowserTab, ...]


@dataclass(frozen=True, slots=True)
class BrowserStopOutcome:
    """Result of trying to stop an application-owned browser."""

    stopped: bool
    ownership: BrowserOwnership
    reason: str
    pid: int | None = None


def utc_now() -> datetime:
    return datetime.now(UTC)


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _optional_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


def _optional_datetime(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


__all__ = [
    "BrowserLaunchOutcome",
    "BrowserOwnership",
    "BrowserRuntimeState",
    "BrowserStatusView",
    "BrowserStopOutcome",
    "BrowserTab",
    "CanvasSummary",
    "ChromeInstallation",
    "DOMElementSummary",
    "PageMetadata",
    "PageSnapshot",
    "PageStructureSummary",
    "ProcessIdentity",
]
