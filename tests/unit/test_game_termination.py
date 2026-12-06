"""Automatic vs claimable termination classification tests."""

from __future__ import annotations

import chess

from chess_ai.chess.game_status import game_status
from chess_ai.game.game_models import GameTermination
from chess_ai.game.orchestrator import _termination


def test_checkmate_is_automatic() -> None:
    board = chess.Board("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert game_status(board).checkmate is True
    assert _termination(board, game_status(board), "") is GameTermination.CHECKMATE


def test_stalemate_is_automatic() -> None:
    board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert game_status(board).stalemate is True
    assert _termination(board, game_status(board), "") is GameTermination.STALEMATE


def test_insufficient_material_is_automatic() -> None:
    board = chess.Board("8/8/8/8/8/8/4K3/7k w - - 100 80")
    assert game_status(board).insufficient_material is True
    assert (
        _termination(board, game_status(board), "")
        is GameTermination.INSUFFICIENT_MATERIAL
    )


def test_claimable_repetition_is_not_reported_as_a_finished_game() -> None:
    board = chess.Board()
    for move in ("Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"):
        board.push_san(move)
    status = game_status(board)
    assert status.repetition is True
    assert status.can_claim_draw is True
    assert _termination(board, status, "") is None


def test_platform_resignation_and_timeout_are_honoured() -> None:
    board = chess.Board()
    status = game_status(board)
    assert (
        _termination(board, status, "resigned")
        is GameTermination.PLATFORM_RESIGNATION
    )
    assert _termination(board, status, "timeout") is GameTermination.PLATFORM_TIMEOUT
    assert _termination(board, status, "abandoned") is GameTermination.PLATFORM_ABANDONED


def test_engine_evaluation_alone_does_not_end_the_game() -> None:
    board = chess.Board()
    status = game_status(board)
    assert status.game_over is False
    assert _termination(board, status, "normal") is None
