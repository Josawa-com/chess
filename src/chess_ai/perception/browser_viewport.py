"""Read browser viewport and board CSS metrics through Playwright."""

from __future__ import annotations

from typing import Any

from chess_ai.execution.mouse_models import ViewportMetrics
from chess_ai.perception.calibration_models import ViewportSnapshot

_VIEWPORT_SCRIPT = r"""
() => {
  const root = document.querySelector('[data-chess-fixture="local"]');
  const rect = root ? root.getBoundingClientRect() : null;
  return {
    screenX: window.screenX,
    screenY: window.screenY,
    outerWidth: window.outerWidth,
    outerHeight: window.outerHeight,
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
    deviceScaleFactor: window.devicePixelRatio || 1,
    scrollX: window.scrollX,
    scrollY: window.scrollY,
    boardCssBbox: rect ? [rect.left, rect.top, rect.width, rect.height] : null,
  };
}
"""


async def read_viewport_metrics(page: Any) -> ViewportMetrics:
    raw = await page.evaluate(_VIEWPORT_SCRIPT)
    if not isinstance(raw, dict):
        return ViewportMetrics()
    bbox = raw.get("boardCssBbox")
    board_bbox = (
        tuple(float(value) for value in bbox)
        if isinstance(bbox, list) and len(bbox) == 4
        else None
    )
    return ViewportMetrics(
        screen_x=float(raw.get("screenX") or 0),
        screen_y=float(raw.get("screenY") or 0),
        outer_width=float(raw.get("outerWidth") or 0),
        outer_height=float(raw.get("outerHeight") or 0),
        inner_width=float(raw.get("innerWidth") or 0),
        inner_height=float(raw.get("innerHeight") or 0),
        device_scale_factor=float(raw.get("deviceScaleFactor") or 1),
        scroll_x=float(raw.get("scrollX") or 0),
        scroll_y=float(raw.get("scrollY") or 0),
        board_css_bbox=board_bbox,  # type: ignore[arg-type]
    )


def viewport_snapshot(metrics: ViewportMetrics) -> ViewportSnapshot:
    return ViewportSnapshot(
        width=int(metrics.inner_width),
        height=int(metrics.inner_height),
        device_scale_factor=metrics.device_scale_factor,
        screen_x=metrics.screen_x,
        screen_y=metrics.screen_y,
        scroll_x=int(metrics.scroll_x),
        scroll_y=int(metrics.scroll_y),
        board_css_bbox=metrics.board_css_bbox,
    )
