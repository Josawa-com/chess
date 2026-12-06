"""Chess game status derived entirely from python-chess."""

from __future__ import annotations

import chess
from pydantic import BaseModel, ConfigDict, Field


class GameStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fen: str
    side_to_move: str
    check: bool
    checkmate: bool
    stalemate: bool
    insufficient_material: bool
    repetition: bool
    fifty_move_rule: bool
    seventy_five_move_rule: bool
    can_claim_draw: bool
    game_over: bool
    result: str | None = None
    termination: str | None = None
    legal_move_count: int
    halfmove_clock: int
    fullmove_number: int
    castling_rights: str
    en_passant: str | None = None
    warnings: tuple[str, ...] = Field(default_factory=tuple)


def game_status(board: chess.Board) -> GameStatus:
    outcome = board.outcome(claim_draw=True)
    termination = outcome.termination.name if outcome and outcome.termination else None
    return GameStatus(
        fen=board.fen(),
        side_to_move="white" if board.turn == chess.WHITE else "black",
        check=board.is_check(),
        checkmate=board.is_checkmate(),
        stalemate=board.is_stalemate(),
        insufficient_material=board.is_insufficient_material(),
        repetition=board.is_repetition(3),
        fifty_move_rule=board.can_claim_fifty_moves(),
        seventy_five_move_rule=board.is_seventyfive_moves(),
        can_claim_draw=board.can_claim_draw(),
        game_over=board.is_game_over(claim_draw=True),
        result=outcome.result() if outcome else None,
        termination=termination,
        legal_move_count=board.legal_moves.count(),
        halfmove_clock=board.halfmove_clock,
        fullmove_number=board.fullmove_number,
        castling_rights=board.castling_xfen() or "-",
        en_passant=chess.square_name(board.ep_square) if board.ep_square is not None else None,
        warnings=(
            ("draw_claim_available",) if board.can_claim_draw() and not board.is_game_over() else ()
        ),
    )
