"""Axis-aligned 8x8 board geometry and square-to-screen mapping."""

from __future__ import annotations

import re
from dataclasses import dataclass

import cv2
import numpy as np

from chess_ai.perception.perception_models import Orientation

_SQUARE = re.compile(r"^[a-h][1-8]$")


@dataclass(frozen=True, slots=True)
class BoardGeometry:
    left: int
    top: int
    width: int
    height: int
    orientation: Orientation = "white"
    monitor_id: str | None = None
    dpi_scale: float = 1.0

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("board width and height must be positive")
        if self.orientation not in ("white", "black"):
            raise ValueError("orientation must be white or black")

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    @property
    def square_width(self) -> float:
        return self.width / 8.0

    @property
    def square_height(self) -> float:
        return self.height / 8.0

    @property
    def corners(self) -> tuple[tuple[int, int], ...]:
        return (
            (self.left, self.top),
            (self.right, self.top),
            (self.right, self.bottom),
            (self.left, self.bottom),
        )

    def square_rect(self, square: str) -> tuple[int, int, int, int]:
        if not _SQUARE.fullmatch(square):
            raise ValueError(f"invalid square: {square}")
        file_index = ord(square[0]) - ord("a")
        rank = int(square[1])
        if self.orientation == "white":
            col = file_index
            row = 8 - rank
        else:
            col = 7 - file_index
            row = rank - 1
        left = int(round(self.left + col * self.square_width))
        top = int(round(self.top + row * self.square_height))
        right = int(round(self.left + (col + 1) * self.square_width))
        bottom = int(round(self.top + (row + 1) * self.square_height))
        return left, top, max(1, right - left), max(1, bottom - top)

    def square_center(self, square: str) -> tuple[int, int]:
        left, top, width, height = self.square_rect(square)
        return left + width // 2, top + height // 2

    def center_with_inset(self, square: str, fraction: float = 0.5) -> tuple[int, int]:
        left, top, width, height = self.square_rect(square)
        return int(round(left + width * fraction)), int(round(top + height * fraction))

    def screen_to_square(self, x: int, y: int) -> str | None:
        if not (self.left <= x < self.right and self.top <= y < self.bottom):
            return None
        col = min(7, max(0, int((x - self.left) / self.square_width)))
        row = min(7, max(0, int((y - self.top) / self.square_height)))
        if self.orientation == "white":
            file_index = col
            rank = 8 - row
        else:
            file_index = 7 - col
            rank = row + 1
        return chr(ord("a") + file_index) + str(rank)

    def with_orientation(self, orientation: Orientation) -> BoardGeometry:
        return BoardGeometry(
            left=self.left,
            top=self.top,
            width=self.width,
            height=self.height,
            orientation=orientation,
            monitor_id=self.monitor_id,
            dpi_scale=self.dpi_scale,
        )

    def overlay(self, image: np.ndarray, *, labels: bool = True) -> np.ndarray:
        canvas = image.copy()
        for rank in range(8):
            for file_index in range(8):
                square = chr(ord("a") + file_index) + str(rank + 1)
                left, top, width, height = self.square_rect(square)
                cv2.rectangle(canvas, (left, top), (left + width, top + height), (0, 255, 0), 1)
                if labels:
                    cv2.putText(
                        canvas,
                        square,
                        (left + 3, top + 14),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.35,
                        (0, 0, 255),
                        1,
                        cv2.LINE_AA,
                    )
        cv2.rectangle(canvas, (self.left, self.top), (self.right, self.bottom), (0, 255, 255), 2)
        return canvas
