"""Board fingerprints and stable position-change classification."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_status import game_status
from chess_ai.chess.move_validator import apply_san, apply_uci
from chess_ai.game.game_models import (
    ChangeKind,
    PositionChange,
    PositionSnapshot,
    Side,
)

_UCI = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")


def fingerprint(
    fen: str,
    move_history: tuple[str, ...] | list[str],
    orientation: str | None,
) -> str:
    canonical = "|".join(
        [
            fen.strip(),
            ",".join(move_history),
            orientation or "",
        ]
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return digest[:32]


def position_id(digest: str) -> str:
    return f"pos_{digest[:16]}"


def snapshot_from_observation(
    observation: BoardObservation,
    *,
    fen_manager: FenManager | None = None,
) -> PositionSnapshot:
    if not observation.current_fen:
        raise ValueError("observation has no validated FEN")
    manager = fen_manager or FenManager()
    board = manager.parse(observation.current_fen)
    digest = fingerprint(
        board.fen(),
        observation.move_history,
        observation.board_orientation,
    )
    return PositionSnapshot(
        fen=board.fen(),
        side_to_move="white" if board.turn == chess.WHITE else "black",
        position_id=position_id(digest),
        fingerprint=digest,
        ply=len(observation.move_history),
        move_history=tuple(observation.move_history),
        completeness=observation.observation_completeness.value,
        confidence=observation.observation_confidence,
        orientation=observation.board_orientation,
        tab_id=observation.source_tab_id,
        url=observation.source_url,
        observed_at=datetime.now(UTC),
        warnings=tuple(observation.warnings),
    )


class PositionChangeDetector:
    """Classify changes without treating an animation or manual edit as a move."""

    def __init__(self, fen_manager: FenManager | None = None) -> None:
        self._fen = fen_manager or FenManager()

    def evaluate(
        self,
        previous: PositionSnapshot | None,
        current: PositionSnapshot,
        *,
        player_color: Side,
    ) -> PositionChange:
        if previous is None:
            return PositionChange(
                kind=ChangeKind.NONE,
                current_position_id=current.position_id,
                current_fen=current.fen,
                detail="initial observation",
            )
        if current.completeness != ObservationCompleteness.COMPLETE.value:
            return PositionChange(
                kind=ChangeKind.UNSTABLE,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                detail=f"observation is {current.completeness}",
            )
        try:
            board = self._fen.parse(current.fen)
        except Exception:
            return PositionChange(
                kind=ChangeKind.ILLEGAL,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                detail="current FEN is invalid",
            )
        status = game_status(board)
        if status.game_over:
            return PositionChange(
                kind=ChangeKind.GAME_OVER,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                detail=status.termination or "game over",
            )
        if current.position_id == previous.position_id:
            return PositionChange(
                kind=ChangeKind.NONE,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                detail="position unchanged",
            )
        if current.ply < previous.ply:
            return PositionChange(
                kind=ChangeKind.USER_INTERACTION,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                detail="move count went backwards",
            )
        prefix = tuple(current.move_history[: len(previous.move_history)])
        if prefix != tuple(previous.move_history):
            return PositionChange(
                kind=ChangeKind.USER_INTERACTION,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                detail="move history prefix changed",
            )
        added = tuple(current.move_history[len(previous.move_history) :])
        if len(added) != 1:
            return PositionChange(
                kind=ChangeKind.UNSTABLE if not added else ChangeKind.USER_INTERACTION,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                added_moves=added,
                detail="expected exactly one new move",
            )
        try:
            prior = self._fen.parse(previous.fen)
            move_text = added[0]
            if _UCI.match(move_text):
                apply_uci(prior, move_text)
            else:
                apply_san(prior, move_text)
        except Exception as exc:
            return PositionChange(
                kind=ChangeKind.ILLEGAL,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                added_moves=added,
                detail=f"added move is illegal: {exc}",
            )
        if prior.fen() != current.fen:
            return PositionChange(
                kind=ChangeKind.ILLEGAL,
                previous_position_id=previous.position_id,
                current_position_id=current.position_id,
                previous_fen=previous.fen,
                current_fen=current.fen,
                added_moves=added,
                detail="replayed history does not match current FEN",
            )
        if current.side_to_move == player_color:
            kind = ChangeKind.OPPONENT_MOVE
        else:
            kind = ChangeKind.USER_INTERACTION
        return PositionChange(
            kind=kind,
            previous_position_id=previous.position_id,
            current_position_id=current.position_id,
            previous_fen=previous.fen,
            current_fen=current.fen,
            added_moves=added,
            detail=(
                "opponent move completed"
                if kind is ChangeKind.OPPONENT_MOVE
                else "position changed while it was still the player's turn"
            ),
        )
