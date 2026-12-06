"""OpenCV board detection tests on locally generated screenshots."""

from __future__ import annotations

import numpy as np
import pytest

from chess_ai.perception.board_detector import BoardDetector
from chess_ai.perception.perception_models import BoardTheme, PerceptionStatus
from tests.perception_support import STANDARD_THEME, make_board_image


def _assert_bbox_close(
    actual: tuple[int, int, int, int] | None,
    expected: tuple[int, int, int, int],
    tolerance: int = 2,
) -> None:
    assert actual is not None
    assert all(abs(a - b) <= tolerance for a, b in zip(actual, expected, strict=True))


def test_detects_standard_board_and_exposes_square_size() -> None:
    detection = BoardDetector(STANDARD_THEME).detect(
        make_board_image(width=400, height=400, left=40, top=30)
    )
    assert detection.detected is True
    assert detection.status is PerceptionStatus.VALID
    _assert_bbox_close(detection.bbox, (40, 30, 400, 400))
    assert detection.square_width == 50.0
    assert detection.square_height == 50.0
    assert detection.grid is not None
    assert detection.grid.valid is True
    assert detection.confidence > 0.95


@pytest.mark.parametrize(
    ("size", "left", "top", "orientation"),
    [
        (480, 100, 80, "white"),
        (320, 17, 23, "black"),
        (400, 60, 60, "black"),
    ],
)
def test_detects_scaled_and_shifted_boards(
    size: int,
    left: int,
    top: int,
    orientation: str,
) -> None:
    image = make_board_image(
        width=size,
        height=size,
        left=left,
        top=top,
        canvas_width=left * 2 + size + 80,
        canvas_height=top * 2 + size + 60,
        orientation=orientation,  # type: ignore[arg-type]
    )
    detection = BoardDetector(STANDARD_THEME).detect(image, orientation=orientation)
    assert detection.detected is True
    _assert_bbox_close(detection.bbox, (left, top, size, size))


def test_detects_board_inside_a_bordered_application_frame() -> None:
    image = make_board_image(
        width=400,
        height=400,
        left=50,
        top=50,
        canvas_width=560,
        canvas_height=560,
    )
    image[40:520, 40:44] = (30, 30, 30)
    image[40:520, 516:520] = (30, 30, 30)
    image[40:44, 40:520] = (30, 30, 30)
    image[516:520, 40:520] = (30, 30, 30)
    detection = BoardDetector(STANDARD_THEME).detect(image)
    assert detection.detected is True
    _assert_bbox_close(detection.bbox, (50, 50, 400, 400))


def test_blank_screen_is_not_a_board() -> None:
    detection = BoardDetector(STANDARD_THEME).detect(
        np.full((600, 800, 3), 250, dtype=np.uint8)
    )
    assert detection.detected is False
    assert detection.status is PerceptionStatus.BOARD_NOT_DETECTED
    assert detection.bbox is None
    assert "no_valid_8x8_grid" in detection.warnings


def test_empty_image_is_reported_explicitly() -> None:
    detection = BoardDetector(STANDARD_THEME).detect(
        np.zeros((0, 0, 3), dtype=np.uint8)
    )
    assert detection.detected is False
    assert "empty_image" in detection.warnings


def test_other_theme_is_not_silently_accepted() -> None:
    image = make_board_image(width=400, height=400, left=40, top=30)
    other = BoardTheme.from_hex(
        name="green",
        light="#eeeed2",
        dark="#769656",
    )
    detection = BoardDetector(other).detect(image)
    assert detection.detected is False


def test_full_bleed_board_is_rejected_as_unsafe_geometry() -> None:
    """A board touching every screenshot edge is likely a false positive."""

    image = make_board_image(width=400, height=400, left=0, top=0)
    detection = BoardDetector(STANDARD_THEME).detect(image)
    assert detection.detected is False


def test_detect_overlay_returns_an_image() -> None:
    image = make_board_image(width=400, height=400, left=40, top=30)
    detection, overlay = BoardDetector(STANDARD_THEME).detect_overlay(image)
    assert detection.detected is True
    assert overlay.shape == image.shape
