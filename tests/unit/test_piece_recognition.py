"""Piece recognition tests using local standard templates."""

from __future__ import annotations

import numpy as np
import pytest

from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.perception_models import BoardTheme, PerceptionStatus
from chess_ai.perception.piece_classifier import PieceClassifier, background_for_square
from chess_ai.perception.piece_recognition import PieceRecognizer
from chess_ai.perception.square_detector import SquareDetector
from tests.perception_support import (
    STANDARD_THEME,
    STARTING_PIECES,
    make_board_image,
)

ALL_TWELVE = {
    "a1": "wK",
    "b1": "wQ",
    "c1": "wR",
    "d1": "wB",
    "e1": "wN",
    "f1": "wP",
    "a8": "bK",
    "b8": "bQ",
    "c8": "bR",
    "d8": "bB",
    "e8": "bN",
    "f8": "bP",
}


def _geometry() -> BoardGeometry:
    return BoardGeometry(left=50, top=50, width=400, height=400)


def test_all_twelve_piece_types_are_recognized() -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
        pieces=ALL_TWELVE,
    )
    result = PieceRecognizer(STANDARD_THEME).recognize(image, _geometry())
    assert result.status is PerceptionStatus.VALID
    assert result.piece_map == ALL_TWELVE
    assert result.unknown_squares == []
    assert result.low_confidence_squares == []
    assert result.confidence > 0.8


def test_empty_squares_are_not_classified_as_pieces() -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
    )
    result = PieceRecognizer(STANDARD_THEME).recognize(image, _geometry())
    assert result.piece_map == {}
    assert result.unknown_squares == []
    assert result.status is PerceptionStatus.VALID
    assert result.confidence == 1.0


def test_starting_position_is_recognized_on_white_and_black_orientation() -> None:
    for orientation in ("white", "black"):
        image = make_board_image(
            left=50,
            top=50,
            canvas_width=500,
            canvas_height=500,
            pieces=STARTING_PIECES,
            orientation=orientation,  # type: ignore[arg-type]
        )
        geometry = BoardGeometry(left=50, top=50, width=400, height=400, orientation=orientation)  # type: ignore[arg-type]
        result = PieceRecognizer(STANDARD_THEME).recognize(image, geometry)
        assert result.piece_map == STARTING_PIECES


def test_a_custom_theme_is_supported() -> None:
    green = BoardTheme.from_hex(name="green", light="#eeeed2", dark="#769656")
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
        pieces=ALL_TWELVE,
        theme=green,
    )
    result = PieceRecognizer(green).recognize(image, _geometry())
    assert result.piece_map == ALL_TWELVE
    assert result.theme == "green"


def test_occluded_piece_is_flagged_low_confidence() -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
        pieces={"e4": "wN"},
    )
    left, top, width, height = _geometry().square_rect("e4")
    image[top + 8 : top + height - 8, left + 8 : left + width - 8] = (0, 0, 0)
    result = PieceRecognizer(STANDARD_THEME).recognize(image, _geometry())
    assert "e4" in result.low_confidence_squares
    assert "low_confidence_squares" in result.warnings


def test_unknown_piece_can_be_reported_with_a_strict_threshold() -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
        pieces={"e4": "wN"},
    )
    recognizer = PieceRecognizer(
        STANDARD_THEME,
        confidence_threshold=0.995,
        minimum_board_confidence=0.995,
    )
    result = recognizer.recognize(image, _geometry())
    assert result.status is PerceptionStatus.LOW_CONFIDENCE
    assert "e4" in result.unknown_squares
    assert "e4" not in result.piece_map


def test_classifier_empty_threshold_respects_square_background() -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
    )
    detector = SquareDetector(STANDARD_THEME)
    sample = detector.sample_square(image, _geometry(), "e4")
    classified = PieceClassifier().classify(image, sample)
    assert classified.piece == "."
    assert classified.status == "EMPTY"


def test_background_for_square_returns_bgr_theme_colors() -> None:
    assert background_for_square(STANDARD_THEME, True) == (181, 217, 240)
    assert background_for_square(STANDARD_THEME, False) == (99, 136, 181)


def test_noise_is_not_silently_accepted_as_a_confident_piece() -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
    )
    left, top, width, height = _geometry().square_rect("d5")
    rng = np.random.default_rng(7)
    patch = rng.integers(0, 2, (18, 18, 3), dtype=np.uint8) * 255
    image[top + 16 : top + 34, left + 16 : left + 34] = patch
    result = PieceRecognizer(STANDARD_THEME).recognize(image, _geometry())
    assert "d5" in result.low_confidence_squares or "d5" in result.unknown_squares


@pytest.mark.parametrize("square", ["a1", "e4", "h8"])
def test_recognized_piece_confidence_is_recorded_for_every_square(square: str) -> None:
    image = make_board_image(
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
        pieces={square: "wK"},
    )
    result = PieceRecognizer(STANDARD_THEME).recognize(image, _geometry())
    assert square in result.square_confidences
    assert result.piece_map[square] == "wK"
