"""Local chess execution fixture server tests (loopback only)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

from tests.fixtures.chess_execution.server import FixtureServer

pytestmark = pytest.mark.integration


@pytest.fixture()
def server() -> FixtureServer:
    instance = FixtureServer(host="127.0.0.1", port=0).start()
    try:
        yield instance
    finally:
        instance.stop()


def _get(url: str) -> tuple[int, bytes, str]:
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read(), response.headers.get_content_type()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get_content_type()


def _post(url: str, payload: dict[str, object]) -> tuple[int, dict[str, object]]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_page_and_state_are_served(server: FixtureServer) -> None:
    status, body, content_type = _get(server.base_url + "/index.html")
    assert status == 200
    assert b"data-chess-fixture" in body
    assert content_type == "text/html"

    status, body, content_type = _get(server.base_url + "/api/state")
    payload = json.loads(body)
    assert status == 200
    assert content_type == "application/json"
    assert payload["fen"].startswith("rnbqkbnr")
    assert payload["side"] == "white"
    assert payload["moves"] == []


def test_piece_assets_are_served_from_local_templates(server: FixtureServer) -> None:
    status, body, content_type = _get(server.base_url + "/pieces/wK.png")
    assert status == 200
    assert content_type == "image/png"
    assert body.startswith(b"\x89PNG")

    status, _, _ = _get(server.base_url + "/pieces/not-a-piece.png")
    assert status == 404


def test_reset_can_load_a_custom_position(server: FixtureServer) -> None:
    status, payload = _post(
        server.base_url + "/api/reset",
        {
            "fen": "7k/P7/8/8/8/8/8/K7 w - - 0 1",
            "orientation": "black",
        },
    )
    assert status == 200
    assert payload["fen"] == "7k/P7/8/8/8/8/8/K7 w - - 0 1"
    assert payload["orientation"] == "black"


def test_legal_move_updates_fen_and_history(server: FixtureServer) -> None:
    status, payload = _post(
        server.base_url + "/api/move",
        {"from": "e2", "to": "e4"},
    )
    assert status == 200
    assert payload["moves"] == ["e4"]
    assert payload["side"] == "black"
    assert "4P3" in str(payload["fen"])


def test_illegal_move_is_rejected_without_changing_state(server: FixtureServer) -> None:
    status, payload = _post(
        server.base_url + "/api/move",
        {"from": "e2", "to": "e5"},
    )
    assert status == 400
    assert "illegal" in str(payload["error"])
    _, body, _ = _get(server.base_url + "/api/state")
    state = json.loads(body)
    assert state["moves"] == []


def test_promotion_is_validated_by_python_chess(server: FixtureServer) -> None:
    _post(
        server.base_url + "/api/reset",
        {"fen": "7k/P7/8/8/8/8/8/K7 w - - 0 1"},
    )
    status, payload = _post(
        server.base_url + "/api/move",
        {"from": "a7", "to": "a8", "promotion": "q"},
    )
    assert status == 200
    assert payload["moves"] == ["a8=Q+"]
