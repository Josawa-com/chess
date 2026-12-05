"""Chrome discovery, launch arguments, and ownership-safe stop tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from chess_ai.browser.browser_models import (
    BrowserOwnership,
    BrowserRuntimeState,
    ChromeInstallation,
)
from chess_ai.browser.browser_process import (
    BrowserProcessManager,
    ChromeLocator,
    WindowsProcessInspector,
)
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.browser.cdp_manager import CDPManager
from chess_ai.core.config import BrowserSettings
from chess_ai.errors import BrowserOwnershipError, ChromeNotFoundError


def test_configured_chrome_is_used(tmp_path: Path) -> None:
    chrome = tmp_path / "chrome.exe"
    chrome.write_bytes(b"stub")
    found = ChromeLocator(chrome, candidates=[]).discover()
    assert found.path == chrome
    assert found.source == "configuration"


def test_configured_missing_chrome_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ChromeNotFoundError) as excinfo:
        ChromeLocator(tmp_path / "missing.exe", candidates=[]).discover()
    assert "does not exist" in excinfo.value.message


def test_common_location_candidate_is_discovered(tmp_path: Path) -> None:
    chrome = tmp_path / "Program Files" / "chrome.exe"
    chrome.parent.mkdir()
    chrome.write_bytes(b"stub")
    found = ChromeLocator(candidates=[(chrome, "ProgramFiles")]).discover()
    assert found.source == "ProgramFiles"


def test_missing_chrome_lists_actionable_hint(tmp_path: Path) -> None:
    with pytest.raises(ChromeNotFoundError) as excinfo:
        ChromeLocator(candidates=[(tmp_path / "missing.exe", "test")]).discover()
    assert "CHESS_AI_BROWSER__CHROME_EXECUTABLE" in str(excinfo.value.details["hint"])


def test_launch_arguments_are_local_and_dedicated(tmp_path: Path) -> None:
    settings = BrowserSettings(
        debug_port=9333,
        user_data_dir=tmp_path / "ChromeProfile",
        headless=True,
    )
    manager = BrowserProcessManager(settings, BrowserRegistry(tmp_path / "state.json"))
    args = manager.build_arguments(
        ChromeInstallation(path=tmp_path / "chrome.exe", source="test")
    )
    assert "--headless=new" in args
    assert "--remote-debugging-port=9333" in args
    assert "--remote-debugging-address=127.0.0.1" in args
    assert f"--user-data-dir={tmp_path / 'ChromeProfile'}" in args
    assert not any("remote-allow-origins" in arg for arg in args)
    assert "--disable-web-security" not in args
    assert "--no-sandbox" not in args


class _FakeInspector:
    def __init__(self, *, alive: bool) -> None:
        self.alive = alive
        self.terminated: list[int] = []
        self.mismatch = False

    def is_alive(
        self, pid: int | None, creation_time: float | None, executable: str | None = None
    ) -> bool:
        del pid, creation_time, executable
        return self.alive

    def terminate_verified(
        self,
        *,
        pid: int,
        creation_time: float | None,
        executable: str,
        timeout_s: float,
    ) -> None:
        del creation_time, executable, timeout_s
        if self.mismatch:
            raise BrowserOwnershipError("simulated mismatch")
        self.terminated.append(pid)


def _state(owner: BrowserOwnership, pid: int = 1234) -> BrowserRuntimeState:
    return BrowserRuntimeState(
        owner=owner,
        endpoint="http://127.0.0.1:9222",
        user_data_dir="C:/dedicated/profile",
        executable="C:/Chrome/chrome.exe",
        pid=pid,
        process_creation_time=100.0,
    )


async def test_managed_browser_can_be_stopped(tmp_path: Path) -> None:
    registry = BrowserRegistry(tmp_path / "state.json")
    registry.save(_state(BrowserOwnership.MANAGED))
    inspector = _FakeInspector(alive=True)
    manager = BrowserProcessManager(
        BrowserSettings(),
        registry,
        inspector=inspector,  # type: ignore[arg-type]
        cdp=CDPManager(BrowserSettings()),
    )
    outcome = await manager.stop_owned()
    assert outcome.stopped is True
    assert inspector.terminated == [1234]
    assert registry.load() is None


async def test_attached_browser_is_never_stopped(tmp_path: Path) -> None:
    registry = BrowserRegistry(tmp_path / "state.json")
    registry.save(_state(BrowserOwnership.ATTACHED))
    inspector = _FakeInspector(alive=True)
    manager = BrowserProcessManager(
        BrowserSettings(),
        registry,
        inspector=inspector,  # type: ignore[arg-type]
        cdp=CDPManager(BrowserSettings()),
    )
    outcome = await manager.stop_owned()
    assert outcome.stopped is False
    assert outcome.ownership is BrowserOwnership.ATTACHED
    assert inspector.terminated == []
    assert registry.load() is not None


async def test_dead_managed_browser_clears_stale_registry(tmp_path: Path) -> None:
    registry = BrowserRegistry(tmp_path / "state.json")
    registry.save(_state(BrowserOwnership.MANAGED))
    inspector = _FakeInspector(alive=False)
    manager = BrowserProcessManager(
        BrowserSettings(),
        registry,
        inspector=inspector,  # type: ignore[arg-type]
        cdp=CDPManager(BrowserSettings()),
    )
    outcome = await manager.stop_owned()
    assert outcome.stopped is False
    assert "already stopped" in outcome.reason
    assert registry.load() is None


def test_current_process_identity_is_inspectable() -> None:
    if os.name != "nt":
        pytest.skip("Windows process identity test")
    inspector = WindowsProcessInspector()
    info = inspector.get_info(os.getpid())
    assert info is not None
    assert info.pid == os.getpid()
    assert info.creation_time is not None
    assert inspector.is_alive(os.getpid(), info.creation_time)
    assert not inspector.is_alive(os.getpid(), (info.creation_time or 0) + 999)


def test_process_manager_uses_injected_dependencies(tmp_path: Path) -> None:
    manager = BrowserProcessManager(
        BrowserSettings(),
        BrowserRegistry(tmp_path / "state.json"),
        cdp=CDPManager(BrowserSettings()),
    )
    assert manager.endpoint.startswith("http://127.0.0.1:")
    assert isinstance(manager, BrowserProcessManager)
