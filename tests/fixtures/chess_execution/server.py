#!/usr/bin/env python3
"""Local chess execution fixture server.

The page consumes a tiny JSON API. All move legality is validated by
python-chess on the local server; the browser UI only renders state and sends
source/destination clicks. Test-only, localhost-bound.
"""

from __future__ import annotations

import argparse
import json
import threading
from dataclasses import dataclass, field
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import chess

ROOT = Path(__file__).resolve().parent
PIECES = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "chess_ai"
    / "perception"
    / "assets"
    / "templates"
    / "standard"
)


@dataclass
class FixtureState:
    board: chess.Board = field(default_factory=chess.Board)
    initial_fen: str = chess.STARTING_FEN
    moves: list[str] = field(default_factory=list)
    orientation: str = "white"
    lock: threading.RLock = field(default_factory=threading.RLock)

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return {
                "fen": self.board.fen(),
                "initial_fen": self.initial_fen,
                "moves": list(self.moves),
                "side": "white" if self.board.turn == chess.WHITE else "black",
                "orientation": self.orientation,
                "status": self._status(),
            }

    def reset(self, *, fen: str | None = None, orientation: str | None = None) -> dict[str, object]:
        with self.lock:
            self.board = chess.Board(fen or chess.STARTING_FEN)
            self.initial_fen = self.board.fen()
            self.moves = []
            if orientation in {"white", "black"}:
                self.orientation = orientation
            return self.snapshot()

    def move(self, source: str, destination: str, promotion: str | None) -> dict[str, object]:
        with self.lock:
            base = chess.Move.from_uci(source + destination)
            if base in self.board.legal_moves:
                move = base
            elif promotion:
                move = chess.Move.from_uci(source + destination + promotion)
            else:
                move = base
            if move not in self.board.legal_moves:
                raise ValueError("illegal move")
            san = self.board.san(move)
            self.board.push(move)
            self.moves.append(san)
            result = self.snapshot()
            result["last_san"] = san
            return result

    def _status(self) -> str:
        if self.board.is_checkmate():
            return "checkmate"
        if self.board.is_stalemate():
            return "stalemate"
        if self.board.is_insufficient_material():
            return "draw"
        if self.board.is_check():
            return "check"
        return "normal"


class FixtureServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self._host = host
        self._port = port
        self._state = FixtureState()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("fixture server is not running")
        return f"http://{self._host}:{self._server.server_address[1]}"

    @property
    def state(self) -> FixtureState:
        return self._state

    def start(self) -> FixtureServer:
        state = self._state
        pieces = PIECES

        class Handler(SimpleHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                parser = urlparse(self.path)
                if parser.path == "/api/state":
                    self._json(state.snapshot())
                    return
                if parser.path.startswith("/pieces/"):
                    name = Path(parser.path).name
                    target = pieces / name
                    if not target.is_file():
                        self.send_error(404)
                        return
                    data = target.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                super().do_GET()

            def do_POST(self) -> None:  # noqa: N802
                parser = urlparse(self.path)
                length = int(self.headers.get("Content-Length", "0"))
                try:
                    payload = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    self._json({"error": "invalid json"}, status=400)
                    return
                if parser.path == "/api/reset":
                    result = state.reset(
                        fen=payload.get("fen"),
                        orientation=payload.get("orientation"),
                    )
                    self._json(result)
                    return
                if parser.path == "/api/move":
                    try:
                        result = state.move(
                            str(payload.get("from") or ""),
                            str(payload.get("to") or ""),
                            str(payload.get("promotion") or "") or None,
                        )
                    except (ValueError, KeyError) as exc:
                        self._json({"error": str(exc)}, status=400)
                        return
                    self._json(result)
                    return
                self.send_error(404)

            def _json(self, payload: dict[str, object], *, status: int = 200) -> None:
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request: object, client_address: object) -> None:
                return

        def handler(*args: object, **kwargs: object) -> Handler:
            return Handler(*args, directory=str(ROOT), **kwargs)
        self._server = Server((self._host, self._port), handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            daemon=True,
            name="nexus-chess-fixture",
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._server = None
        self._thread = None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = FixtureServer(port=args.port).start()
    print(f"NEXUS chess fixture: {server.base_url}/index.html")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
