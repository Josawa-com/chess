"""Browser-to-chess adapter and reconciliation tests without Chrome."""

from __future__ import annotations

import json

import chess

from chess_ai.chess.board_observation import ObservationCompleteness
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.observation_reconciler import board_piece_map, reconcile
from chess_ai.chess.position_confidence import ConfidenceLevel, confidence_for
from chess_ai.contracts import DOMElementSummary, PageSnapshot

START = chess.STARTING_FEN


def _snapshot(
    *,
    current_fen: str | None,
    initial_fen: str | None,
    moves: list[str] | None,
    side: str | None,
    display_fen: str | None = None,
) -> PageSnapshot:
    root_data = {
        "data-chess-fixture": "local",
        "data-orientation": "white",
    }
    if current_fen is not None:
        root_data["data-current-fen"] = current_fen
    if initial_fen is not None:
        root_data["data-initial-fen"] = initial_fen
    if moves is not None:
        root_data["data-move-history"] = json.dumps(moves)
    if side is not None:
        root_data["data-side-to-move"] = side
    elements = [
        DOMElementSummary(
            ref="root",
            tag="div",
            selector="#chess-fixture",
            element_id="chess-fixture",
            data_attributes=root_data,
        )
    ]
    board = chess.Board(display_fen or current_fen or chess.STARTING_FEN)
    pieces = board_piece_map(board)
    for index in range(64):
        square = chess.square_name(index)
        data: dict[str, str] = {"data-square": square}
        if square in pieces:
            data["data-piece"] = pieces[square]
        elements.append(
            DOMElementSummary(
                ref=f"sq-{square}",
                tag="div",
                selector=f'[data-square="{square}"]',
                data_attributes=data,
            )
        )
    return PageSnapshot(
        tab_id="ABCD1234",
        url="http://127.0.0.1:8000/fixture",
        title="Chess fixture",
        elements=tuple(elements),
    )


async def test_complete_current_fen_observation() -> None:
    snapshot = _snapshot(
        current_fen=START,
        initial_fen=START,
        moves=[],
        side="white",
    )
    observation = await LocalFixtureChessAdapter().observe(snapshot)
    assert observation.observation_completeness is ObservationCompleteness.COMPLETE
    assert observation.current_fen == START
    assert observation.board_elements == 64
    assert observation.observation_confidence == 1.0
    assert observation.analysis_ready is True


async def test_history_reconstruction_when_current_fen_absent() -> None:
    current = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
    snapshot = _snapshot(
        current_fen=None,
        initial_fen=START,
        moves=["e4", "e5", "Nf3"],
        side="black",
        display_fen=current,
    )
    observation = await LocalFixtureChessAdapter().observe(snapshot)
    assert observation.observation_completeness is ObservationCompleteness.COMPLETE
    assert observation.current_fen == current
    assert observation.metadata["current_fen_source"] == "history"
    assert observation.observation_confidence == 0.95


async def test_position_only_is_incomplete_and_synthetic() -> None:
    display = "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2"
    snapshot = _snapshot(
        current_fen=None,
        initial_fen=None,
        moves=None,
        side=None,
        display_fen=display,
    )
    observation = await LocalFixtureChessAdapter().observe(snapshot)
    assert observation.observation_completeness is ObservationCompleteness.INCOMPLETE
    assert observation.analysis_ready is False
    assert observation.side_to_move == "white"
    assert "side_to_move_unknown_synthetic" in observation.warnings
    assert "castling_rights_unknown" in observation.warnings
    assert observation.metadata["position_mode"] == "position_only"
    assert confidence_for(observation).level is ConfidenceLevel.LOW


async def test_desync_between_fen_and_displayed_pieces() -> None:
    display = "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2"
    snapshot = _snapshot(
        current_fen=START,
        initial_fen=START,
        moves=[],
        side="white",
        display_fen=display,
    )
    observation = await LocalFixtureChessAdapter().observe(snapshot)
    assert observation.observation_completeness is ObservationCompleteness.POSITION_DESYNC
    assert observation.observation_confidence == 0.0
    assert any("POSITION_DESYNC" in warning for warning in observation.warnings)
    assert confidence_for(observation).level is ConfidenceLevel.NONE


async def test_invalid_current_fen_is_reported() -> None:
    snapshot = _snapshot(
        current_fen="not-a-fen",
        initial_fen=START,
        moves=[],
        side="white",
        display_fen=START,
    )
    observation = await LocalFixtureChessAdapter().observe(snapshot)
    assert observation.observation_completeness is ObservationCompleteness.INVALID
    assert observation.current_fen == "not-a-fen"


async def test_missing_root_is_invalid() -> None:
    snapshot = PageSnapshot(tab_id="ABCD1234", url="http://local", title="No board")
    observation = await LocalFixtureChessAdapter().observe(snapshot)
    assert observation.observation_completeness is ObservationCompleteness.INVALID


def test_reconcile_detects_piece_and_fen_mismatch() -> None:
    board = chess.Board(START)
    observed = board_piece_map(
        chess.Board("rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2")
    )
    result = reconcile(
        board=board,
        observed_pieces=observed,
        observed_side="black",
        observed_fen=START,
        fen_manager=FenManager(),
        completeness=ObservationCompleteness.COMPLETE,
    )
    assert result.status is ObservationCompleteness.POSITION_DESYNC
    assert result.matches is False
    assert result.piece_mismatches
    assert result.resync_required is True
