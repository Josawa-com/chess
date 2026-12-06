"""Helpers for real Chrome/CDP tests. Local HTTP only, no external network."""

from __future__ import annotations

import functools
import socket
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType

from chess_ai.browser.browser_process import ChromeLocator
from chess_ai.core.config import Settings
from chess_ai.errors import ChromeNotFoundError

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "browser_observer"
CHESS_FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "chess_intelligence"


def chrome_available() -> bool:
    try:
        ChromeLocator().discover()
    except ChromeNotFoundError:
        return False
    return True


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def make_settings(tmp_path: Path, *, port: int | None = None) -> Settings:
    actual_port = port or free_port()
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "browser": {
                "debug_port": actual_port,
                "user_data_dir": tmp_path / "ChromeProfile",
                "headless": True,
                "connection_timeout_seconds": 5.0,
                "startup_timeout_seconds": 25.0,
                "shutdown_timeout_seconds": 15.0,
                "request_timeout_seconds": 1.0,
                "observer": {
                    "batch_interval_ms": 50,
                    "max_events_per_batch": 100,
                    "queue_size": 300,
                    "dedupe_window_ms": 100,
                    "max_events_kept": 100,
                    "max_events_per_second": 500,
                    "include_iframes": True,
                    "include_shadow_dom": True,
                },
            },
            "logging": {"level": "DEBUG"},
        }
    )


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


class _FixtureHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: object, client_address: object) -> None:
        # Chrome routinely resets keep-alive sockets while a page closes; that
        # is not a test failure and must not pollute the test output.
        return


class LocalFixtureServer:
    def __init__(self, fixture_dir: Path = FIXTURE_DIR) -> None:
        self._fixture_dir = fixture_dir
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("server is not running")
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self) -> LocalFixtureServer:
        handler = functools.partial(_QuietHandler, directory=str(self._fixture_dir))
        self._server = _FixtureHTTPServer(("127.0.0.1", 0), handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            daemon=True,
            name="chess-ai-fixture-server",
        )
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
