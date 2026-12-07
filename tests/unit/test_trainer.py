"""Local trainer game and loopback server tests using a fake bot."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import chess
import pytest

from chess_ai.errors import ChessAIError
from chess_ai.trainer.engine import BotMove
from chess_ai.trainer.game import TrainerGame
from chess_ai.trainer.server import TrainerServer


class FakeBot:
    label = "FakeBot"
    available = True

    def choose_move(self, fen: str) -> BotMove:
        board = chess.Board(fen)
        move = next(iter(board.legal_moves))
        san = board.san(move)
        return BotMove(
            uci=move.uci(),
            san=san,
            evaluation="+0.10",
            depth=10,
            elapsed_seconds=0.01,
        )

    def close(self) -> None:
        return None


def _game(color: str = "white") -> TrainerGame:
    return TrainerGame(FakeBot(), player_color=color)  # type: ignore[arg-type]


def test_player_white_is_at_top_and_bot_replies() -> None:
    game = _game("white")
    state = game.start("white")
    top = state["rows"][0]
    assert [cell["square"] for cell in top[:3]] == ["a1", "b1", "c1"]
    assert all(str(cell["piece"]).startswith("w") for cell in top)
    assert state["player_turn"] is True

    state = game.apply_move("e2", "e4")
    assert len(state["history"]) == 1
    assert state["history"][0] == "e4"
    assert state["player_turn"] is False
    state = game.bot_move()
    assert len(state["history"]) == 2
    assert state["player_turn"] is True
    assert state["engine"]["name"] == "FakeBot"


def test_player_black_is_at_top_and_bot_moves_first() -> None:
    game = _game("black")
    state = game.start("black")
    top = state["rows"][0]
    assert [cell["square"] for cell in top[:3]] == ["h8", "g8", "f8"]
    assert all(str(cell["piece"]).startswith("b") for cell in top)
    assert state["bot_color"] == "white"
    assert len(state["history"]) == 0
    state = game.bot_move()
    assert len(state["history"]) == 1
    assert state["player_turn"] is True


def test_illegal_move_is_rejected_without_changing_position() -> None:
    game = _game("white")
    game.start("white")
    before = game.state()["fen"]
    with pytest.raises(ChessAIError):
        game.apply_move("e2", "e5")
    assert game.state()["fen"] == before


def test_undo_removes_player_and_bot_move() -> None:
    game = _game("white")
    game.start("white")
    game.apply_move("e2", "e4")
    state = game.undo()
    assert state["history"] == []
    assert state["player_turn"] is True
    assert state["fen"] == chess.STARTING_FEN


def test_resign_ends_the_game() -> None:
    game = _game("white")
    game.start("white")
    state = game.resign()
    assert state["game_over"] is True
    assert state["status"] == "resigned"
    assert state["result"] == "0-1"
    assert state["legal"] == []


def _request(url: str, *, data: dict[str, object] | None = None):
    payload = json.dumps(data).encode("utf-8") if data is not None else None
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read(), response.headers.get_content_type()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get_content_type()


def test_trainer_server_serves_ui_and_loopback_api() -> None:
    server = TrainerServer(
        __import__("chess_ai.core.config", fromlist=["Settings"]).Settings(),
        port=0,
        bot=FakeBot(),  # type: ignore[arg-type]
    ).start()
    try:
        status, body, content_type = _request(server.base_url + "/")
        assert status == 200
        assert "Latihan Catur" in body.decode("utf-8")
        assert content_type == "text/html"

        status, body, _ = _request(server.base_url + "/api/state")
        assert status == 200
        assert json.loads(body)["player_color"] == "white"

        status, body, _ = _request(
            server.base_url + "/api/start",
            data={"color": "black"},
        )
        state = json.loads(body)
        assert status == 200
        assert state["player_color"] == "black"
        assert state["bot_color"] == "white"
        assert len(state["history"]) == 0
        status, body, _ = _request(server.base_url + "/api/bot", data={})
        assert status == 200, body
        assert len(json.loads(body)["history"]) == 1

        status, body, _ = _request(
            server.base_url + "/api/move",
            data={"from": "e7", "to": "e5"},
        )
        assert status == 200, body
        assert len(json.loads(body)["history"]) == 2
        status, body, _ = _request(server.base_url + "/api/bot", data={})
        assert status == 200, body
        assert len(json.loads(body)["history"]) == 3

        status, body, _ = _request(server.base_url + "/api/undo", data={})
        assert status == 200
        assert json.loads(body)["player_turn"] is True

        status, body, _ = _request(server.base_url + "/api/health")
        assert status == 200
        assert json.loads(body)["available"] is True
        assert server.game.player_color == "black"
    finally:
        server.stop()
