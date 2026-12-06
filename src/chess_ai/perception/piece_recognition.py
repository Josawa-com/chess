"""Recognize pieces on all 64 squares of a detected board."""

from __future__ import annotations

import numpy as np

from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.perception_models import (
    BoardTheme,
    PerceptionStatus,
    RecognizedPiece,
    VisualBoard,
)
from chess_ai.perception.piece_classifier import PieceClassifier
from chess_ai.perception.square_detector import SquareDetector


class PieceRecognizer:
    def __init__(
        self,
        theme: BoardTheme | None = None,
        classifier: PieceClassifier | None = None,
        *,
        confidence_threshold: float = 0.48,
        minimum_board_confidence: float = 0.45,
    ) -> None:
        self._theme = theme or BoardTheme()
        self._classifier = classifier or PieceClassifier(
            confidence_threshold=confidence_threshold
        )
        self._square_detector = SquareDetector(self._theme)
        self._minimum = minimum_board_confidence

    def recognize(self, image: np.ndarray, geometry: BoardGeometry) -> VisualBoard:
        pieces: dict[str, str] = {}
        confidences: dict[str, float] = {}
        unknown: list[str] = []
        low: list[str] = []
        results: list[RecognizedPiece] = []
        for file_index in range(8):
            for rank in range(1, 9):
                square = chr(ord("a") + file_index) + str(rank)
                sample = self._square_detector.sample_square(image, geometry, square)
                result = self._classifier.classify(image, sample)
                results.append(result)
                confidences[square] = result.confidence
                if result.piece == ".":
                    continue
                if result.piece == "?":
                    unknown.append(square)
                    continue
                pieces[square] = result.piece
                if result.status == "LOW_CONFIDENCE":
                    low.append(square)
        average = float(np.mean([item.confidence for item in results])) if results else 0.0
        if unknown or low or average < self._minimum:
            status = PerceptionStatus.LOW_CONFIDENCE
        else:
            status = PerceptionStatus.VALID
        return VisualBoard(
            bbox=(geometry.left, geometry.top, geometry.width, geometry.height),
            orientation=geometry.orientation,
            piece_map=pieces,
            square_confidences=confidences,
            unknown_squares=unknown,
            low_confidence_squares=low,
            status=status,
            confidence=round(average, 4),
            theme=self._theme.name,
            monitor_id=geometry.monitor_id,
            warnings=tuple(
                (["unknown_piece_squares"] if unknown else [])
                + (["low_confidence_squares"] if low else [])
            ),
        )
