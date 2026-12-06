"""Small turn observer used by the game loop and CLI."""

from __future__ import annotations

import chess

from chess_ai.game.game_models import Side, TurnState
from chess_ai.game.turn_manager import turn_state


class TurnObserver:
    def __init__(self, player_color: Side) -> None:
        self._player_color = player_color

    @property
    def player_color(self) -> Side:
        return self._player_color

    def observe(self, board: chess.Board) -> TurnState:
        return turn_state(board, self._player_color)

    @staticmethod
    def side(board: chess.Board) -> Side:
        return "white" if board.turn == chess.WHITE else "black"
