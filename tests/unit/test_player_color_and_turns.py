"""Player-color resolution and turn-ownership tests."""

from __future__ import annotations

import chess
import pytest

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.errors import PlayerColorAmbiguousError
from chess_ai.game.color_detector import detect_player_color
from chess_ai.game.game_models import PlayerColor
from chess_ai.game.player_color import resolve_player_color
from chess_ai.game.turn_manager import should_generate_move, turn_state

START = chess.STARTING_FEN


def _observation(*, fen: str = START, orientation: str | None = "white") -> BoardObservation:
    board = chess.Board(fen)
    return BoardObservation(
        source_tab_id="tab",
        source_url="http://127.0.0.1:8765/index.html",
        current_fen=board.fen(),
        side_to_move="white" if board.turn == chess.WHITE else "black",
        board_orientation=orientation,  # type: ignore[arg-type]
        observation_confidence=1.0,
        observation_completeness=ObservationCompleteness.COMPLETE,
    )


def test_explicit_white_and_black_override_detection() -> None:
    detection = detect_player_color(_observation(orientation="black"))
    white = resolve_player_color(PlayerColor.WHITE, detection)
    black = resolve_player_color(PlayerColor.BLACK, detection)
    assert white.color == "white"
    assert black.color == "black"


def test_auto_uses_verified_orientation() -> None:
    detection = detect_player_color(_observation(orientation="black"))
    resolved = resolve_player_color(PlayerColor.AUTO, detection)
    assert resolved.color == "black"
    assert "observation_orientation" in resolved.evidence


def test_user_confirmation_resolves_ambiguity() -> None:
    detection = detect_player_color(_observation(orientation=None))
    assert detection.ambiguous is True
    resolved = resolve_player_color(
        PlayerColor.AUTO,
        detection,
        confirmation="black",
    )
    assert resolved.color == "black"
    assert "user_confirmation" in resolved.evidence


def test_orientation_conflict_requires_confirmation() -> None:
    detection = detect_player_color(
        _observation(orientation="white"),
        page_hint="black",
    )
    assert detection.ambiguous is True
    with pytest.raises(PlayerColorAmbiguousError):
        resolve_player_color(PlayerColor.AUTO, detection)


def test_no_orientation_is_not_guessed_from_pieces() -> None:
    detection = detect_player_color(_observation(orientation=None))
    assert detection.color is None
    assert detection.requires_confirmation is True


def test_white_turn_is_processed_for_white_player() -> None:
    board = chess.Board()
    state = turn_state(board, "white")
    assert state.side_to_move == "white"
    assert state.is_player_turn is True
    assert should_generate_move(board, "white") is True
    assert should_generate_move(board, "black") is False


def test_black_player_waits_at_start() -> None:
    board = chess.Board()
    state = turn_state(board, "black")
    assert state.is_player_turn is False


def test_in_progress_position_uses_validated_fen_side() -> None:
    board = chess.Board()
    board.push_san("e4")
    board.push_san("e5")
    state = turn_state(board, "white")
    assert state.side_to_move == "white"
    assert state.is_player_turn is True
    assert state.ply == 2


def test_checkmate_is_game_over() -> None:
    board = chess.Board("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    state = turn_state(board, "white")
    assert state.game_over is True
    assert should_generate_move(board, "white") is False
