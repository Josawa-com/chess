"""Turn ownership rules for white, black, and in-progress positions."""

from __future__ import annotations

import chess

from chess_ai.chess.game_status import game_status
from chess_ai.game.game_models import Side, TurnState


def side_to_move(board: chess.Board) -> Side:
    return "white" if board.turn == chess.WHITE else "black"


def turn_state(board: chess.Board, player_color: Side) -> TurnState:
    side = side_to_move(board)
    status = game_status(board)
    return TurnState(
        side_to_move=side,
        player_color=player_color,
        is_player_turn=side == player_color,
        ply=len(board.move_stack),
        game_over=status.game_over,
        claimable_draw=status.can_claim_draw,
        detail=(
            f"{side} to move; player is {player_color}"
            + ("; game over" if status.game_over else "")
        ),
    )


def should_generate_move(board: chess.Board, player_color: Side) -> bool:
    state = turn_state(board, player_color)
    return state.is_player_turn and not state.game_over
