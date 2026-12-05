"""Real CLI launch, inspection, observation, disconnect, and owned stop."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from chess_ai.bootstrap import create_browser_connector
from chess_ai.browser.browser_process import WindowsProcessInspector
from chess_ai.cli.commands import app
from chess_ai.core.config import Settings
from tests.browser_support import (
    LocalFixtureServer,
    chrome_available,
    make_settings,
)

pytestmark = [pytest.mark.integration, pytest.mark.browser, pytest.mark.live_chrome]

runner = CliRunner()


def _skip_if_unavailable() -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")


def _set_env(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    assert settings.browser.user_data_dir is not None
    monkeypatch.setenv("CHESS_AI_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv(
        "CHESS_AI_BROWSER__USER_DATA_DIR", str(settings.browser.user_data_dir)
    )
    monkeypatch.setenv("CHESS_AI_BROWSER__DEBUG_PORT", str(settings.browser.debug_port))
    monkeypatch.setenv("CHESS_AI_BROWSER__HEADLESS", "true")
    monkeypatch.setenv("CHESS_AI_BROWSER__REQUEST_TIMEOUT_SECONDS", "1")
    monkeypatch.setenv("CHESS_AI_BROWSER__STARTUP_TIMEOUT_SECONDS", "25")
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")


async def _navigate(settings: Settings, url: str) -> None:
    connector = create_browser_connector(settings)
    try:
        await connector.connect()
        _, page = await connector.open_page()
        await page.goto(url, wait_until="domcontentloaded")
    finally:
        await connector.disconnect()


def test_cli_real_browser_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _skip_if_unavailable()
    settings = make_settings(tmp_path)
    _set_env(monkeypatch, settings)
    try:
        with LocalFixtureServer() as server:
            launched = runner.invoke(app, ["browser", "launch"])
            assert launched.exit_code == 0, launched.output
            assert "LAUNCHED" in launched.output
            assert "Chrome/" in launched.output

            current = Settings()
            asyncio.run(_navigate(current, server.base_url + "/index.html?token=secret"))

            status = runner.invoke(app, ["browser", "status"])
            assert status.exit_code == 0, status.output
            assert "MANAGED" in status.output
            assert "CDP reachable" in status.output

            tabs = runner.invoke(app, ["browser", "tabs"])
            assert tabs.exit_code == 0, tabs.output
            assert "NEXUS Local" in tabs.output
            assert "http://127.0.0.1" in tabs.output

            inspected = runner.invoke(app, ["browser", "inspect"])
            assert inspected.exit_code == 0, inspected.output
            assert "Page information" in inspected.output
            assert "VISUAL_INSPECTION_REQUIRED" in inspected.output
            assert "super-secret-password" not in inspected.output

            disconnected = runner.invoke(app, ["browser", "disconnect"])
            assert disconnected.exit_code == 0, disconnected.output
            assert "Chrome is left running" in disconnected.output

            status_after = runner.invoke(app, ["browser", "status"])
            assert status_after.exit_code == 0, status_after.output
            assert "CDP reachable" in status_after.output

            state = connector_state(settings)
            assert state is not None
            pid = state["pid"]
            identity = state["process_creation_time"]
            executable = state["executable"]

            stopped = runner.invoke(app, ["browser", "stop"])
            assert stopped.exit_code == 0, stopped.output
            assert "Stopped" in stopped.output
            assert WindowsProcessInspector().is_alive(pid, identity, executable) is False
    finally:
        connector = create_browser_connector(settings)
        asyncio.run(connector.stop())


def test_cli_observe_receives_real_mutations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _skip_if_unavailable()
    settings = make_settings(tmp_path)
    _set_env(monkeypatch, settings)
    connector = create_browser_connector(settings)
    try:
        with LocalFixtureServer() as server:
            async def prepare() -> None:
                await connector.launch()
                await connector.connect()
                _, page = await connector.open_page()
                await page.goto(
                    server.base_url + "/index.html", wait_until="domcontentloaded"
                )
                await page.evaluate(
                    "() => setInterval(() => window.nexusFixture.changeText(), 200)"
                )
                await connector.disconnect()

            asyncio.run(prepare())
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"
            result = subprocess.run(
                [sys.executable, "-m", "chess_ai", "browser", "observe", "--seconds", "3"],
                cwd=Path(__file__).resolve().parents[2],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
                check=False,
            )
            assert result.returncode == 0, result.stderr
            assert "BROWSER MONITOR" in result.stdout
            assert "TEXT_CHANGED" in result.stdout
            assert "Final observer statistics" in result.stdout
            assert "Chrome is left running" in result.stdout

            stats = runner.invoke(app, ["browser", "observe", "--stats"])
            assert stats.exit_code == 0, stats.output
            assert "emitted" in stats.output
            assert "TEXT_CHANGED" in stats.output
    finally:
        stopped = runner.invoke(app, ["browser", "stop"])
        assert stopped.exit_code == 0


def connector_state(settings: Settings) -> dict[str, object] | None:
    path = settings.data_dir / "browser-state.json"
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else None


def test_cli_observe_stop_from_another_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _skip_if_unavailable()
    settings = make_settings(tmp_path)
    _set_env(monkeypatch, settings)
    connector = create_browser_connector(settings)
    try:
        with LocalFixtureServer() as server:
            async def prepare() -> None:
                await connector.launch()
                await connector.connect()
                _, page = await connector.open_page()
                await page.goto(
                    server.base_url + "/index.html", wait_until="domcontentloaded"
                )
                await page.evaluate(
                    "() => setInterval(() => window.nexusFixture.changeText(), 150)"
                )
                await connector.disconnect()

            asyncio.run(prepare())
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"
            observer = subprocess.Popen(
                [sys.executable, "-m", "chess_ai", "browser", "observe"],
                cwd=Path(__file__).resolve().parents[2],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            try:
                control_path = settings.data_dir / "observer-state.json"
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if control_path.is_file():
                        state = json.loads(control_path.read_text(encoding="utf-8"))
                        if state.get("running") is True:
                            break
                    time.sleep(0.1)
                else:
                    pytest.fail("observer did not become active")

                event_deadline = time.monotonic() + 10
                while time.monotonic() < event_deadline:
                    state = json.loads(control_path.read_text(encoding="utf-8"))
                    emitted = state.get("stats", {}).get("emitted", 0)
                    if emitted > 0:
                        break
                    time.sleep(0.1)
                else:
                    pytest.fail("observer did not record a DOM event before stop")

                stats = runner.invoke(app, ["browser", "observe", "--stats"])
                assert stats.exit_code == 0, stats.output
                assert "running" in stats.output

                stopped = runner.invoke(app, ["browser", "observe", "--stop"])
                assert stopped.exit_code == 0, stopped.output
                assert "Stop requested" in stopped.output

                stdout, stderr = observer.communicate(timeout=20)
                assert observer.returncode == 0, stderr
                assert "TEXT_CHANGED" in stdout
                assert "Observer stopped" in stdout
            finally:
                if observer.poll() is None:
                    observer.kill()
                    observer.wait(timeout=10)
    finally:
        stopped = runner.invoke(app, ["browser", "stop"])
        assert stopped.exit_code == 0
