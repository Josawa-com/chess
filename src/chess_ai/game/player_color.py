"""Player color enum helpers and explicit confirmation path."""

from __future__ import annotations

from chess_ai.errors import PlayerColorAmbiguousError
from chess_ai.game.game_models import ColorDetection, PlayerColor, Side


def resolve_player_color(
    requested: PlayerColor,
    detection: ColorDetection,
    *,
    confirmation: Side | None = None,
) -> ColorDetection:
    """Resolve configured/automatic color without guessing from piece placement."""

    if requested is PlayerColor.WHITE:
        return ColorDetection(
            color="white",
            confidence=1.0,
            evidence=("explicit_configuration",),
            detail="player color configured as white",
        )
    if requested is PlayerColor.BLACK:
        return ColorDetection(
            color="black",
            confidence=1.0,
            evidence=("explicit_configuration",),
            detail="player color configured as black",
        )
    if confirmation is not None:
        return ColorDetection(
            color=confirmation,
            confidence=1.0,
            evidence=("user_confirmation",),
            detail=f"player color confirmed as {confirmation}",
        )
    if detection.ambiguous or detection.color is None:
        raise PlayerColorAmbiguousError(
            "player color is ambiguous; provide --color white/black or confirm it",
            details={
                "evidence": list(detection.evidence),
                "detail": detection.detail,
            },
        )
    return detection
