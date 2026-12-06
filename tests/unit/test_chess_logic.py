"""Chess rules, FEN, PGN, move validation, and history tests."""

from __future__ import annotations

import chess
import pytest

from chess_ai.chess.board_state import BoardState
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_history import parse_pgn, replay_moves, serialize_pgn
from chess_ai.chess.game_status import game_status
from chess_ai.chess.move_validator import (
    is_legal_san,
    is_legal_uci,
    parse_san,
    parse_uci,
)
from chess_ai.chess.position_processor import PositionProcessor
from chess_ai.errors import IllegalMoveError, InvalidFenError, InvalidPgnError

START = chess.STARTING_FEN


def test_fen_start_round_trip() -> None:
    manager = FenManager()
    result = manager.validate(START)
    assert result.valid is True
    assert result.normalized == START
    assert result.side_to_move == "white"
    assert result.castling == "KQkq"
    assert result.halfmove_clock == 0
    assert result.fullmove_number == 1


def test_fen_preserves_all_six_fields() -> None:
    fen = "rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 7 42"
    result = FenManager().validate(fen)
    assert result.valid is True
    assert result.castling == "KQkq"
    assert result.en_passant == "d6"
    assert result.halfmove_clock == 7
    assert result.fullmove_number == 42


def test_invalid_fen_is_rejected() -> None:
    with pytest.raises(InvalidFenError):
        FenManager().parse("not a fen")


def test_illegal_position_is_rejected() -> None:
    result = FenManager().validate("8/8/8/8/8/8/8/8 w - - 0 1")
    assert result.valid is False


def test_from_pieces_builds_synthetic_fen() -> None:
    board = FenManager().from_pieces(
        {"e1": "wK", "e8": "bK", "e2": "wR"},
        side_to_move="black",
    )
    assert board.turn == chess.BLACK
    assert board.piece_at(chess.E2) == chess.Piece(chess.ROOK, chess.WHITE)
    assert board.fen().split()[1:] == ["b", "-", "-", "0", "1"]


def test_san_and_uci_move_validation() -> None:
    board = chess.Board()
    assert parse_san(board, "e4").uci() == "e2e4"
    assert parse_uci(board, "e2e4").uci() == "e2e4"
    assert is_legal_san(board, "e4")
    assert is_legal_uci(board, "e2e4")
    with pytest.raises(IllegalMoveError):
        parse_san(board, "e5")
    with pytest.raises(IllegalMoveError):
        parse_uci(board, "e2e5")


def test_apply_moves_and_castling() -> None:
    state = BoardState.initial()
    for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"):
        state = PositionProcessor().apply_san(state, san)
    script = PositionProcessor().apply_san(state, "O-O")
    assert script.fen.split()[2] == "kq"
    assert script.board.piece_at(chess.G1) == chess.Piece(chess.KING, chess.WHITE)
    assert script.board.piece_at(chess.F1) == chess.Piece(chess.ROOK, chess.WHITE)


def test_en_passant_move() -> None:
    fen = "rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3"
    board = chess.Board(fen)
    move = parse_san(board, "exd6")
    assert board.is_en_passant(move)
    board.push(move)
    assert board.piece_at(chess.D6) == chess.Piece(chess.PAWN, chess.WHITE)
    assert board.piece_at(chess.D5) is None


def test_promotion() -> None:
    board = chess.Board("4k3/1P6/8/8/8/8/6K1/8 w - - 0 1")
    move = parse_uci(board, "b7b8q")
    board.push(move)
    assert board.piece_at(chess.B8) == chess.Piece(chess.QUEEN, chess.WHITE)


def test_check_checkmate_and_stalemate_status() -> None:
    check = game_status(chess.Board("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1"))
    assert check.check is True
    assert check.checkmate is False

    mate_board = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
    mate = game_status(mate_board)
    assert mate.check is True
    assert mate.checkmate is True
    assert mate.game_over is True

    stale = game_status(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))
    assert stale.stalemate is True

    draw = game_status(chess.Board("8/8/8/8/8/8/4K3/7k w - - 0 1"))
    assert draw.insufficient_material is True


def test_repetition_status() -> None:
    board = chess.Board()
    for san in ("Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"):
        board.push_san(san)
    status = game_status(board)
    assert status.repetition is True
    assert status.can_claim_draw is True


def test_pgn_parse_and_serialize() -> None:
    pgn = """[Event "Test"]
[Site "Local"]
[Date "2026.12.06"]
[Round "1"]
[White "White"]
[Black "Black"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0
"""
    record = parse_pgn(pgn)
    assert record.moves_san[:3] == ["e4", "e5", "Nf3"]
    assert record.final_fen.startswith("r1bqkbnr")
    serialized = serialize_pgn(record.moves_san, headers=record.headers)
    reparsed = parse_pgn(serialized)
    assert reparsed.final_fen == record.final_fen
    assert reparsed.moves_uci == record.moves_uci


def test_replay_history() -> None:
    board = replay_moves(START, ["e4", "e5", "Nf3"])
    assert board.fullmove_number == 2
    assert board.turn == chess.BLACK


def test_malformed_pgn_is_rejected() -> None:
    with pytest.raises(InvalidPgnError):
        parse_pgn("this is not a pgn")


def test_illegal_pgn_move_is_rejected() -> None:
    pgn = """[Event "Bad"]
[Result "*"]

1. e4 e5 2. Qh5 Nc6 3. Qxf8 1-0
"""
    with pytest.raises(InvalidPgnError):
        parse_pgn(pgn)


def test_position_processor_pgn_and_uci() -> None:
    processor = PositionProcessor()
    state = processor.from_fen(START)
    updated = processor.apply_uci(state, "e2e4")
    assert updated.fen != START
    assert updated.moves_uci == ["e2e4"]
    pgn = processor.to_pgn(updated)
    record, restored = processor.from_pgn(pgn)
    assert record.final_fen == updated.fen
    assert restored.fen == updated.fen
