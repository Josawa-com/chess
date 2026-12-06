"""Human-interference and unexpected-change detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from chess_ai.game.game_models import (
    Interference,
    InterferenceKind,
    InterferenceSeverity,
    PositionStatus,
)


@dataclass(slots=True)
class SessionBaseline:
    tab_id: str
    url: str
    viewport_width: int
    viewport_height: int
    device_scale_factor: float
    calibration_id: str | None
    monitor_id: str | None
    position_id: str | None
    foreground_window: int | None = None
    cursor: tuple[int, int] | None = None
    observed_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class InterferenceDetector:
    def detect(
        self,
        baseline: SessionBaseline,
        *,
        tab_id: str,
        url: str,
        viewport_width: int,
        viewport_height: int,
        device_scale_factor: float,
        calibration_id: str | None,
        monitor_id: str | None,
        position_id: str | None,
        browser_connected: bool = True,
        engine_ready: bool = True,
        during_execution: bool = False,
        cursor: tuple[int, int] | None = None,
        expected_cursor: tuple[int, int] | None = None,
    ) -> tuple[Interference, ...]:
        found: list[Interference] = []

        def add(
            kind: InterferenceKind,
            severity: InterferenceSeverity,
            detail: str,
        ) -> None:
            found.append(Interference(kind=kind, severity=severity, detail=detail))

        if not browser_connected:
            add(
                InterferenceKind.BROWSER_DISCONNECTED,
                InterferenceSeverity.STOP,
                "browser connection is no longer available",
            )
        if not engine_ready:
            add(
                InterferenceKind.ENGINE_CRASH,
                InterferenceSeverity.STOP,
                "engine is not ready",
            )
        if tab_id != baseline.tab_id:
            add(
                InterferenceKind.TAB_CHANGED,
                InterferenceSeverity.PAUSE,
                "selected tab changed",
            )
        if url != baseline.url:
            add(
                InterferenceKind.PAGE_NAVIGATED,
                InterferenceSeverity.PAUSE,
                "page URL changed",
            )
        if (viewport_width, viewport_height) != (
            baseline.viewport_width,
            baseline.viewport_height,
        ) or abs(device_scale_factor - baseline.device_scale_factor) > 0.01:
            add(
                InterferenceKind.ZOOM_CHANGED,
                InterferenceSeverity.PAUSE,
                "browser viewport or zoom changed",
            )
        if calibration_id != baseline.calibration_id:
            add(
                InterferenceKind.CALIBRATION_STALE,
                InterferenceSeverity.PAUSE,
                "calibration changed or disappeared",
            )
        if monitor_id != baseline.monitor_id:
            add(
                InterferenceKind.MONITOR_CHANGED,
                InterferenceSeverity.PAUSE,
                "board monitor changed",
            )
        if (
            during_execution
            and cursor is not None
            and expected_cursor is not None
            and (
                abs(cursor[0] - expected_cursor[0]) > 5
                or abs(cursor[1] - expected_cursor[1]) > 5
            )
        ):
            add(
                InterferenceKind.MOUSE_MOVED,
                InterferenceSeverity.WARNING,
                "cursor moved away from the last controlled point during execution",
            )
        return tuple(found)


def position_status_from_completeness(value: str) -> PositionStatus:
    mapping = {
        "COMPLETE": PositionStatus.VALID,
        "INCOMPLETE": PositionStatus.INCOMPLETE,
        "POSITION_DESYNC": PositionStatus.POSITION_DESYNC,
        "INVALID": PositionStatus.UNKNOWN,
    }
    return mapping.get(value, PositionStatus.UNKNOWN)
