"""Detect the local player's color from verified orientation evidence only."""

from __future__ import annotations

from chess_ai.chess.board_observation import BoardObservation
from chess_ai.game.game_models import ColorDetection, Side
from chess_ai.perception.perception_models import Orientation


def _side(value: str | None) -> Side | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized in {"white", "w", "white-bottom", "white_at_bottom"}:
        return "white"
    if normalized in {"black", "b", "black-bottom", "black_at_bottom"}:
        return "black"
    return None


def detect_player_color(
    observation: BoardObservation,
    *,
    calibration_orientation: Orientation | None = None,
    page_hint: str | None = None,
) -> ColorDetection:
    """Use orientation, never king/queen placement, to infer the local side."""

    evidence: list[str] = []
    values: list[Side] = []
    if observation.board_orientation is not None:
        values.append(observation.board_orientation)
        evidence.append("observation_orientation")
    calibration_side = _side(calibration_orientation)
    if calibration_side is not None:
        values.append(calibration_side)
        evidence.append("calibration_orientation")
    hint_side = _side(page_hint)
    if hint_side is not None:
        values.append(hint_side)
        evidence.append("page_orientation_hint")

    unique = set(values)
    if len(unique) > 1:
        return ColorDetection(
            color=None,
            confidence=0.0,
            evidence=tuple(evidence),
            ambiguous=True,
            requires_confirmation=True,
            detail=f"orientation evidence conflicts: {sorted(unique)}",
        )
    if not unique:
        return ColorDetection(
            color=None,
            confidence=0.0,
            evidence=tuple(evidence),
            ambiguous=True,
            requires_confirmation=True,
            detail="no verified board orientation is available",
        )
    color = next(iter(unique))
    confidence = 0.98 if len(evidence) >= 2 else 0.9
    return ColorDetection(
        color=color,
        confidence=confidence,
        evidence=tuple(evidence),
        detail=f"board orientation indicates {color} plays from the bottom",
    )
