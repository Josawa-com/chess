"""Principal variation and move notation conversion."""

from __future__ import annotations

import chess
from pydantic import BaseModel, ConfigDict

from chess_ai.errors import IllegalMoveError


class VariationView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    best_move_uci: str | None
    best_move_san: str | None
    pv_san: tuple[str, ...]
    pv_uci: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def pv_to_san(
    board: chess.Board,
    pv: list[chess.Move] | tuple[chess.Move, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    replay = board.copy(stack=False)
    san: list[str] = []
    uci: list[str] = []
    for move in pv:
        if move not in replay.legal_moves:
            break
        san.append(replay.san(move))
        uci.append(move.uci())
        replay.push(move)
    return tuple(san), tuple(uci)


def build_variation(
    board: chess.Board,
    pv: list[chess.Move] | tuple[chess.Move, ...],
) -> VariationView:
    sanitized, uci = pv_to_san(board, pv)
    warnings: list[str] = []
    if len(sanitized) < len(pv):
        warnings.append("pv_truncated_at_illegal_move")
    best_uci = uci[0] if uci else None
    best_san = sanitized[0] if sanitized else None
    return VariationView(
        best_move_uci=best_uci,
        best_move_san=best_san,
        pv_san=sanitized,
        pv_uci=uci,
        warnings=tuple(warnings),
    )


def san_to_uci(board: chess.Board, san: str) -> str:
    try:
        move = board.parse_san(san)
    except ValueError as exc:
        raise IllegalMoveError(
            "SAN move is illegal in the current position",
            details={"san": san[:80]},
        ) from exc
    return move.uci()


def uci_to_san(board: chess.Board, uci: str) -> str:
    try:
        move = chess.Move.from_uci(uci)
    except ValueError as exc:
        raise IllegalMoveError("UCI move is malformed", details={"uci": uci[:16]}) from exc
    if move not in board.legal_moves:
        raise IllegalMoveError("UCI move is illegal in the current position", details={"uci": uci})
    return board.san(move)


def move_human(board: chess.Board, move: chess.Move) -> str:
    if move not in board.legal_moves:
        raise IllegalMoveError("move is illegal in the current position")
    return f"{board.san(move)} ({move.uci()})"
