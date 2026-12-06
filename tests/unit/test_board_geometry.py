"""Board geometry and coordinate math tests."""

from __future__ import annotations

import numpy as np
import pytest

from chess_ai.perception.board_geometry import BoardGeometry

SQUARES = [chr(ord("a") + file) + str(rank) for file in range(8) for rank in range(1, 9)]


def test_white_orientation_places_rank_eight_on_top() -> None:
    geometry = BoardGeometry(left=100, top=50, width=400, height=400)
    assert geometry.square_rect("a8") == (100, 50, 50, 50)
    assert geometry.square_rect("a1") == (100, 400, 50, 50)
    assert geometry.square_rect("h1") == (450, 400, 50, 50)
    assert geometry.square_center("a1") == (125, 425)


def test_black_orientation_rotates_the_board() -> None:
    geometry = BoardGeometry(left=100, top=50, width=400, height=400, orientation="black")
    assert geometry.square_rect("a1") == (450, 50, 50, 50)
    assert geometry.square_rect("a8") == (450, 400, 50, 50)
    assert geometry.square_rect("h8") == (100, 400, 50, 50)


@pytest.mark.parametrize("orientation", ["white", "black"])
def test_every_square_round_trips_through_screen_coordinates(orientation: str) -> None:
    geometry = BoardGeometry(
        left=17,
        top=23,
        width=407,
        height=411,
        orientation=orientation,  # type: ignore[arg-type]
    )
    for square in SQUARES:
        center = geometry.square_center(square)
        assert geometry.screen_to_square(*center) == square


def test_points_outside_the_board_are_rejected() -> None:
    geometry = BoardGeometry(left=10, top=10, width=400, height=400)
    assert geometry.screen_to_square(9, 10) is None
    assert geometry.screen_to_square(410, 10) is None
    assert geometry.screen_to_square(10, 9) is None
    assert geometry.screen_to_square(10, 410) is None


def test_square_names_are_validated() -> None:
    geometry = BoardGeometry(left=0, top=0, width=400, height=400)
    for bad in ("a9", "i1", "", "e4x"):
        with pytest.raises(ValueError):
            geometry.square_rect(bad)


def test_invalid_dimensions_and_orientation_raise() -> None:
    with pytest.raises(ValueError):
        BoardGeometry(left=0, top=0, width=0, height=400)
    with pytest.raises(ValueError):
        BoardGeometry(left=0, top=0, width=400, height=400, orientation="sideways")  # type: ignore[arg-type]


def test_overlay_preserves_shape_and_does_not_mutate_input() -> None:
    image = np.zeros((500, 500, 3), dtype=np.uint8)
    original = image.copy()
    geometry = BoardGeometry(left=50, top=50, width=400, height=400)
    overlay = geometry.overlay(image)
    assert overlay.shape == image.shape
    assert np.array_equal(image, original)
    assert not np.array_equal(overlay, image)


def test_inset_center_moves_inside_the_square() -> None:
    geometry = BoardGeometry(left=0, top=0, width=400, height=400)
    center = geometry.center_with_inset("a1", 0.5)
    inset = geometry.center_with_inset("a1", 0.7)
    assert center == (25, 375)
    assert inset[0] > center[0]
    assert inset[1] > center[1]
