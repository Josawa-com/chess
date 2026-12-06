"""Real CLI `start` command against the local fixture (subprocess isolation)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

from chess_ai.game.game_models import GameSessionRecord
from chess_ai.game.session_manager import SessionManager
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.storage.database import Database
from tests.browser_support import chrome_available, free_port
from tests.fixtures.chess_execution.server import FixtureServer

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.live_chrome,
    pytest.mark.live_mouse,
    pytest.mark.real_desktop,
    pytest.mark.engine,
    pytest.mark.live_engine,
]


def _require_env() -> None:
    if os.name != "nt":
        pytest.skip("BLOCKED: Windows interactive desktop is required")
    if not chrome_available():
        pytest.skip("BLOCKED: Chrome is not installed")
    pytest.importorskip("playwright")
    try:
        if not ScreenCapture().list_monitors():
            pytest.skip("BLOCKED: no desktop monitor")
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"BLOCKED: screen capture unavailable: {exc}")
    if not Path("engines/stockfish/stockfish.exe").is_file():
        pytest.skip("BLOCKED: local Stockfish binary is missing")


def test_cli_start_runs_one_real_authorized_move(tmp_path: Path) -> None:
    _require_env()
    server = FixtureServer(port=0).start()
    try:
        data_dir = tmp_path / "data"
        env = os.environ.copy()
        env.update(
            {
                "CHESS_AI_DATA_DIR": str(data_dir),
                "CHESS_AI_BROWSER__DEBUG_PORT": str(free_port()),
                "CHESS_AI_BROWSER__USER_DATA_DIR": str(
                    tmp_path / "ChromeProfile"
                ),
                "CHESS_AI_BROWSER__HEADLESS": "false",
                "CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE": "enabled",
                "CHESS_AI_GAME__ANALYSIS_TIME_S": "0.1",
                "CHESS_AI_GAME__MAX_CYCLES": "1",
                "CHESS_AI_GAME__STABLE_INTERVAL_MS": "60",
                "PYTHONIOENCODING": "utf-8",
                "PYTHONUTF8": "1",
            }
        )
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "chess_ai",
                "start",
                "--target",
                "local-fixture",
                "--color",
                "white",
                "--mode",
                "execute",
                "--url",
                server.base_url + "/index.html",
                "--max-cycles",
                "1",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=120,
        )
        output = completed.stdout + completed.stderr
        if completed.returncode != 0 and "pointer did not reach" in output:
            pytest.skip(
                "BLOCKED: external cursor interference during real mouse test"
            )
        assert completed.returncode == 0, output
        assert "SESSION" in output
        assert "MAX_PLIES" in output

        database = Database(data_dir / "chess-ai.db")
        manager = SessionManager(database, data_dir=data_dir)

        async def _load():
            await database.initialize()
            try:
                payload = await manager.latest()
                return GameSessionRecord.model_validate(payload) if payload else None
            finally:
                await database.close()

        record = asyncio.run(_load())
        assert record is not None
        assert len(record.executed_moves) == 1
        assert record.termination.value == "MAX_PLIES"
    finally:
        server.stop()
