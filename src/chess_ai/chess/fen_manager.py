"""FEN parsing, validation, normalization, and position-only synthesis."""

from __future__ import annotations

import chess
from pydantic import BaseModel, ConfigDict

from chess_ai.core.config import ChessSettings
from chess_ai.errors import InvalidFenError


class FenValidation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    fen: str
    normalized: str | None = None
    error: str | None = None
    side_to_move: str | None = None
    castling: str | None = None
    en_passant: str | None = None
    halfmove_clock: int | None = None
    fullmove_number: int | None = None
    piece_count: int = 0
    warnings: tuple[str, ...] = ()


class FenManager:
    def __init__(self, settings: ChessSettings | None = None) -> None:
        self._settings = settings or ChessSettings()

    @property
    def max_chars(self) -> int:
        return self._settings.max_fen_chars

    def validate(self, fen: str) -> FenValidation:
        text = fen.strip()
        if not text:
            return FenValidation(valid=False, fen=fen, error="FEN is empty")
        if len(text) > self.max_chars:
            return FenValidation(
                valid=False,
                fen=text,
                error=f"FEN exceeds {self.max_chars} characters",
            )
        fields = text.split()
        if len(fields) not in {4, 5, 6}:
            return FenValidation(
                valid=False,
                fen=text,
                error="FEN must contain 4 to 6 space-separated fields",
            )
        try:
            board = chess.Board(text)
        except ValueError as exc:
            return FenValidation(valid=False, fen=text, error=str(exc))
        if not board.is_valid():
            return FenValidation(
                valid=False,
                fen=text,
                error="illegal chess position",
                warnings=tuple(_status_names(board)),
            )
        normalized = board.fen()
        return FenValidation(
            valid=True,
            fen=text,
            normalized=normalized,
            side_to_move="white" if board.turn == chess.WHITE else "black",
            castling=("".join(sorted(board.castling_xfen())) or "-"),
            en_passant=chess.square_name(board.ep_square) if board.ep_square is not None else "-",
            halfmove_clock=board.halfmove_clock,
            fullmove_number=board.fullmove_number,
            piece_count=len(board.piece_map()),
        )

    def parse(self, fen: str) -> chess.Board:
        validation = self.validate(fen)
        if not validation.valid or validation.normalized is None:
            raise InvalidFenError(
                validation.error or "invalid FEN",
                details={"fen": fen[:120]},
            )
        return chess.Board(validation.normalized)

    def normalize(self, fen: str) -> str:
        return self.parse(fen).fen()

    def from_pieces(
        self,
        piece_positions: dict[str, str],
        *,
        side_to_move: str = "white",
        castling: str = "",
        en_passant: str = "-",
        halfmove_clock: int = 0,
        fullmove_number: int = 1,
    ) -> chess.Board:
        board = chess.Board.empty()
        for square_name, piece_code in piece_positions.items():
            try:
                square = chess.parse_square(square_name)
            except ValueError as exc:
                raise InvalidFenError(
                    "invalid square in observed position",
                    details={"square": square_name},
                ) from exc
            piece = _parse_piece_code(piece_code)
            if piece is None:
                raise InvalidFenError(
                    "invalid piece code in observed position",
                    details={"square": square_name, "piece": piece_code},
                )
            board.set_piece_at(square, piece)
        board.turn = chess.WHITE if side_to_move == "white" else chess.BLACK
        board.castling_rights = _parse_castling(castling)
        board.ep_square = None if en_passant in ("", "-") else chess.parse_square(en_passant)
        board.halfmove_clock = halfmove_clock
        board.fullmove_number = fullmove_number
        if not board.is_valid():
            raise InvalidFenError(
                "observed pieces do not form a legal chess position",
                details={"status": _status_names(board)},
            )
        return board


def _parse_piece_code(code: str) -> chess.Piece | None:
    if len(code) != 2:
        return None
    color = (
        chess.WHITE
        if code[0].lower() == "w"
        else chess.BLACK
        if code[0].lower() == "b"
        else None
    )
    if color is None:
        return None
    piece_type = {
        "p": chess.PAWN,
        "n": chess.KNIGHT,
        "b": chess.BISHOP,
        "r": chess.ROOK,
        "q": chess.QUEEN,
        "k": chess.KING,
    }.get(code[1].lower())
    return chess.Piece(piece_type, color) if piece_type is not None else None


def _parse_castling(value: str) -> int:
    rights = 0
    for char in value:
        if char == "K":
            rights |= chess.BB_H1
        elif char == "Q":
            rights |= chess.BB_A1
        elif char == "k":
            rights |= chess.BB_H8
        elif char == "q":
            rights |= chess.BB_A8
    return rights


def _status_names(board: chess.Board) -> list[str]:
    names: list[str] = []
    status = board.status()
    for name in (
        "STATUS_VALID",
        "STATUS_NO_LEGAL_MOVES",
        "STATUS_IMPOSSIBLE_CHECK",
        "STATUS_TOO_MANY_KINGS",
        "STATUS_TOO_MANY_PAWNS",
        "STATUS_INVALID_EP_SQUARE",
        "STATUS_INVALID_CASTLING_RIGHTS",
        "STATUS_OPPOSITE_CHECK",
        "STATUS_EMPTY",
        "STATUS_RACE_CHECK",
        "STATUS_RACE_OVER",
        "STATUS_RACE_MATERIAL",
    ):
        value = getattr(chess, name, None)
        if value is not None and status & value:
            names.append(name.replace("STATUS_", "").lower())
    return names
