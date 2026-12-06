"""Template-based piece classification using local assets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from chess_ai.errors import PerceptionError
from chess_ai.perception.perception_models import BoardTheme, RecognizedPiece, SquareSample

_TEMPLATE_SIZE = 64
_PADDING = 6


@dataclass(frozen=True, slots=True)
class PieceMatch:
    piece: str
    confidence: float


class TemplateProfile:
    def __init__(self, directory: Path, *, name: str = "standard") -> None:
        self.directory = directory
        self.name = name
        self._templates = _load_templates(directory)
        if not self._templates:
            raise PerceptionError(
                "piece template profile is empty or missing",
                details={"directory": str(directory)},
            )

    def match(self, mask: np.ndarray, density: float) -> PieceMatch:
        best_code = "?"
        best_score = 0.0
        for code, (template, template_density) in self._templates.items():
            intersection = np.logical_and(mask, template).sum()
            union = np.logical_or(mask, template).sum()
            iou = float(intersection / union) if union else 0.0
            density_similarity = 1.0 - min(
                1.0,
                abs(density - template_density) / max(template_density, 0.15),
            )
            score = 0.72 * iou + 0.28 * density_similarity
            if score > best_score:
                best_score = score
                best_code = code
        return PieceMatch(piece=best_code, confidence=best_score)


class PieceClassifier:
    def __init__(
        self,
        profile: TemplateProfile | None = None,
        *,
        confidence_threshold: float = 0.48,
        empty_ratio_threshold: float = 0.015,
    ) -> None:
        if profile is None:
            profile = TemplateProfile(
                Path(__file__).resolve().parent / "assets" / "templates" / "standard"
            )
        self.profile = profile
        self._threshold = confidence_threshold
        self._empty_ratio = empty_ratio_threshold

    def classify(
        self,
        image: np.ndarray,
        square: SquareSample,
    ) -> RecognizedPiece:
        left, top, width, height = square.rect
        inset_x = max(2, int(width * 0.08))
        inset_y = max(2, int(height * 0.08))
        crop = image[
            top + inset_y : top + height - inset_y,
            left + inset_x : left + width - inset_x,
        ]
        if crop.size == 0:
            return RecognizedPiece(
                square=square.square,
                piece="?",
                confidence=0.0,
                status="UNKNOWN",
            )
        background = np.array(square.background_bgr, dtype=np.int16)
        diff = np.max(np.abs(crop.astype(np.int16) - background), axis=2)
        # 80 suppresses anti-aliased square edges while retaining both the thin
        # outline glyphs (white pieces) and filled glyphs (black pieces).
        foreground = diff > 80
        ratio = float(foreground.mean())
        if ratio < self._empty_ratio:
            return RecognizedPiece(square=square.square, piece=".", confidence=1.0, status="EMPTY")
        normalized, density = _normalize_mask(foreground)
        match = self.profile.match(normalized, density)
        if match.confidence < self._threshold or match.piece == "?":
            return RecognizedPiece(
                square=square.square,
                piece="?",
                confidence=round(match.confidence, 4),
                status="UNKNOWN",
            )
        status = "LOW_CONFIDENCE" if match.confidence < self._threshold + 0.12 else "MATCH"
        return RecognizedPiece(
            square=square.square,
            piece=match.piece,
            confidence=round(match.confidence, 4),
            status=status,
        )


def _load_templates(directory: Path) -> dict[str, tuple[np.ndarray, float]]:
    templates: dict[str, tuple[np.ndarray, float]] = {}
    if not directory.is_dir():
        return templates
    for path in sorted(directory.glob("*.png")):
        code = path.stem
        if len(code) != 2 or code[0] not in "wb" or code[1] not in "KQRBNP":
            continue
        image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if image is None:
            continue
        if image.ndim == 3 and image.shape[2] == 4:
            mask = image[:, :, 3] > 16
        else:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
            mask = gray < 245
        templates[code] = _normalize_mask(mask)
    return templates


def _normalize_mask(mask: np.ndarray) -> tuple[np.ndarray, float]:
    binary = mask.astype(np.uint8)
    ys, xs = np.where(binary > 0)
    if len(xs) == 0:
        return np.zeros((_TEMPLATE_SIZE, _TEMPLATE_SIZE), dtype=bool), 0.0
    cropped = binary[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    density = float(cropped.mean())
    inner = _TEMPLATE_SIZE - _PADDING * 2
    height, width = cropped.shape
    scale = min(inner / max(1, width), inner / max(1, height))
    resized = cv2.resize(
        cropped,
        (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
        interpolation=cv2.INTER_NEAREST,
    )
    canvas = np.zeros((_TEMPLATE_SIZE, _TEMPLATE_SIZE), dtype=np.uint8)
    y = (_TEMPLATE_SIZE - resized.shape[0]) // 2
    x = (_TEMPLATE_SIZE - resized.shape[1]) // 2
    canvas[y : y + resized.shape[0], x : x + resized.shape[1]] = resized
    return canvas > 0, density


def background_for_square(theme: BoardTheme, light: bool) -> tuple[int, int, int]:
    rgb = theme.light_rgb if light else theme.dark_rgb
    return rgb[2], rgb[1], rgb[0]
