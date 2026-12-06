"""Validate an 8x8 checkerboard grid using sampled square backgrounds."""

from __future__ import annotations

import numpy as np

from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.perception_models import BoardTheme, GridValidation, SquareSample


class SquareDetector:
    def __init__(self, theme: BoardTheme) -> None:
        self._theme = theme

    def sample_square(
        self,
        image: np.ndarray,
        geometry: BoardGeometry,
        square: str,
    ) -> SquareSample:
        left, top, width, height = geometry.square_rect(square)
        inset_x = max(3, int(width * 0.12))
        inset_y = max(3, int(height * 0.12))
        patch = 4
        points = (
            (left + inset_x, top + inset_y),
            (left + width - inset_x - patch, top + inset_y),
            (left + inset_x, top + height - inset_y - patch),
            (left + width - inset_x - patch, top + height - inset_y - patch),
        )
        colors: list[np.ndarray] = []
        for x, y in points:
            sample = image[max(0, y) : y + patch, max(0, x) : x + patch]
            if sample.size:
                colors.append(sample.reshape(-1, sample.shape[-1]))
        if not colors:
            color = (0, 0, 0)
        else:
            stacked = np.concatenate(colors, axis=0)
            median = np.median(stacked, axis=0).astype(int)
            color = (int(median[0]), int(median[1]), int(median[2]))
        file_index = ord(square[0]) - ord("a")
        rank = int(square[1])
        return SquareSample(
            square=square,
            rect=(left, top, width, height),
            background_bgr=color,
            light=(file_index + rank) % 2 == 0,
        )

    def validate(self, image: np.ndarray, geometry: BoardGeometry) -> GridValidation:
        samples: dict[str, SquareSample] = {}
        warnings: list[str] = []
        light_rgb = np.array(self._theme.light_rgb, dtype=np.float32)
        dark_rgb = np.array(self._theme.dark_rgb, dtype=np.float32)
        matched = 0
        for file_index in range(8):
            for rank in range(1, 9):
                square = chr(ord("a") + file_index) + str(rank)
                sample = self.sample_square(image, geometry, square)
                samples[square] = sample
                bgr = np.array(sample.background_bgr, dtype=np.float32)
                rgb = bgr[::-1]
                dist_light = float(np.linalg.norm(rgb - light_rgb))
                dist_dark = float(np.linalg.norm(rgb - dark_rgb))
                classified_light = dist_light <= dist_dark
                if classified_light == sample.light:
                    matched += 1

        horizontal_total = horizontal_diff = 0
        vertical_total = vertical_diff = 0
        for file_index in range(7):
            for rank in range(1, 9):
                left = samples[chr(ord("a") + file_index) + str(rank)]
                right = samples[chr(ord("a") + file_index + 1) + str(rank)]
                horizontal_total += 1
                if _distance(left.background_bgr, right.background_bgr) >= 35:
                    horizontal_diff += 1
        for file_index in range(8):
            for rank in range(1, 8):
                top = samples[chr(ord("a") + file_index) + str(rank)]
                bottom = samples[chr(ord("a") + file_index) + str(rank + 1)]
                vertical_total += 1
                if _distance(top.background_bgr, bottom.background_bgr) >= 35:
                    vertical_diff += 1

        color_ratio = matched / 64.0
        horizontal_ratio = horizontal_diff / max(1, horizontal_total)
        vertical_ratio = vertical_diff / max(1, vertical_total)
        if geometry.square_width < 24 or geometry.square_height < 24:
            warnings.append("squares_too_small")
        if color_ratio < 0.85:
            warnings.append("theme_color_mismatch")
        if horizontal_ratio < 0.75:
            warnings.append("horizontal_grid_contrast_low")
        if vertical_ratio < 0.75:
            warnings.append("vertical_grid_contrast_low")
        valid = (
            color_ratio >= 0.85
            and horizontal_ratio >= 0.75
            and vertical_ratio >= 0.75
            and geometry.square_width >= 24
            and geometry.square_height >= 24
        )
        return GridValidation(
            valid=valid,
            horizontal_contrast_ratio=round(horizontal_ratio, 4),
            vertical_contrast_ratio=round(vertical_ratio, 4),
            color_match_ratio=round(color_ratio, 4),
            square_size=round((geometry.square_width + geometry.square_height) / 2, 3),
            warnings=tuple(warnings),
        )


def _distance(left: tuple[int, int, int], right: tuple[int, int, int]) -> float:
    return float(
        np.linalg.norm(
            np.array(left, dtype=np.float32) - np.array(right, dtype=np.float32)
        )
    )


def sample_squares(
    image: np.ndarray,
    geometry: BoardGeometry,
    theme: BoardTheme,
) -> dict[str, SquareSample]:
    detector = SquareDetector(theme)
    return {
        square: detector.sample_square(image, geometry, square)
        for file_index in range(8)
        for rank in range(1, 9)
        for square in (chr(ord("a") + file_index) + str(rank),)
    }
