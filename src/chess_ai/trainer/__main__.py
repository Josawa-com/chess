"""Standalone trainer entry point for Linux/Ubuntu and minimal installs.

This module deliberately avoids importing the Windows-heavy CLI surface, so it can
be run with only python-chess, pydantic, and pydantic-settings installed:

    PYTHONPATH=src python -m chess_ai.trainer --lan --no-open --port 8766
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from contextlib import suppress

from chess_ai.core.config import load_settings
from chess_ai.errors import ChessAIError
from chess_ai.trainer.server import TrainerServer, lan_urls, resolve_lan_token


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m chess_ai.trainer",
        description="Local browser chess training board vs maximum-strength Stockfish.",
    )
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--color", choices=("white", "black"), default="white")
    parser.add_argument("--time", dest="time_s", type=float, default=3.0)
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Serve on the local Wi-Fi/LAN so a phone can connect (token protected).",
    )
    parser.add_argument(
        "--lan-token",
        default="",
        help="Override the LAN access token. Default: stable per-user token.",
    )
    parser.add_argument(
        "--open",
        dest="open_browser",
        action="store_true",
        help="Open the training page in the default browser.",
    )
    parser.add_argument(
        "--no-open",
        dest="open_browser",
        action="store_false",
        help="Do not open a browser.",
    )
    parser.set_defaults(open_browser=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not 1024 <= args.port <= 65535:
        print("--port must be between 1024 and 65535", file=sys.stderr)
        return 2
    if not 0.5 <= args.time_s <= 30.0:
        print("--time must be between 0.5 and 30 seconds", file=sys.stderr)
        return 2
    try:
        settings = load_settings()
    except ChessAIError as exc:
        print(f"trainer configuration error: {exc.message}", file=sys.stderr)
        return 2

    token = resolve_lan_token(settings, args.lan_token) if args.lan else None
    server = TrainerServer(
        settings,
        host="0.0.0.0" if args.lan else "127.0.0.1",
        port=args.port,
        time_s=args.time_s,
        player_color=args.color,
        access_token=token,
    )
    try:
        server.start()
    except OSError as exc:
        print(f"cannot bind trainer server: {exc}", file=sys.stderr)
        return 2

    url = f"{server.base_url}/"
    access_url = f"{url}?token={token}" if token else url
    try:
        engine_ok = bool(server.game.state()["engine_available"])
        print(f"NEXUS trainer: {access_url}")
        if args.lan:
            print("LAN mode: reachable from other devices on the same Wi-Fi.")
            for phone_url in lan_urls(server.port, token):
                print(f"  Phone/tablet: {phone_url}")
            print(
                "Anyone with the token URL can play. Stop with Ctrl+C when done. "
                "If the phone cannot connect, allow the process through the "
                "firewall and check router client isolation."
            )
        print(
            f"Player: {args.color.upper()} at the top; bot: "
            f"{'BLACK' if args.color == 'white' else 'WHITE'} at the bottom."
        )
        if not engine_ok:
            print(
                "Stockfish not found; install it (Ubuntu: sudo apt install stockfish) "
                "or set CHESS_AI_ENGINE__STOCKFISH_PATH."
            )
        print("Press Ctrl+C to stop the server.")
        if args.open_browser:
            with suppress(Exception):
                webbrowser.open(access_url)
        try:
            server.wait_forever()
        except KeyboardInterrupt:
            print("\nTrainer stopped.")
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
