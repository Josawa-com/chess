"""Real local Stockfish trainer test (no browser is opened)."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest

from chess_ai.core.config import Settings
from chess_ai.trainer.server import TrainerServer

pytestmark = [pytest.mark.integration, pytest.mark.engine, pytest.mark.live_engine]


def _settings(tmp_path: Path) -> Settings:
    engine = Path("engines/stockfish/stockfish.exe").resolve()
    if not engine.is_file():
        pytest.skip("BLOCKED: local Stockfish binary is missing")
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "engine": {"stockfish_path": engine},
        }
    )


def _post(url: str, payload: dict[str, object]) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def test_real_stockfish_replies_to_white_player(tmp_path: Path) -> None:
    server = TrainerServer(
        _settings(tmp_path),
        port=0,
        time_s=0.5,
        depth=10,
    ).start()
    try:
        state = _post(server.base_url + "/api/start", {"color": "white"})
        assert state["player_turn"] is True
        state = _post(
            server.base_url + "/api/move",
            {"from": "e2", "to": "e4"},
        )
        assert len(state["history"]) == 1
        state = _post(server.base_url + "/api/bot", {})
        assert len(state["history"]) == 2
        assert state["engine"]["name"].startswith("Stockfish")
        assert state["engine"]["move"]
        assert state["player_turn"] is True
    finally:
        server.stop()


def test_real_stockfish_moves_first_when_player_is_black(tmp_path: Path) -> None:
    server = TrainerServer(
        _settings(tmp_path),
        port=0,
        time_s=0.5,
        depth=10,
        player_color="black",
    ).start()
    try:
        state = _post(server.base_url + "/api/start", {"color": "black"})
        assert state["player_color"] == "black"
        assert state["bot_color"] == "white"
        assert len(state["history"]) == 0
        state = _post(server.base_url + "/api/bot", {})
        assert len(state["history"]) == 1
        assert state["player_turn"] is True
        top = state["rows"][0]
        assert all(str(cell["piece"]).startswith("b") for cell in top)
    finally:
        server.stop()
