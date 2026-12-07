"""Local training game state: player at the top, bot at the bottom."""

from __future__ import annotations

import threading
from typing import Literal, Protocol

import chess

from chess_ai.chess.game_status import game_status
from chess_ai.errors import ChessAIError
from chess_ai.trainer.engine import BotMove

PlayerColor = Literal["white", "black"]
PIECE_LETTERS = "KQRBNP"


class BotProtocol(Protocol):
    label: str

    @property
    def available(self) -> bool: ...

    def choose_move(self, fen: str) -> BotMove: ...

    def close(self) -> None: ...


class TrainerGame:
    def __init__(self, bot: BotProtocol, *, player_color: PlayerColor = "white") -> None:
        self._bot = bot
        self._lock = threading.RLock()
        self._board = chess.Board()
        self._player_color: PlayerColor = player_color
        self._history: list[str] = []
        self._player_history: list[str] = []
        self._bot_history: list[str] = []
        self._move_owners: list[str] = []
        self._last_move: dict[str, object] | None = None
        self._engine_info: dict[str, object] | None = None
        self._message = ""
        self._engine_error = ""
        self._resigned = False

    @property
    def player_color(self) -> PlayerColor:
        return self._player_color

    def start(self, color: PlayerColor) -> dict[str, object]:
        with self._lock:
            self._player_color = color
            self._board = chess.Board()
            self._history = []
            self._player_history = []
            self._bot_history = []
            self._move_owners = []
            self._last_move = None
            self._engine_info = None
            self._message = f"Anda bermain {color}. Anda di atas, bot di bawah."
            self._engine_error = ""
            self._resigned = False
            return self.state()

    def state(self) -> dict[str, object]:
        with self._lock:
            status = game_status(self._board)
            player_turn = self._player_turn()
            game_over = status.game_over or self._resigned
            return {
                "player_color": self._player_color,
                "top_color": self._player_color,
                "bot_color": _opposite(self._player_color),
                "fen": self._board.fen(),
                "turn": "white" if self._board.turn == chess.WHITE else "black",
                "player_turn": player_turn,
                "status": "resigned" if self._resigned else _status_label(status),
                "game_over": game_over,
                "result": (
                    ("0-1" if self._player_color == "white" else "1-0")
                    if self._resigned
                    else status.result
                ),
                "termination": "resigned" if self._resigned else status.termination,
                "history": list(self._history),
                "player_history": list(self._player_history),
                "bot_history": list(self._bot_history),
                "last_move": self._last_move,
                "legal": self._legal_moves()
                if player_turn and not game_over
                else [],
                "rows": self._rows(),
                "engine": self._engine_info,
                "engine_available": self._bot.available,
                "engine_label": self._bot.label,
                "message": self._message,
                "engine_error": self._engine_error,
            }

    def apply_move(
        self,
        source: str,
        destination: str,
        promotion: str | None = None,
    ) -> dict[str, object]:
        with self._lock:
            if self._resigned or self._board.is_game_over(claim_draw=True):
                raise ChessAIError("game is already over")
            if not self._player_turn():
                raise ChessAIError("it is not the player's turn")
            if not _valid_square(source) or not _valid_square(destination):
                raise ChessAIError("invalid square")
            move = self._find_move(source, destination, promotion)
            san = self._board.san(move)
            self._board.push(move)
            self._history.append(san)
            self._player_history.append(san)
            self._move_owners.append("player")
            self._last_move = {
                "from": source,
                "to": destination,
                "promotion": promotion,
                "san": san,
                "by": "player",
            }
            self._message = f"Anda: {san}"
            self._engine_error = ""
            return self.state()

    def bot_move(self) -> dict[str, object]:
        with self._lock:
            if self._bot_turn() and not self._board.is_game_over(claim_draw=True):
                self._bot_move_locked()
            return self.state()

    def retry_bot(self) -> dict[str, object]:
        return self.bot_move()

    def undo(self) -> dict[str, object]:
        with self._lock:
            if not self._history:
                self._message = "Tidak ada langkah untuk dibatalkan."
                return self.state()
            removed = 0
            while self._history and removed < 2:
                self._board.pop()
                removed_san = self._history.pop()
                owner = self._move_owners.pop() if self._move_owners else "player"
                if owner == "bot":
                    if self._bot_history:
                        self._bot_history.pop()
                elif self._player_history:
                    self._player_history.pop()
                del removed_san
                removed += 1
                if self._player_turn():
                    break
            if not self._player_turn():
                self._board = chess.Board()
                self._history = []
                self._player_history = []
                self._bot_history = []
                self._move_owners = []
                self._last_move = None
                self._engine_info = None
                self._message = "Posisi dikembalikan ke awal."
                self._resigned = False
                return self.state()
            self._last_move = _last_move_from_board(self._board)
            self._engine_info = None
            self._engine_error = ""
            self._resigned = False
            self._message = "Langkah terakhir dibatalkan."
            return self.state()

    def close(self) -> None:
        with self._lock:
            self._bot.close()

    def resign(self) -> dict[str, object]:
        with self._lock:
            if not self._board.is_game_over(claim_draw=True):
                self._resigned = True
            self._message = "Anda menyerah. Klik 'Game Baru' untuk bermain lagi."
            self._engine_info = None
            return self.state()

    def _find_move(
        self,
        source: str,
        destination: str,
        promotion: str | None,
    ) -> chess.Move:
        base = chess.Move.from_uci(source + destination)
        if base in self._board.legal_moves:
            return base
        choice = (promotion or "q").lower()
        if choice not in {"q", "r", "b", "n"}:
            raise ChessAIError("invalid promotion piece")
        promoted = chess.Move.from_uci(source + destination + choice)
        if promoted in self._board.legal_moves:
            return promoted
        raise ChessAIError("illegal move")

    def _bot_move_locked(self) -> None:
        if not self._bot_turn() or self._board.is_game_over(claim_draw=True):
            return
        try:
            bot_move = self._bot.choose_move(self._board.fen())
            move = chess.Move.from_uci(bot_move.uci)
            if move not in self._board.legal_moves:
                raise ChessAIError("bot produced an illegal move")
            san = self._board.san(move)
            self._board.push(move)
            self._history.append(san)
            self._bot_history.append(san)
            self._move_owners.append("bot")
            self._last_move = {
                "from": chess.square_name(move.from_square),
                "to": chess.square_name(move.to_square),
                "promotion": chess.piece_symbol(move.promotion)
                if move.promotion
                else None,
                "san": san,
                "by": "bot",
            }
            self._engine_info = {
                "name": self._bot.label,
                "evaluation": bot_move.evaluation,
                "depth": bot_move.depth,
                "elapsed_seconds": bot_move.elapsed_seconds,
                "move": san,
            }
            self._message = f"Bot: {san}"
            self._engine_error = ""
        except Exception as exc:
            self._engine_error = str(exc)
            self._message = "Bot gagal berpikir. Klik 'Coba Bot Lagi'."

    def _player_turn(self) -> bool:
        return (self._board.turn == chess.WHITE) == (self._player_color == "white")

    def _bot_turn(self) -> bool:
        return not self._player_turn()

    def _legal_moves(self) -> list[dict[str, str | None]]:
        moves: list[dict[str, str | None]] = []
        for move in self._board.legal_moves:
            moves.append(
                {
                    "from": chess.square_name(move.from_square),
                    "to": chess.square_name(move.to_square),
                    "promotion": chess.piece_symbol(move.promotion)
                    if move.promotion
                    else None,
                }
            )
        return moves

    def _rows(self) -> list[list[dict[str, object]]]:
        rows: list[list[dict[str, object]]] = []
        for row in range(8):
            # Rotate the player's normal bottom view by 180 degrees so their pieces
            # sit at the top while their own left/right perspective is preserved.
            # White sees files h..a; Black sees files a..h.
            if self._player_color == "white":
                rank = row + 1
                files = [chr(ord("a") + index) for index in range(7, -1, -1)]
            else:
                rank = 8 - row
                files = [chr(ord("a") + index) for index in range(8)]
            cells: list[dict[str, object]] = []
            for file_name in files:
                square = f"{file_name}{rank}"
                piece = self._board.piece_at(chess.parse_square(square))
                code = None
                if piece is not None:
                    code = ("w" if piece.color == chess.WHITE else "b") + piece.symbol().upper()
                file_index = ord(file_name) - ord("a")
                cells.append(
                    {
                        "square": square,
                        "piece": code,
                        "light": (file_index + rank) % 2 == 0,
                    }
                )
            rows.append(cells)
        return rows


def _opposite(color: PlayerColor) -> PlayerColor:
    return "black" if color == "white" else "white"


def _valid_square(value: str) -> bool:
    if len(value) != 2:
        return False
    return "a" <= value[0] <= "h" and "1" <= value[1] <= "8"


def _status_label(status: object) -> str:
    if getattr(status, "checkmate", False):
        return "checkmate"
    if getattr(status, "stalemate", False):
        return "stalemate"
    if getattr(status, "insufficient_material", False):
        return "draw"
    if getattr(status, "game_over", False):
        return "game over"
    if getattr(status, "check", False):
        return "check"
    return "normal"


def _last_move_from_board(board: chess.Board) -> dict[str, object] | None:
    if not board.move_stack:
        return None
    move = board.peek()
    return {
        "from": chess.square_name(move.from_square),
        "to": chess.square_name(move.to_square),
        "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
        "san": "",
        "by": "unknown",
    }
