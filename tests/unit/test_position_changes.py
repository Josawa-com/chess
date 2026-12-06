"""Fingerprint and stable position-change classification tests."""

from __future__ import annotations

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.game.game_models import ChangeKind
from chess_ai.game.position_change_detector import (
    PositionChangeDetector,
    fingerprint,
    position_id,
    snapshot_from_observation,
)

START = chess.STARTING_FEN
MATE = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"


def _snapshot(fen: str, history: list[str], *, complete: bool = True):
    observation = BoardObservation(
        source_tab_id="tab",
        source_url="http://127.0.0.1:8765/index.html",
        current_fen=fen,
        move_history=history,
        observation_confidence=1.0 if complete else 0.4,
        observation_completeness=(
            ObservationCompleteness.COMPLETE
            if complete
            else ObservationCompleteness.INCOMPLETE
        ),
        board_orientation="white",
    )
    return snapshot_from_observation(observation)


def test_fingerprint_is_deterministic_and_sensitive_to_history() -> None:
    first = fingerprint(START, [], "white")
    assert first == fingerprint(START, [], "white")
    assert first != fingerprint(START, ["e4"], "white")
    assert first != fingerprint(START, [], "black")
    assert position_id(first).startswith("pos_")


def test_same_position_is_no_change() -> None:
    previous = _snapshot(START, [])
    current = _snapshot(START, [])
    change = PositionChangeDetector().evaluate(previous, current, player_color="white")
    assert change.kind is ChangeKind.NONE


def test_opponent_move_is_classified_after_valid_replay() -> None:
    board = chess.Board()
    board.push_san("e4")
    current = _snapshot(board.fen(), ["e4"])
    change = PositionChangeDetector().evaluate(
        _snapshot(START, []),
        current,
        player_color="black",
    )
    assert change.kind is ChangeKind.OPPONENT_MOVE
    assert change.added_moves == ("e4",)


def test_own_move_is_user_interaction_not_opponent_move() -> None:
    board = chess.Board()
    board.push_san("e4")
    current = _snapshot(board.fen(), ["e4"])
    change = PositionChangeDetector().evaluate(
        _snapshot(START, []),
        current,
        player_color="white",
    )
    assert change.kind is ChangeKind.USER_INTERACTION


def test_illegal_history_is_rejected() -> None:
    board = chess.Board()
    board.push_san("e4")
    current = _snapshot(board.fen(), ["e5"])
    change = PositionChangeDetector().evaluate(
        _snapshot(START, []),
        current,
        player_color="black",
    )
    assert change.kind is ChangeKind.ILLEGAL


def test_incomplete_observation_is_unstable() -> None:
    change = PositionChangeDetector().evaluate(
        _snapshot(START, []),
        _snapshot(START, [], complete=False),
        player_color="white",
    )
    assert change.kind is ChangeKind.UNSTABLE


def test_histories_that_lose_moves_are_user_interaction() -> None:
    previous_board = chess.Board()
    previous_board.push_san("e4")
    previous_board.push_san("e5")
    board = chess.Board()
    board.push_san("e4")
    change = PositionChangeDetector().evaluate(
        _snapshot(previous_board.fen(), ["e4", "e5"]),
        _snapshot(board.fen(), ["e4"]),
        player_color="white",
    )
    assert change.kind is ChangeKind.USER_INTERACTION


def test_game_over_is_detected() -> None:
    change = PositionChangeDetector().evaluate(
        _snapshot(START, []),
        _snapshot(MATE, []),
        player_color="white",
    )
    assert change.kind is ChangeKind.GAME_OVER
