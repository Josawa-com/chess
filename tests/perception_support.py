"""Shared synthetic perception fixtures.

All board pixels and piece glyphs are generated locally from the project's
standard theme and template assets. No external chess website is involved.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.perception_models import (
    BoardTheme,
    CapturedFrame,
    MonitorInfo,
    Orientation,
)

TEMPLATE_DIR = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "chess_ai"
    / "perception"
    / "assets"
    / "templates"
    / "standard"
)

STANDARD_THEME = BoardTheme.from_hex()
STARTING_PIECES = {
    "a1": "wR",
    "b1": "wN",
    "c1": "wB",
    "d1": "wQ",
    "e1": "wK",
    "f1": "wB",
    "g1": "wN",
    "h1": "wR",
    "a2": "wP",
    "b2": "wP",
    "c2": "wP",
    "d2": "wP",
    "e2": "wP",
    "f2": "wP",
    "g2": "wP",
    "h2": "wP",
    "a7": "bP",
    "b7": "bP",
    "c7": "bP",
    "d7": "bP",
    "e7": "bP",
    "f7": "bP",
    "g7": "bP",
    "h7": "bP",
    "a8": "bR",
    "b8": "bN",
    "c8": "bB",
    "d8": "bQ",
    "e8": "bK",
    "f8": "bB",
    "g8": "bN",
    "h8": "bR",
}


def monitor(
    *,
    monitor_id: str = "\\\\.\\DISPLAY1",
    left: int = 0,
    top: int = 0,
    width: int = 1536,
    height: int = 864,
    scale: float = 1.0,
    primary: bool = True,
) -> MonitorInfo:
    return MonitorInfo(
        monitor_id=monitor_id,
        name=monitor_id,
        left=left,
        top=top,
        width=width,
        height=height,
        dpi_x=int(round(96 * scale)),
        dpi_y=int(round(96 * scale)),
        scale=scale,
        is_primary=primary,
    )


def make_board_image(
    *,
    width: int = 400,
    height: int = 400,
    left: int = 40,
    top: int = 30,
    canvas_width: int | None = None,
    canvas_height: int | None = None,
    background_bgr: tuple[int, int, int] = (245, 245, 245),
    pieces: dict[str, str] | None = None,
    theme: BoardTheme = STANDARD_THEME,
    orientation: Orientation = "white",
) -> np.ndarray:
    canvas_w = canvas_width or left * 2 + width
    canvas_h = canvas_height or top * 2 + height
    image = np.full((canvas_h, canvas_w, 3), background_bgr, dtype=np.uint8)
    geometry = BoardGeometry(left, top, width, height, orientation=orientation)
    for file_index in range(8):
        for rank in range(1, 9):
            square = chr(ord("a") + file_index) + str(rank)
            x, y, w, h = geometry.square_rect(square)
            light = (file_index + rank) % 2 == 0
            color = theme.light_rgb if light else theme.dark_rgb
            image[y : y + h, x : x + w] = color[::-1]
    for square, code in (pieces or {}).items():
        x, y, w, h = geometry.square_rect(square)
        composite_piece(image, (x, y, w, h), code)
    return image


def composite_piece(
    image: np.ndarray,
    rect: tuple[int, int, int, int],
    code: str,
    *,
    fraction: float = 0.76,
    tint_bgr: tuple[int, int, int] = (0, 0, 0),
) -> None:
    template = load_template(code)
    left, top, width, height = rect
    target = max(8, int(round(min(width, height) * fraction)))
    resized = cv2.resize(template, (target, target), interpolation=cv2.INTER_AREA)
    alpha = resized[:, :, 3].astype(np.float32) / 255.0
    glyph = np.empty((target, target, 3), dtype=np.float32)
    glyph[:, :] = tint_bgr
    x = left + (width - target) // 2
    y = top + (height - target) // 2
    region = image[y : y + target, x : x + target].astype(np.float32)
    blended = region * (1.0 - alpha[..., None]) + glyph * alpha[..., None]
    image[y : y + target, x : x + target] = blended.astype(np.uint8)


@lru_cache(maxsize=32)
def load_template(code: str) -> np.ndarray:
    path = TEMPLATE_DIR / f"{code}.png"
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise RuntimeError(f"missing test template: {path}")
    return image


def frame(
    image: np.ndarray,
    *,
    left: int = 0,
    top: int = 0,
    monitor_id: str = "\\\\.\\DISPLAY1",
    dpi_scale: float = 1.0,
) -> CapturedFrame:
    return CapturedFrame(
        image=image,
        left=left,
        top=top,
        width=image.shape[1],
        height=image.shape[0],
        monitor_id=monitor_id,
        source="monitor",
        dpi_scale=dpi_scale,
    )
