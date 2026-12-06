"""Square-to-screen and browser-viewport-to-screen coordinate mapping."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from chess_ai.execution.mouse_models import MousePoint, ViewportMetrics, WindowMetrics
from chess_ai.perception.calibration_models import Calibration
from chess_ai.perception.perception_models import MonitorInfo


class CoordinateMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    square: str | None = None
    point: MousePoint | None = None
    reason: str = ""


class ScreenCoordinateMapper:
    def __init__(self, calibration: Calibration) -> None:
        self._calibration = calibration

    @property
    def calibration(self) -> Calibration:
        return self._calibration

    def square_center(
        self,
        square: str,
        *,
        inset: float = 0.5,
        monitor: MonitorInfo | None = None,
    ) -> CoordinateMapping:
        try:
            geometry = self._calibration.geometry(screen=True)
            point = geometry.center_with_inset(square, inset)
        except Exception as exc:
            return CoordinateMapping(valid=False, square=square, reason=str(exc))
        if monitor is not None and not (
            monitor.left <= point[0] < monitor.left + monitor.width
            and monitor.top <= point[1] < monitor.top + monitor.height
        ):
            return CoordinateMapping(
                valid=False,
                square=square,
                point=MousePoint(x=point[0], y=point[1]),
                reason="mapped_point_outside_monitor",
            )
        return CoordinateMapping(
            valid=True,
            square=square,
            point=MousePoint(x=point[0], y=point[1]),
            reason="ok",
        )

    def point_to_square(self, point: MousePoint) -> str | None:
        return self._calibration.geometry(screen=True).screen_to_square(
            point.x,
            point.y,
        )

    def board_center(self) -> MousePoint:
        left, top, width, height = self._calibration.bbox
        return MousePoint(
            x=self._calibration.monitor_left + left + width // 2,
            y=self._calibration.monitor_top + top + height // 2,
        )


class ViewportMapper:
    """Map browser CSS viewport coordinates to physical screen coordinates."""

    def __init__(self, metrics: ViewportMetrics) -> None:
        self._metrics = metrics

    def viewport_to_screen(self, css_x: float, css_y: float) -> CoordinateMapping:
        x, y = self._metrics.viewport_to_screen(css_x, css_y)
        return CoordinateMapping(valid=True, point=MousePoint(x=x, y=y), reason="ok")

    def board_screen_bbox(self) -> tuple[int, int, int, int] | None:
        if self._metrics.board_css_bbox is None:
            return None
        left, top, width, height = self._metrics.board_css_bbox
        x1, y1 = self._metrics.viewport_to_screen(left, top)
        x2, y2 = self._metrics.viewport_to_screen(left + width, top + height)
        return x1, y1, x2 - x1, y2 - y1

    @classmethod
    def from_window_metrics(
        cls,
        metrics: WindowMetrics,
        browser: ViewportMetrics,
    ) -> ViewportMetrics:
        """Blend Win32 client origin with browser metrics when available."""
        if browser.screen_x == 0 and browser.screen_y == 0:
            return browser.model_copy(
                update={
                    "screen_x": metrics.left,
                    "screen_y": metrics.top,
                }
            )
        return browser
