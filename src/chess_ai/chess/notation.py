"""Human-readable notation helpers."""

from __future__ import annotations

import chess

from chess_ai.errors import IllegalMoveError


def move_notation(board: chess.Board, move: chess.Move) -> str:
    if move not in board.legal_moves:
        raise IllegalMoveError("move is illegal in the current position")
    return f"{board.san(move)} ({move.uci()})"


def variation_san(board: chess.Board, moves: list[chess.Move]) -> tuple[str, ...]:
    replay = board.copy(stack=False)
    result: list[str] = []
    for move in moves:
        if move not in replay.legal_moves:
            break
        result.append(replay.san(move))
        replay.push(move)
    return tuple(result)


def numbered_variation(board: chess.Board, moves: list[chess.Move]) -> str:
    replay = board.copy(stack=False)
    parts: list[str] = []
    for move in moves:
        if move not in replay.legal_moves:
            break
        if replay.turn == chess.WHITE:
            parts.append(f"{replay.fullmove_number}.")
        parts.append(replay.san(move))
        replay.push(move)
    if replay.turn == chess.BLACK:
        parts.append("...")
    return " ".join(parts)


def side_name(color: chess.Color) -> str:
    return "WHITE" if color == chess.WHITE else "BLACK"
