"""PGN parsing, replay, and serialization."""

from __future__ import annotations

import io
from collections.abc import Mapping
from dataclasses import dataclass, field

import chess
import chess.pgn

from chess_ai.chess.fen_manager import FenManager
from chess_ai.core.config import ChessSettings
from chess_ai.errors import IllegalMoveError, InvalidPgnError


@dataclass(slots=True)
class GameRecord:
    initial_fen: str
    final_fen: str
    moves_san: list[str] = field(default_factory=list)
    moves_uci: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    result: str | None = None
    warnings: list[str] = field(default_factory=list)
    board: chess.Board | None = None


def parse_pgn(
    text: str,
    *,
    settings: ChessSettings | None = None,
    fen_manager: FenManager | None = None,
) -> GameRecord:
    config = settings or ChessSettings()
    manager = fen_manager or FenManager(config)
    if len(text) > config.max_pgn_chars:
        raise InvalidPgnError(
            "PGN exceeds the configured size limit",
            details={"chars": len(text), "limit": config.max_pgn_chars},
        )
    try:
        game = chess.pgn.read_game(io.StringIO(text))
    except Exception as exc:
        raise InvalidPgnError("PGN could not be parsed", details={"error": str(exc)}) from exc
    if game is None:
        raise InvalidPgnError("PGN contains no game")
    if game.errors:
        raise InvalidPgnError(
            "PGN contains illegal or malformed moves",
            details={"errors": [str(error) for error in game.errors[:5]]},
        )
    moves = list(game.mainline_moves())
    if not moves and not _meaningful_headers(game.headers):
        raise InvalidPgnError("PGN contains neither meaningful headers nor moves")
    initial_fen = game.headers.get("FEN") or chess.STARTING_FEN
    board = manager.parse(initial_fen)
    if len(moves) > config.max_history_moves:
        raise InvalidPgnError(
            "PGN exceeds the configured move limit",
            details={"moves": len(moves), "limit": config.max_history_moves},
        )
    moves_san: list[str] = []
    moves_uci: list[str] = []
    for move in moves:
        if move not in board.legal_moves:
            raise InvalidPgnError(
                "PGN replay produced an illegal move",
                details={"uci": move.uci()},
            )
        moves_san.append(board.san(move))
        moves_uci.append(move.uci())
        board.push(move)
    return GameRecord(
        initial_fen=initial_fen,
        final_fen=board.fen(),
        moves_san=moves_san,
        moves_uci=moves_uci,
        headers=dict(game.headers),
        result=game.headers.get("Result"),
        board=board,
    )


def serialize_pgn(
    moves_san: list[str],
    *,
    initial_fen: str | None = None,
    headers: dict[str, str] | None = None,
) -> str:
    game = chess.pgn.Game()
    if headers:
        game.headers.update(headers)
    if initial_fen and initial_fen != chess.STARTING_FEN:
        game.headers["SetUp"] = "1"
        game.headers["FEN"] = initial_fen
        board = chess.Board(initial_fen)
    else:
        board = chess.Board()
    node: chess.pgn.GameNode = game
    for san in moves_san:
        try:
            move = board.parse_san(san)
        except ValueError as exc:
            raise IllegalMoveError(
                "cannot serialize PGN with an illegal SAN move",
                details={"san": san},
            ) from exc
        node = node.add_variation(move)
        board.push(move)
    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=False)
    return game.accept(exporter)


def _meaningful_headers(headers: Mapping[str, str]) -> bool:
    defaults = {"?", "????.??.??", "*"}
    return any(
        key not in {"Event", "Site", "Date", "Round", "White", "Black", "Result"}
        or str(value) not in defaults
        for key, value in headers.items()
    )


def replay_moves(
    initial_fen: str,
    moves: list[str],
    *,
    notation: str = "san",
    fen_manager: FenManager | None = None,
) -> chess.Board:
    manager = fen_manager or FenManager()
    board = manager.parse(initial_fen)
    for value in moves:
        try:
            move = board.parse_san(value) if notation == "san" else chess.Move.from_uci(value)
        except ValueError as exc:
            raise IllegalMoveError(
                "move history could not be replayed",
                details={"move": value[:80], "notation": notation},
            ) from exc
        if move not in board.legal_moves:
            raise IllegalMoveError(
                "move history contains an illegal move",
                details={"move": value[:80], "notation": notation},
            )
        board.push(move)
    return board


def position_history(
    initial_fen: str,
    moves: list[str],
    *,
    notation: str = "san",
) -> tuple[str, ...]:
    board = FenManager().parse(initial_fen)
    fens = [board.fen()]
    for value in moves:
        move = board.parse_san(value) if notation == "san" else chess.Move.from_uci(value)
        board.push(move)
        fens.append(board.fen())
    return tuple(fens)
