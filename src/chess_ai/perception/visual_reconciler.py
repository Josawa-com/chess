"""Reconcile DOM and computer-vision board observations."""

from __future__ import annotations

import contextlib

from chess_ai.chess.board_observation import BoardObservation
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.observation_reconciler import board_piece_map
from chess_ai.perception.perception_models import (
    PerceptionStatus,
    VisualBoard,
    VisualReconciliation,
)


class VisualReconciler:
    def __init__(self, fen_manager: FenManager | None = None) -> None:
        self._fen = fen_manager or FenManager()

    def reconcile(
        self,
        *,
        dom: BoardObservation,
        visual: VisualBoard,
    ) -> VisualReconciliation:
        dom_side = dom.side_to_move or "white"
        visual_fen = _visual_fen(self._fen, visual.piece_map, dom_side)
        dom_pieces = dict(dom.piece_positions)
        if dom.current_fen:
            with contextlib.suppress(Exception):
                dom_pieces = board_piece_map(self._fen.parse(dom.current_fen))
        mismatches = tuple(
            sorted(
                square
                for square in set(dom_pieces) | set(visual.piece_map)
                if dom_pieces.get(square) != visual.piece_map.get(square)
            )
        )
        orientation_mismatch = bool(
            dom.board_orientation and dom.board_orientation != visual.orientation
        )
        if visual.status is PerceptionStatus.LOW_CONFIDENCE:
            status = PerceptionStatus.LOW_CONFIDENCE
        elif mismatches or orientation_mismatch:
            status = PerceptionStatus.POSITION_DESYNC
        elif dom.observation_completeness.value == "INCOMPLETE" and not dom.current_fen:
            status = PerceptionStatus.INCOMPLETE
        else:
            status = PerceptionStatus.VALID
        return VisualReconciliation(
            status=status,
            matches=not mismatches and not orientation_mismatch,
            dom_fen=dom.current_fen,
            visual_fen=visual_fen,
            piece_mismatches=mismatches[:32],
            orientation_mismatch=orientation_mismatch,
            warnings=(
                ("piece_placement_mismatch",) if mismatches else ()
            ),
        )


def _visual_fen(
    fen_manager: FenManager,
    piece_map: dict[str, str],
    side: str,
) -> str | None:
    try:
        board = fen_manager.from_pieces(piece_map, side_to_move=side, castling="")
        if board.is_valid():
            return board.fen()
    except Exception:
        return None
    return None
