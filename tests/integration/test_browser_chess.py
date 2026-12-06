"""Real Chrome + Phase 2 observer + Phase 3 chess adapter integration."""

from __future__ import annotations

from pathlib import Path

import chess
import pytest

from chess_ai.bootstrap import create_browser_connector
from chess_ai.chess.board_observation import ObservationCompleteness
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_status import game_status
from chess_ai.chess.observation_reconciler import reconcile
from tests.browser_support import (
    CHESS_FIXTURE_DIR,
    LocalFixtureServer,
    chrome_available,
    make_settings,
)

pytestmark = [pytest.mark.integration, pytest.mark.browser, pytest.mark.live_chrome]

SCENARIOS = {
    "start": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "normal": "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
    "capture": "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2",
    "check": "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1",
    "checkmate": "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",
    "castling": "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQ1RK1 b kq - 5 4",
    "en_passant": "rnbqkbnr/1pp1pppp/p2P4/8/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 3",
    "promotion": "1Q2k3/8/8/8/8/8/6K1/8 b - - 0 1",
    "stalemate": "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
    "draw": "8/8/8/8/8/8/4K3/7k w - - 100 80",
}


def _skip_if_unavailable() -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")


async def test_browser_fixture_to_valid_fen_and_reconciliation(tmp_path: Path) -> None:
    _skip_if_unavailable()
    settings = make_settings(tmp_path)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    fen_manager = FenManager(settings.chess)
    try:
        with LocalFixtureServer(CHESS_FIXTURE_DIR) as server:
            await connector.launch()
            await connector.connect()
            tab_id, page = await connector.open_page()
            try:
                for scenario, expected_fen in SCENARIOS.items():
                    await page.goto(
                        server.base_url + f"/index.html?scenario={scenario}",
                        wait_until="domcontentloaded",
                    )
                    snapshot = await connector.inspect(tab_id)
                    assert adapter.supports(snapshot) is True
                    observation = await adapter.observe(snapshot)
                    assert observation.board_elements == 64
                    assert observation.piece_positions
                    assert observation.observation_completeness is ObservationCompleteness.COMPLETE
                    assert observation.current_fen == fen_manager.normalize(expected_fen)
                    assert observation.analysis_ready is True

                    board = fen_manager.parse(observation.current_fen or expected_fen)
                    reconciliation = reconcile(
                        board=board,
                        observed_pieces=observation.piece_positions,
                        observed_side=observation.side_to_move,
                        observed_fen=observation.current_fen,
                        fen_manager=fen_manager,
                        completeness=ObservationCompleteness.COMPLETE,
                    )
                    assert reconciliation.matches is True
                    assert reconciliation.status is ObservationCompleteness.COMPLETE

                    if scenario == "check":
                        assert game_status(board).check is True
                    if scenario == "checkmate":
                        assert game_status(board).checkmate is True
                    if scenario == "stalemate":
                        assert game_status(board).stalemate is True
                    if scenario == "draw":
                        assert game_status(board).insufficient_material is True

                await page.goto(
                    server.base_url + "/index.html?scenario=desync",
                    wait_until="domcontentloaded",
                )
                snapshot = await connector.inspect(tab_id)
                desync = await adapter.observe(snapshot)
                assert (
                    desync.observation_completeness
                    is ObservationCompleteness.POSITION_DESYNC
                )
                assert desync.analysis_ready is False

                await page.goto(
                    server.base_url + "/index.html?scenario=position_only",
                    wait_until="domcontentloaded",
                )
                snapshot = await connector.inspect(tab_id)
                incomplete = await adapter.observe(snapshot)
                assert (
                    incomplete.observation_completeness
                    is ObservationCompleteness.INCOMPLETE
                )
                assert incomplete.analysis_ready is False
                assert "side_to_move_unknown_synthetic" in incomplete.warnings
                assert "castling_rights_unknown" in incomplete.warnings
            finally:
                await connector.disconnect()
    finally:
        await connector.stop()


async def test_browser_fixture_promotion_and_castling_pieces(tmp_path: Path) -> None:
    _skip_if_unavailable()
    settings = make_settings(tmp_path)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    try:
        with LocalFixtureServer(CHESS_FIXTURE_DIR) as server:
            await connector.launch()
            await connector.connect()
            tab_id, page = await connector.open_page()
            try:
                for scenario in ("castling", "en_passant", "promotion"):
                    await page.goto(
                        server.base_url + f"/index.html?scenario={scenario}",
                        wait_until="domcontentloaded",
                    )
                    observation = await adapter.observe(
                        await connector.inspect(tab_id)
                    )
                    board = chess.Board(observation.current_fen or "")
                    assert board.is_valid()
                    assert observation.move_history
            finally:
                await connector.disconnect()
    finally:
        await connector.stop()
