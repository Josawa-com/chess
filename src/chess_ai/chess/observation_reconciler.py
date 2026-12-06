"""Compare observed piece placement against a reconstructed board."""

from __future__ import annotations

import chess
from pydantic import BaseModel, ConfigDict, Field

from chess_ai.chess.board_observation import ObservationCompleteness
from chess_ai.chess.fen_manager import FenManager


class PieceMismatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    square: str
    expected: str | None = None
    observed: str | None = None


class ReconciliationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ObservationCompleteness
    matches: bool
    expected_fen: str | None = None
    observed_fen: str | None = None
    piece_mismatches: tuple[PieceMismatch, ...] = ()
    side_to_move_mismatch: bool = False
    details: dict[str, object] = Field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    @property
    def verified(self) -> bool:
        return self.matches and self.status is ObservationCompleteness.COMPLETE

    @property
    def resync_required(self) -> bool:
        return self.status is ObservationCompleteness.POSITION_DESYNC


def board_piece_map(board: chess.Board) -> dict[str, str]:
    result: dict[str, str] = {}
    for square, piece in board.piece_map().items():
        color = "w" if piece.color == chess.WHITE else "b"
        result[chess.square_name(square)] = color + piece.symbol().upper()
    return result


def observed_piece_map(piece_positions: dict[str, str]) -> dict[str, str]:
    return {
        square.lower(): code
        for square, code in piece_positions.items()
        if code and len(code) == 2
    }


def reconcile(
    *,
    board: chess.Board,
    observed_pieces: dict[str, str],
    observed_side: str | None = None,
    observed_fen: str | None = None,
    fen_manager: FenManager | None = None,
    completeness: ObservationCompleteness = ObservationCompleteness.INCOMPLETE,
) -> ReconciliationResult:
    manager = fen_manager or FenManager()
    expected = board_piece_map(board)
    actual = observed_piece_map(observed_pieces)
    mismatches: list[PieceMismatch] = []
    for square in sorted(set(expected) | set(actual)):
        if expected.get(square) != actual.get(square):
            mismatches.append(
                PieceMismatch(
                    square=square,
                    expected=expected.get(square),
                    observed=actual.get(square),
                )
            )
    side_mismatch = False
    if observed_side in {"white", "black"}:
        board_side = "white" if board.turn == chess.WHITE else "black"
        side_mismatch = observed_side != board_side
    fen_mismatch = False
    if observed_fen:
        validation = manager.validate(observed_fen)
        if not validation.valid or validation.normalized is None:
            fen_mismatch = True
        else:
            fen_mismatch = validation.normalized != board.fen()

    warnings: list[str] = []
    if mismatches or side_mismatch or fen_mismatch:
        warnings.append("POSITION_DESYNC")
        status = ObservationCompleteness.POSITION_DESYNC
    elif completeness is ObservationCompleteness.INCOMPLETE:
        warnings.append("observation_metadata_incomplete")
        status = ObservationCompleteness.INCOMPLETE
    else:
        status = ObservationCompleteness.COMPLETE

    return ReconciliationResult(
        status=status,
        matches=not (mismatches or side_mismatch or fen_mismatch),
        expected_fen=board.fen(),
        observed_fen=observed_fen,
        piece_mismatches=tuple(mismatches[:64]),
        side_to_move_mismatch=side_mismatch,
        details={
            "piece_mismatches": len(mismatches),
            "fen_mismatch": fen_mismatch,
            "expected_pieces": len(expected),
            "observed_pieces": len(actual),
        },
        warnings=tuple(warnings),
    )
