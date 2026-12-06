"""Legal-move validation and SAN/UCI conversion through python-chess."""

from __future__ import annotations

import chess

from chess_ai.errors import IllegalMoveError


def parse_uci(board: chess.Board, value: str) -> chess.Move:
    text = value.strip()
    try:
        move = chess.Move.from_uci(text)
    except ValueError as exc:
        raise IllegalMoveError("UCI move is malformed", details={"uci": text[:16]}) from exc
    if move not in board.legal_moves:
        raise IllegalMoveError(
            "UCI move is illegal in the current position",
            details={"uci": text, "fen": board.fen()[:120]},
        )
    return move


def parse_san(board: chess.Board, value: str) -> chess.Move:
    text = value.strip()
    try:
        return board.parse_san(text)
    except ValueError as exc:
        raise IllegalMoveError(
            "SAN move is illegal in the current position",
            details={"san": text[:80], "fen": board.fen()[:120]},
        ) from exc


def is_legal_uci(board: chess.Board, value: str) -> bool:
    try:
        parse_uci(board, value)
    except IllegalMoveError:
        return False
    return True


def is_legal_san(board: chess.Board, value: str) -> bool:
    try:
        parse_san(board, value)
    except IllegalMoveError:
        return False
    return True


def to_san(board: chess.Board, move: chess.Move) -> str:
    if move not in board.legal_moves:
        raise IllegalMoveError("move is illegal in the current position")
    return board.san(move)


def to_uci(move: chess.Move) -> str:
    return move.uci()


def apply_uci(board: chess.Board, value: str) -> chess.Move:
    move = parse_uci(board, value)
    board.push(move)
    return move


def apply_san(board: chess.Board, value: str) -> chess.Move:
    move = parse_san(board, value)
    board.push(move)
    return move


def legal_moves(board: chess.Board) -> tuple[chess.Move, ...]:
    return tuple(board.legal_moves)
