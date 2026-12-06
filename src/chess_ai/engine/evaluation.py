"""Score perspective conversion and material information."""

from __future__ import annotations

import chess
import chess.engine
from pydantic import BaseModel, ConfigDict

from chess_ai.engine.analysis_models import EvaluationType

_PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


class ScoreView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation: str
    evaluation_type: EvaluationType
    score_cp_white: int | None
    score_cp_stm: int | None
    mate_in_white: int | None
    mate_in_stm: int | None


def score_view(score: chess.engine.PovScore | None, turn: chess.Color) -> ScoreView:
    if score is None:
        return ScoreView(
            evaluation="n/a",
            evaluation_type=EvaluationType.NONE,
            score_cp_white=None,
            score_cp_stm=None,
            mate_in_white=None,
            mate_in_stm=None,
        )
    white = score.pov(chess.WHITE)
    stm = score.pov(turn)
    if white.is_mate():
        mate_white = white.mate()
        mate_stm = stm.mate()
        return ScoreView(
            evaluation=_format_mate(mate_white),
            evaluation_type=EvaluationType.MATE,
            score_cp_white=None,
            score_cp_stm=None,
            mate_in_white=mate_white,
            mate_in_stm=mate_stm,
        )
    cp_white = white.score(mate_score=None)
    cp_stm = stm.score(mate_score=None)
    return ScoreView(
        evaluation=_format_cp(cp_white),
        evaluation_type=EvaluationType.CENTIPAWNS,
        score_cp_white=cp_white,
        score_cp_stm=cp_stm,
        mate_in_white=None,
        mate_in_stm=None,
    )


def format_cp(cp: int | None) -> str:
    if cp is None:
        return "n/a"
    return f"{cp / 100:+.2f}"


def format_evaluation(
    *,
    cp_white: int | None,
    mate_in_white: int | None,
) -> str:
    if mate_in_white is not None:
        return _format_mate(mate_in_white)
    return format_cp(cp_white)


def evaluation_for_side(
    evaluation_type: EvaluationType,
    cp_stm: int | None,
    mate_stm: int | None,
) -> str:
    if evaluation_type is EvaluationType.MATE:
        return _format_mate(mate_stm)
    if evaluation_type is EvaluationType.CENTIPAWNS:
        return format_cp(cp_stm)
    return "n/a"


def material_balance_cp(board: chess.Board) -> int:
    balance = 0
    for square, piece in board.piece_map().items():
        del square
        value = _PIECE_VALUES[piece.piece_type]
        balance += value if piece.color == chess.WHITE else -value
    return balance


def material_balance_label(balance_cp: int) -> str:
    if balance_cp == 0:
        return "equal"
    side = "White" if balance_cp > 0 else "Black"
    return f"{side} +{abs(balance_cp) / 100:.2f}"


def material_for_side(board: chess.Board, color: chess.Color) -> int:
    return sum(
        _PIECE_VALUES[piece.piece_type]
        for piece in board.piece_map().values()
        if piece.color == color
    )


def _format_cp(cp: int | None) -> str:
    return "n/a" if cp is None else f"{cp / 100:+.2f}"


def _format_mate(mate: int | None) -> str:
    if mate is None:
        return "n/a"
    if mate == 0:
        return "#0"
    return f"#{mate:+d}"
