"""Post-execution board verification tests."""

from __future__ import annotations

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.execution.execution_models import ExecutionStatus
from chess_ai.execution.execution_verifier import ExecutionVerifier

BEFORE = chess.STARTING_FEN


def _expected_after() -> tuple[str, str]:
    board = chess.Board()
    move = chess.Move.from_uci("e2e4")
    board.push(move)
    return board.fen(), move.uci()


def _observation(fen: str | None, **updates: object) -> BoardObservation:
    base = BoardObservation(
        source_tab_id="tab",
        source_url="http://127.0.0.1:8765/index.html",
        current_fen=fen,
        observation_confidence=0.99,
        observation_completeness=ObservationCompleteness.COMPLETE,
    )
    return base.model_copy(update=updates)


def test_exact_expected_position_verifies() -> None:
    expected, uci = _expected_after()
    verification = ExecutionVerifier().verify(
        before_fen=BEFORE,
        expected_fen_after=expected,
        actual=_observation(expected),
        expected_move_uci=uci,
    )
    assert verification.status is ExecutionStatus.SUCCESS
    assert verification.verified is True
    assert verification.expected_fen == verification.actual_fen


def test_incomplete_post_observation_is_uncertain() -> None:
    expected, uci = _expected_after()
    verification = ExecutionVerifier().verify(
        before_fen=BEFORE,
        expected_fen_after=expected,
        actual=_observation(
            expected,
            observation_completeness=ObservationCompleteness.INCOMPLETE,
            observation_confidence=0.5,
        ),
        expected_move_uci=uci,
    )
    assert verification.status is ExecutionStatus.UNCERTAIN
    assert verification.verified is False


def test_desynchronized_post_observation_is_uncertain() -> None:
    expected, uci = _expected_after()
    verification = ExecutionVerifier().verify(
        before_fen=BEFORE,
        expected_fen_after=expected,
        actual=_observation(
            expected,
            observation_completeness=ObservationCompleteness.POSITION_DESYNC,
        ),
        expected_move_uci=uci,
    )
    assert verification.status is ExecutionStatus.UNCERTAIN


def test_wrong_after_position_is_position_changed() -> None:
    expected, uci = _expected_after()
    verification = ExecutionVerifier().verify(
        before_fen=BEFORE,
        expected_fen_after=expected,
        actual=_observation(chess.STARTING_FEN),
        expected_move_uci=uci,
    )
    assert verification.status is ExecutionStatus.POSITION_CHANGED
    assert verification.verified is False
    assert "piece_or_side_state_mismatch" in verification.warnings


def test_missing_fen_is_uncertain() -> None:
    expected, uci = _expected_after()
    verification = ExecutionVerifier().verify(
        before_fen=BEFORE,
        expected_fen_after=expected,
        actual=_observation(None),
        expected_move_uci=uci,
    )
    assert verification.status is ExecutionStatus.UNCERTAIN
    assert verification.actual_fen is None
