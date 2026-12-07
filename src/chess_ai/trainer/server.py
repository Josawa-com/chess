"""Local-only browser training server for the player-vs-bot board."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import urlparse

from chess_ai.core.config import Settings
from chess_ai.errors import ChessAIError
from chess_ai.trainer.engine import StockfishBot
from chess_ai.trainer.game import BotProtocol, TrainerGame

_ASSETS = Path(__file__).resolve().parent / "assets"
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class TrainerServer:
    def __init__(
        self,
        settings: Settings,
        *,
        host: str = "127.0.0.1",
        port: int = 8766,
        time_s: float = 3.0,
        depth: int = 24,
        bot: BotProtocol | None = None,
        player_color: str = "white",
    ) -> None:
        if host not in _LOOPBACK:
            raise ChessAIError("trainer host must be loopback-only")
        self._settings = settings
        self._host = host
        self._port = port
        selected_bot: BotProtocol = (
            bot
            if bot is not None
            else cast(
                BotProtocol,
                StockfishBot(settings.engine, time_s=time_s, depth=depth),
            )
        )
        self._game = TrainerGame(
            selected_bot,
            player_color="black" if player_color == "black" else "white",
        )
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        if self._server is None:
            return f"http://{self._host}:{self._port}"
        return f"http://{self._host}:{int(self._server.server_address[1])}"

    @property
    def game(self) -> TrainerGame:
        return self._game

    def start(self) -> TrainerServer:
        game = self._game
        assets = _ASSETS

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                if path == "/api/state":
                    self._json(200, game.state())
                    return
                if path == "/api/health":
                    state = game.state()
                    self._json(
                        200,
                        {
                            "ok": bool(state["engine_available"]),
                            "engine": state["engine_label"],
                            "available": state["engine_available"],
                        },
                    )
                    return
                if path in {"", "/", "/index.html"}:
                    self._asset("index.html", "text/html; charset=utf-8")
                    return
                if path == "/app.css":
                    self._asset("app.css", "text/css; charset=utf-8")
                    return
                if path == "/app.js":
                    self._asset("app.js", "application/javascript; charset=utf-8")
                    return
                self.send_error(404)

            def do_POST(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                try:
                    payload = self._read_json()
                    if path == "/api/start":
                        color = str(payload.get("color") or "white").lower()
                        if color not in {"white", "black"}:
                            raise ChessAIError("color must be white or black")
                        state = game.start(color)  # type: ignore[arg-type]
                    elif path == "/api/move":
                        state = game.apply_move(
                            str(payload.get("from") or ""),
                            str(payload.get("to") or ""),
                            str(payload.get("promotion") or "") or None,
                        )
                    elif path == "/api/bot":
                        state = game.bot_move()
                    elif path == "/api/undo":
                        state = game.undo()
                    elif path == "/api/retry":
                        state = game.retry_bot()
                    elif path == "/api/resign":
                        state = game.resign()
                    else:
                        self.send_error(404)
                        return
                    self._json(200, state)
                except ChessAIError as exc:
                    self._json(400, {"error": exc.message})
                except Exception as exc:
                    self._json(500, {"error": str(exc)})

            def _read_json(self) -> dict[str, object]:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 65536:
                    raise ChessAIError("request too large")
                raw = self.rfile.read(max(0, length))
                if not raw:
                    return {}
                try:
                    parsed = json.loads(raw)
                except ValueError as exc:
                    raise ChessAIError("invalid JSON") from exc
                if not isinstance(parsed, dict):
                    raise ChessAIError("JSON body must be an object")
                return parsed

            def _json(self, status: int, payload: dict[str, object]) -> None:
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self._security_headers()
                self.end_headers()
                self.wfile.write(data)

            def _asset(self, name: str, content_type: str) -> None:
                path = assets / Path(name).name
                if not path.is_file():
                    self.send_error(404)
                    return
                data = path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self._security_headers()
                self.end_headers()
                self.wfile.write(data)

            def _security_headers(self) -> None:
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "script-src 'self'; img-src 'self' data:; connect-src 'self'",
                )

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request: object, client_address: object) -> None:
                return

        self._server = Server((self._host, self._port), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            daemon=True,
            name="nexus-trainer",
        )
        self._thread.start()
        return self

    def wait_forever(self) -> None:
        server = self._server
        if server is None:
            raise ChessAIError("trainer server has not started")
        try:
            server.serve_forever()
        finally:
            self.stop()

    def serve_forever(self) -> None:
        self.start()
        self.wait_forever()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._server = None
        self._thread = None
        self._game.close()

