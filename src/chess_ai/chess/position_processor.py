"""High-level chess position operations using python-chess."""

from __future__ import annotations

import chess

from chess_ai.chess.board_state import BoardState
from chess_ai.chess.fen_manager import FenManager, FenValidation
from chess_ai.chess.game_history import GameRecord, parse_pgn, serialize_pgn
from chess_ai.chess.game_status import GameStatus, game_status
from chess_ai.chess.move_validator import apply_san, apply_uci, parse_san, parse_uci
from chess_ai.core.config import ChessSettings


class PositionProcessor:
    def __init__(self, settings: ChessSettings | None = None) -> None:
        self._settings = settings or ChessSettings()
        self._fen = FenManager(self._settings)

    @property
    def fen_manager(self) -> FenManager:
        return self._fen

    def initial(self) -> BoardState:
        return BoardState.initial()

    def from_fen(self, fen: str) -> BoardState:
        return BoardState.from_fen(fen, fen_manager=self._fen)

    def from_pgn(self, pgn: str) -> tuple[GameRecord, BoardState]:
        record = parse_pgn(pgn, settings=self._settings, fen_manager=self._fen)
        if record.board is None:
            raise ValueError("PGN parser did not produce a board")
        state = BoardState(
            board=record.board,
            initial_fen=record.initial_fen,
            moves_san=list(record.moves_san),
            moves_uci=list(record.moves_uci),
        )
        return record, state

    def validate_fen(self, fen: str) -> FenValidation:
        return self._fen.validate(fen)

    def apply_san(self, state: BoardState, san: str) -> BoardState:
        updated = state.copy()
        move = parse_san(updated.board, san)
        updated.push(move, san=updated.board.san(move))
        return updated

    def apply_uci(self, state: BoardState, uci: str) -> BoardState:
        updated = state.copy()
        move = parse_uci(updated.board, uci)
        updated.push(move)
        return updated

    def legal_moves(self, state: BoardState) -> tuple[str, ...]:
        return tuple(state.board.uci(move) for move in state.board.legal_moves)

    def legal_san_moves(self, state: BoardState) -> tuple[str, ...]:
        return tuple(state.board.san(move) for move in state.board.legal_moves)

    def status(self, state: BoardState) -> GameStatus:
        return game_status(state.board)

    def to_pgn(self, state: BoardState, headers: dict[str, str] | None = None) -> str:
        initial = state.initial_fen or chess.STARTING_FEN
        return serialize_pgn(state.moves_san, initial_fen=initial, headers=headers or {})

    def board_from_uci(self, fen: str, moves: list[str]) -> chess.Board:
        board = self._fen.parse(fen)
        for value in moves:
            board.push(parse_uci(board, value))
        return board

    def board_from_san(self, fen: str, moves: list[str]) -> chess.Board:
        board = self._fen.parse(fen)
        for value in moves:
            board.push(parse_san(board, value))
        return board


__all__ = [
    "BoardState",
    "FenManager",
    "FenValidation",
    "GameRecord",
    "GameStatus",
    "PositionProcessor",
    "apply_san",
    "apply_uci",
]
