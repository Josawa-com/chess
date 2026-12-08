"""Local-only browser training server for the player-vs-bot board."""

from __future__ import annotations

import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import ParseResult, parse_qs, urlparse

from chess_ai.core.config import Settings
from chess_ai.errors import ChessAIError
from chess_ai.trainer.engine import StockfishBot
from chess_ai.trainer.game import BotProtocol, TrainerGame

_ASSETS = Path(__file__).resolve().parent / "assets"
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_LAN_BIND = {"0.0.0.0"}
_TOKEN_COOKIE = "trainer_token"


def lan_ipv4_addresses() -> list[str]:
    """Return usable private IPv4 addresses for the current machine."""
    addresses: list[str] = []

    def add(value: object) -> None:
        ip = str(value)
        if (
            ip
            and not ip.startswith("127.")
            and not ip.startswith("169.254.")
            and ip not in {"0.0.0.0", ""}
            and ip not in addresses
        ):
            addresses.append(ip)

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            add(probe.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return addresses


def lan_urls(port: int, token: str | None = None) -> list[str]:
    suffix = f"?token={token}" if token else ""
    return [f"http://{ip}:{port}/{suffix}" for ip in lan_ipv4_addresses()]


def resolve_lan_token(settings: Settings, override: str = "") -> str:
    """Return a stable LAN access token stored in the per-user data directory."""
    override = override.strip()
    if override:
        return override
    path = settings.data_dir / "trainer-token.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(12)
    path.write_text(token + "\n", encoding="utf-8")
    return token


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
        access_token: str | None = None,
    ) -> None:
        if host not in _LOOPBACK | _LAN_BIND:
            raise ChessAIError("trainer host must be loopback or an explicit LAN bind")
        self._settings = settings
        self._host = host
        self._port = port
        self._access_token = access_token or None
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
    def port(self) -> int:
        if self._server is not None:
            return int(self._server.server_address[1])
        return self._port

    @property
    def base_url(self) -> str:
        host = "127.0.0.1" if self._host in _LAN_BIND else self._host
        return f"http://{host}:{self.port}"

    @property
    def game(self) -> TrainerGame:
        return self._game

    def start(self) -> TrainerServer:
        game = self._game
        assets = _ASSETS
        access_token = self._access_token

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if not self._authorized(parsed):
                    self._unauthorized()
                    return
                path = parsed.path
                if access_token and path in {"", "/", "/index.html"}:
                    provided = parse_qs(parsed.query).get("token", [""])[0]
                    if provided and secrets.compare_digest(provided, access_token):
                        self._set_cookie_and_redirect()
                        return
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
                parsed = urlparse(self.path)
                if not self._authorized(parsed):
                    self._unauthorized()
                    return
                path = parsed.path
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

            def _authorized(self, parsed: ParseResult) -> bool:
                if not access_token:
                    return True
                provided = parse_qs(parsed.query).get("token", [""])[0]
                if provided and secrets.compare_digest(provided, access_token):
                    return True
                cookie = self._cookie_value(_TOKEN_COOKIE)
                return bool(cookie) and secrets.compare_digest(cookie, access_token)

            def _cookie_value(self, name: str) -> str:
                for part in self.headers.get("Cookie", "").split(";"):
                    key, separator, value = part.strip().partition("=")
                    if separator and key == name:
                        return value
                return ""

            def _unauthorized(self) -> None:
                self._json(
                    401,
                    {
                        "error": (
                            "unauthorized: open the full trainer URL printed in "
                            "the terminal, including ?token=..."
                        )
                    },
                )

            def _set_cookie_and_redirect(self) -> None:
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header(
                    "Set-Cookie",
                    f"{_TOKEN_COOKIE}={access_token}; HttpOnly; SameSite=Strict; "
                    "Path=/; Max-Age=604800",
                )
                self.send_header("Content-Length", "0")
                self._security_headers()
                self.end_headers()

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
