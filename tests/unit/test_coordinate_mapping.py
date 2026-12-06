"""Square/screen and browser viewport coordinate mapping tests."""

from __future__ import annotations

import pytest

from chess_ai.execution.coordinate_mapper import ScreenCoordinateMapper, ViewportMapper
from chess_ai.execution.mouse_models import MousePoint, ViewportMetrics, WindowMetrics
from chess_ai.perception.calibration_models import Calibration
from tests.perception_support import monitor


def _calibration(
    *,
    left: int = 40,
    top: int = 30,
    monitor_left: int = 0,
    monitor_top: int = 0,
    orientation: str = "white",
) -> Calibration:
    return Calibration(
        calibration_id="cal_test",
        bbox=(left, top, 400, 400),
        corners=((left, top), (left + 400, top), (left + 400, top + 400), (left, top + 400)),
        square_width=50.0,
        square_height=50.0,
        orientation=orientation,  # type: ignore[arg-type]
        monitor_id="\\\\.\\DISPLAY1",
        monitor_left=monitor_left,
        monitor_top=monitor_top,
        dpi_scale=1.0,
        screenshot_width=1536,
        screenshot_height=864,
    )


def test_white_square_centers_map_to_the_physical_screen() -> None:
    mapper = ScreenCoordinateMapper(_calibration())
    assert mapper.square_center("a1").point == MousePoint(x=65, y=405)
    assert mapper.square_center("a8").point == MousePoint(x=65, y=55)
    assert mapper.square_center("h1").point == MousePoint(x=415, y=405)
    assert mapper.square_center("h8").point == MousePoint(x=415, y=55)


def test_black_square_centers_are_rotated() -> None:
    mapper = ScreenCoordinateMapper(_calibration(orientation="black"))
    assert mapper.square_center("a1").point == MousePoint(x=415, y=55)
    assert mapper.square_center("h8").point == MousePoint(x=65, y=405)


def test_secondary_monitor_origin_is_added() -> None:
    mapper = ScreenCoordinateMapper(
        _calibration(monitor_left=1920, monitor_top=120)
    )
    assert mapper.square_center("a1").point == MousePoint(x=1985, y=525)
    assert mapper.board_center() == MousePoint(x=2160, y=350)


def test_square_center_round_trips_through_point_to_square() -> None:
    mapper = ScreenCoordinateMapper(_calibration(monitor_left=100, monitor_top=50))
    for square in ("a1", "b2", "e4", "h8"):
        point = mapper.square_center(square).point
        assert point is not None
        assert mapper.point_to_square(point) == square


def test_mapped_point_outside_monitor_is_rejected() -> None:
    mapper = ScreenCoordinateMapper(
        _calibration(left=1450, top=30, monitor_left=0, monitor_top=0)
    )
    result = mapper.square_center("h1", monitor=monitor(width=1536, height=864))
    assert result.valid is False
    assert result.reason == "mapped_point_outside_monitor"


def test_invalid_square_is_reported_not_raised() -> None:
    mapper = ScreenCoordinateMapper(_calibration())
    result = mapper.square_center("z9")
    assert result.valid is False
    assert "invalid square" in result.reason


def test_viewport_origin_accounts_for_browser_chrome() -> None:
    metrics = ViewportMetrics(
        screen_x=100,
        screen_y=80,
        outer_width=520,
        outer_height=780,
        inner_width=500,
        inner_height=740,
        device_scale_factor=1.0,
    )
    assert metrics.border_px == 10
    assert metrics.viewport_origin == (110, 110)
    assert metrics.viewport_to_screen(0, 0) == (110, 110)
    assert metrics.viewport_to_screen(10, 50) == (120, 160)


def test_viewport_mapper_scales_css_to_device_pixels() -> None:
    metrics = ViewportMetrics(
        screen_x=0,
        screen_y=0,
        outer_width=600,
        outer_height=900,
        inner_width=600,
        inner_height=800,
        device_scale_factor=1.5,
        board_css_bbox=(10.0, 20.0, 400.0, 400.0),
    )
    mapper = ViewportMapper(metrics)
    assert mapper.viewport_to_screen(10, 20).point == MousePoint(x=15, y=130)
    bbox = mapper.board_screen_bbox()
    assert bbox is not None
    assert bbox[2:] == (600, 600)


def test_viewport_mapper_uses_window_origin_when_browser_reports_zero() -> None:
    browser = ViewportMetrics(
        screen_x=0,
        screen_y=0,
        outer_width=500,
        outer_height=740,
        inner_width=500,
        inner_height=700,
    )
    window = WindowMetrics(
        hwnd=1,
        pid=2,
        left=120,
        top=90,
        width=500,
        height=740,
        client_left=120,
        client_top=90,
        client_width=500,
        client_height=700,
        client_origin_screen=(120, 130),
    )
    merged = ViewportMapper.from_window_metrics(window, browser)
    assert merged.screen_x == 120
    assert merged.screen_y == 90


@pytest.mark.parametrize(
    ("width", "height", "left", "top"),
    [(400, 400, 0, 0), (400, 400, 40, 30), (800, 800, 1920, 0)],
)
def test_board_center_is_inside_the_board(
    width: int,
    height: int,
    left: int,
    top: int,
) -> None:
    calibration = Calibration(
        calibration_id="cal_test",
        bbox=(left, top, width, height),
        corners=(),
        square_width=width / 8,
        square_height=height / 8,
        orientation="white",
        screenshot_width=3840,
        screenshot_height=1080,
    )
    center = ScreenCoordinateMapper(calibration).board_center()
    assert left <= center.x < left + width
    assert top <= center.y < top + height
