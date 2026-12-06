"""Detect an axis-aligned 8x8 chessboard in a screenshot."""

from __future__ import annotations

import cv2
import numpy as np

from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.perception_models import (
    BoardDetection,
    BoardTheme,
    GridValidation,
    PerceptionStatus,
)
from chess_ai.perception.square_detector import SquareDetector


class BoardDetector:
    def __init__(
        self,
        theme: BoardTheme | None = None,
        *,
        confidence_threshold: float = 0.75,
        min_board_pixels: int = 180,
    ) -> None:
        self._theme = theme or BoardTheme()
        self._confidence_threshold = confidence_threshold
        self._min_board_pixels = min_board_pixels

    @property
    def theme(self) -> BoardTheme:
        return self._theme

    def detect(
        self,
        image: np.ndarray,
        *,
        orientation: str = "white",
        monitor_id: str | None = None,
        dpi_scale: float = 1.0,
    ) -> BoardDetection:
        if image is None or image.size == 0:
            return BoardDetection(
                detected=False,
                status=PerceptionStatus.BOARD_NOT_DETECTED,
                monitor_id=monitor_id,
                theme=self._theme.name,
                warnings=("empty_image",),
            )
        mask = self._color_mask(image)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[
            tuple[float, float, BoardGeometry, GridValidation, tuple[int, int, int, int]]
        ] = []
        for contour in contours:
            left, top, width, height = cv2.boundingRect(contour)
            if width < self._min_board_pixels or height < self._min_board_pixels:
                continue
            ratio = width / max(1, height)
            if ratio < 0.75 or ratio > 1.25:
                continue
            if width * height > image.shape[0] * image.shape[1] * 0.9:
                continue
            variants = (
                (left, top, width, height),
                (left, top, width - 1, height - 1),
                (left + 1, top + 1, width - 2, height - 2),
                (left, top, width - 2, height - 2),
            )
            for vleft, vtop, vwidth, vheight in variants:
                if vwidth < self._min_board_pixels or vheight < self._min_board_pixels:
                    continue
                geometry = BoardGeometry(
                    left=vleft,
                    top=vtop,
                    width=vwidth,
                    height=vheight,
                    orientation="white" if orientation == "white" else "black",
                    monitor_id=monitor_id,
                    dpi_scale=dpi_scale,
                )
                grid = SquareDetector(self._theme).validate(image, geometry)
                if not grid.valid:
                    continue
                confidence = (
                    0.55 * grid.color_match_ratio
                    + 0.25 * grid.horizontal_contrast_ratio
                    + 0.20 * grid.vertical_contrast_ratio
                )
                fractional = abs(round(grid.square_size) - grid.square_size)
                candidates.append(
                    (
                        confidence,
                        -fractional,
                        geometry,
                        grid,
                        (vleft, vtop, vwidth, vheight),
                    )
                )

        if not candidates:
            return BoardDetection(
                detected=False,
                status=PerceptionStatus.BOARD_NOT_DETECTED,
                monitor_id=monitor_id,
                theme=self._theme.name,
                candidates=len(contours),
                warnings=("no_valid_8x8_grid",),
            )
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        confidence, _fractional, geometry, grid, bbox = candidates[0]
        detected = confidence >= self._confidence_threshold
        return BoardDetection(
            detected=detected,
            status=PerceptionStatus.VALID if detected else PerceptionStatus.LOW_CONFIDENCE,
            bbox=bbox,
            corners=geometry.corners,
            confidence=round(confidence, 4),
            square_width=round(geometry.square_width, 3),
            square_height=round(geometry.square_height, 3),
            monitor_id=monitor_id,
            theme=self._theme.name,
            grid=grid,
            candidates=len(contours),
            warnings=() if detected else ("confidence_below_threshold",),
        )

    def detect_overlay(
        self,
        image: np.ndarray,
        *,
        orientation: str = "white",
        monitor_id: str | None = None,
    ) -> tuple[BoardDetection, np.ndarray]:
        detection = self.detect(
            image,
            orientation=orientation,
            monitor_id=monitor_id,
        )
        if detection.bbox is None:
            return detection, image.copy()
        left, top, width, height = detection.bbox
        geometry = BoardGeometry(
            left,
            top,
            width,
            height,
            orientation="white" if orientation == "white" else "black",
        )
        return detection, geometry.overlay(image)

    def _color_mask(self, image: np.ndarray) -> np.ndarray:
        rgb = image[:, :, ::-1].astype(np.int16)
        light = np.array(self._theme.light_rgb, dtype=np.int16)
        dark = np.array(self._theme.dark_rgb, dtype=np.int16)
        tolerance = self._theme.color_tolerance
        dist_light = np.max(np.abs(rgb - light), axis=2)
        dist_dark = np.max(np.abs(rgb - dark), axis=2)
        mask = ((dist_light <= tolerance) | (dist_dark <= tolerance)).astype(np.uint8) * 255
        return mask
