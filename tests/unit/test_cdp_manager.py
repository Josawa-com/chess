"""CDP endpoint probing without launching Chrome."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from chess_ai.browser.cdp_manager import CDPManager
from chess_ai.core.config import BrowserSettings


class _VersionHandler(BaseHTTPRequestHandler):
    payload: dict[str, object] = {}
    status = 200

    def do_GET(self) -> None:  # noqa: N802
        if self.path != "/json/version":
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(self.payload).encode("utf-8")
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def _serve(handler: type[BaseHTTPRequestHandler]) -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


async def test_probe_reads_actual_cdp_version_endpoint() -> None:
    _VersionHandler.payload = {
        "Browser": "Chrome/157.0.8103.81",
        "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/browser/fake",
    }
    server, thread = _serve(_VersionHandler)
    try:
        settings = BrowserSettings(debug_port=int(server.server_address[1]))
        result = await CDPManager(settings).probe()
        assert result.reachable is True
        assert result.browser_version == "Chrome/157.0.8103.81"
        assert result.websocket_url is not None
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


async def test_probe_rejects_response_without_ws_url() -> None:
    _VersionHandler.payload = {"Browser": "Chrome/157.0.0.0"}
    server, thread = _serve(_VersionHandler)
    try:
        settings = BrowserSettings(debug_port=int(server.server_address[1]))
        result = await CDPManager(settings).probe()
        assert result.reachable is False
        assert "ws://" in (result.error or "")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


async def test_probe_reports_unreachable_port() -> None:
    settings = BrowserSettings(
        debug_port=9651,
        request_timeout_seconds=0.1,
    )
    result = await CDPManager(settings).probe()
    assert result.reachable is False
    assert result.error
