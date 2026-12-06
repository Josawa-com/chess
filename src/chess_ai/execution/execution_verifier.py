"""Verify a browser board after mouse execution."""

from __future__ import annotations

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.observation_reconciler import board_piece_map
from chess_ai.execution.execution_models import ExecutionStatus, ExecutionVerification


class ExecutionVerifier:
    def __init__(self, fen_manager: FenManager | None = None) -> None:
        self._fen = fen_manager or FenManager()

    def verify(
        self,
        *,
        before_fen: str,
        expected_fen_after: str,
        actual: BoardObservation,
        expected_move_uci: str,
    ) -> ExecutionVerification:
        if (
            actual.observation_completeness is not ObservationCompleteness.COMPLETE
            or not actual.current_fen
        ):
            return ExecutionVerification(
                status=ExecutionStatus.UNCERTAIN,
                verified=False,
                expected_fen=expected_fen_after,
                actual_fen=actual.current_fen,
                expected_move_uci=expected_move_uci,
                actual_move_history=tuple(actual.move_history),
                detail="post-move board observation is incomplete or low confidence",
                warnings=tuple(actual.warnings),
            )
        expected_board = self._fen.parse(expected_fen_after)
        actual_board = self._fen.parse(actual.current_fen)
        expected_pieces = board_piece_map(expected_board)
        actual_pieces = board_piece_map(actual_board)
        if expected_board.fen() != actual_board.fen():
            return ExecutionVerification(
                status=ExecutionStatus.POSITION_CHANGED,
                verified=False,
                expected_fen=expected_board.fen(),
                actual_fen=actual_board.fen(),
                expected_move_uci=expected_move_uci,
                actual_move_history=tuple(actual.move_history),
                detail="actual board does not match the expected post-move FEN",
                warnings=(
                    "piece_or_side_state_mismatch",
                )
                if expected_pieces != actual_pieces
                else (),
            )
        self._fen.parse(before_fen)
        return ExecutionVerification(
            status=ExecutionStatus.SUCCESS,
            verified=True,
            expected_fen=expected_board.fen(),
            actual_fen=actual_board.fen(),
            expected_move_uci=expected_move_uci,
            actual_move_history=tuple(actual.move_history),
            detail="expected board state reached",
        )
