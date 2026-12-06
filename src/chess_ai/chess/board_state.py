"""Board state wrapper that keeps python-chess as the source of truth."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self

import chess

from chess_ai.chess.fen_manager import FenManager


@dataclass(slots=True)
class BoardState:
    board: chess.Board
    initial_fen: str | None = None
    moves_san: list[str] = field(default_factory=list)
    moves_uci: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def initial(cls) -> Self:
        board = chess.Board()
        return cls(board=board, initial_fen=board.fen())

    @classmethod
    def from_fen(cls, fen: str, *, fen_manager: FenManager | None = None) -> Self:
        manager = fen_manager or FenManager()
        board = manager.parse(fen)
        return cls(board=board, initial_fen=board.fen())

    @classmethod
    def from_board(cls, board: chess.Board, *, initial_fen: str | None = None) -> Self:
        return cls(board=board.copy(stack=False), initial_fen=initial_fen or board.fen())

    @property
    def fen(self) -> str:
        return self.board.fen()

    @property
    def side_to_move(self) -> str:
        return "white" if self.board.turn == chess.WHITE else "black"

    @property
    def ply(self) -> int:
        return self.board.ply()

    def copy(self) -> Self:
        return type(self)(
            board=self.board.copy(stack=True),
            initial_fen=self.initial_fen,
            moves_san=list(self.moves_san),
            moves_uci=list(self.moves_uci),
            warnings=list(self.warnings),
        )

    def push(self, move: chess.Move, *, san: str | None = None) -> str:
        actual_san = san or self.board.san(move)
        self.board.push(move)
        self.moves_san.append(actual_san)
        self.moves_uci.append(move.uci())
        return actual_san
