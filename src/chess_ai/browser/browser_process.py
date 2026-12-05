"""Chrome discovery, managed process lifecycle, and safe ownership checks."""

from __future__ import annotations

import asyncio
import ctypes
import os
import shutil
import subprocess
import time
from collections.abc import Iterable
from ctypes import wintypes
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from chess_ai.browser.browser_models import (
    BrowserLaunchOutcome,
    BrowserOwnership,
    BrowserRuntimeState,
    BrowserStopOutcome,
    ChromeInstallation,
    ProcessIdentity,
)
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.browser.cdp_manager import CDPManager
from chess_ai.browser.privacy import normalize_cdp_endpoint
from chess_ai.core.config import BrowserSettings
from chess_ai.core.logging import get_logger
from chess_ai.errors import (
    BrowserLaunchError,
    BrowserOwnershipError,
    ChromeNotFoundError,
)

log = get_logger("browser.process")

_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PROCESS_TERMINATE = 0x0001
_SYNCHRONIZE = 0x00100000


@dataclass(frozen=True, slots=True)
class ProcessInfo:
    pid: int
    creation_time: float | None
    image_path: str | None


class ChromeLocator:
    """Find Chrome without assuming a single installation path."""

    def __init__(
        self,
        configured: Path | None = None,
        *,
        candidates: Iterable[tuple[Path, str]] | None = None,
    ) -> None:
        self._configured = configured
        self._candidates = (
            list(candidates) if candidates is not None else self._default_candidates()
        )

    def discover(self) -> ChromeInstallation:
        checked: list[str] = []
        if self._configured is not None:
            path = self._configured.expanduser()
            checked.append(str(path))
            if path.is_file():
                return ChromeInstallation(path=path, source="configuration")
            raise ChromeNotFoundError(
                "configured Chrome executable does not exist",
                details={
                    "path": str(path),
                    "hint": "fix CHESS_AI_BROWSER__CHROME_EXECUTABLE or remove it to use discovery",
                },
            )

        for path, source in self._candidates:
            checked.append(f"{source}: {path}")
            if path.is_file():
                return ChromeInstallation(path=path, source=source)

        which = shutil.which("chrome.exe")
        if which:
            return ChromeInstallation(path=Path(which), source="PATH")
        raise ChromeNotFoundError(
            "Google Chrome was not found",
            details={
                "checked": "; ".join(checked),
                "hint": (
                    "install Google Chrome or set "
                    "CHESS_AI_BROWSER__CHROME_EXECUTABLE to chrome.exe"
                ),
            },
        )

    @staticmethod
    def _default_candidates() -> list[tuple[Path, str]]:
        candidates: list[tuple[Path, str]] = []
        for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(env_name)
            if root:
                candidates.append(
                    (Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe", env_name)
                )
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(
                (
                    Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe",
                    "LOCALAPPDATA",
                )
            )
        registry_path = _chrome_from_registry()
        if registry_path is not None:
            candidates.append((registry_path, "Windows registry App Paths"))
        return candidates


class WindowsProcessInspector:
    """Inspect and terminate only a verified PID, never by process name."""

    def get_info(self, pid: int) -> ProcessInfo | None:
        if os.name != "nt":
            return None
        handle = ctypes.windll.kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
        )
        if not handle:
            return None
        try:
            creation = _process_creation_time(handle)
            image = _process_image_path(handle)
            return ProcessInfo(pid=int(pid), creation_time=creation, image_path=image)
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)

    def identity(self, pid: int) -> ProcessIdentity:
        info = self.get_info(pid)
        return ProcessIdentity(pid=int(pid), creation_time=info.creation_time if info else None)

    def is_alive(
        self,
        pid: int | None,
        creation_time: float | None,
        executable: str | None = None,
    ) -> bool:
        if pid is None:
            return False
        info = self.get_info(pid)
        if info is None:
            return False
        if (
            creation_time is not None
            and info.creation_time is not None
            and abs(info.creation_time - creation_time) > 0.05
        ):
            return False
        if not executable or not info.image_path:
            return True
        return Path(info.image_path).resolve() == Path(executable).resolve()

    def terminate_verified(
        self,
        *,
        pid: int,
        creation_time: float | None,
        executable: str,
        timeout_s: float,
    ) -> None:
        info = self.get_info(pid)
        if info is None:
            return
        if (
            creation_time is not None
            and info.creation_time is not None
            and abs(info.creation_time - creation_time) > 0.05
        ):
            raise BrowserOwnershipError(
                "PID was reused by another process; refusing to terminate it",
                details={"pid": pid},
            )
        if info.image_path and Path(info.image_path).resolve() != Path(executable).resolve():
            raise BrowserOwnershipError(
                "process executable does not match the managed Chrome",
                details={"pid": pid},
            )

        # /T terminates the browser process tree only. PID identity was checked
        # above, so this can never target an arbitrary chrome.exe by name.
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=max(1.0, timeout_s),
                check=False,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            log.warning(
                "taskkill failed; falling back to TerminateProcess",
                extra={"event": "browser.taskkill_failed", "data": {"pid": pid}},
            )
        if not self.is_alive(pid, creation_time, executable):
            return
        handle = ctypes.windll.kernel32.OpenProcess(
            _PROCESS_TERMINATE | _SYNCHRONIZE, False, int(pid)
        )
        if handle:
            try:
                ctypes.windll.kernel32.TerminateProcess(handle, 1)
                ctypes.windll.kernel32.WaitForSingleObject(
                    handle, int(timeout_s * 1000)
                )
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if not self.is_alive(pid, creation_time, executable):
                return
            time.sleep(0.1)
        raise BrowserLaunchError(
            "managed Chrome did not stop within the shutdown timeout",
            details={"pid": pid, "timeout_seconds": timeout_s},
        )


class BrowserProcessManager:
    """Launch and stop the dedicated Chrome process owned by this application."""

    def __init__(
        self,
        settings: BrowserSettings,
        registry: BrowserRegistry,
        *,
        locator: ChromeLocator | None = None,
        inspector: WindowsProcessInspector | None = None,
        cdp: CDPManager | None = None,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._locator = locator or ChromeLocator(settings.chrome_executable)
        self._inspector = inspector or WindowsProcessInspector()
        self._cdp = cdp or CDPManager(settings)
        self._endpoint = normalize_cdp_endpoint(settings.cdp_endpoint)

    @property
    def endpoint(self) -> str:
        return self._endpoint

    def discover_installation(self) -> ChromeInstallation:
        return self._locator.discover()

    def is_owned_alive(self, state: BrowserRuntimeState) -> bool:
        return self._inspector.is_alive(
            state.pid, state.process_creation_time, state.executable
        )

    def build_arguments(self, installation: ChromeInstallation) -> list[str]:
        args = [
            str(installation.path),
            f"--remote-debugging-port={self._settings.debug_port}",
            f"--remote-debugging-address={self._settings.debug_host}",
            f"--user-data-dir={self._settings.user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "about:blank",
        ]
        if self._settings.headless:
            args.insert(1, "--headless=new")
        forbidden = ("--remote-allow-origins=*", "--disable-web-security", "--no-sandbox")
        if any(arg in args for arg in forbidden):
            raise BrowserLaunchError("refusing unsafe Chrome launch argument")
        return args

    async def launch(self) -> BrowserLaunchOutcome:
        existing = self._registry.load()
        if existing is not None and existing.owner is BrowserOwnership.MANAGED:
            if self._inspector.is_alive(
                existing.pid, existing.process_creation_time, existing.executable
            ):
                probe = await self._cdp.wait_until_ready(
                    self._settings.startup_timeout_seconds
                )
                if probe.reachable:
                    updated = self._registry.update(chrome_version=probe.browser_version)
                    return BrowserLaunchOutcome(
                        state=updated or existing,
                        chrome_version=probe.browser_version,
                        tabs=(),
                    )
                raise BrowserLaunchError(
                    "managed Chrome is alive but its CDP endpoint is not ready",
                    details={
                        "pid": existing.pid,
                        "endpoint": self._endpoint,
                        "hint": "run 'chess-ai browser stop' before launching again",
                    },
                )
            self._registry.clear()

        probe = await self._cdp.probe()
        if probe.reachable:
            raise BrowserLaunchError(
                "a CDP endpoint is already active on the configured port",
                details={
                    "endpoint": self._endpoint,
                    "hint": "stop that Chrome instance or change CHESS_AI_BROWSER__DEBUG_PORT",
                },
            )

        installation = self._locator.discover()
        profile_dir = self._settings.user_data_dir
        if profile_dir is None:
            raise BrowserLaunchError("browser.user_data_dir is not resolved")
        profile_dir.mkdir(parents=True, exist_ok=True)
        arguments = self.build_arguments(installation)
        log.info(
            "launching managed Chrome",
            extra={
                "event": "browser.launching",
                "data": {
                    "executable": str(installation.path),
                    "endpoint": self._endpoint,
                    "profile": str(profile_dir),
                    "headless": self._settings.headless,
                },
            },
        )
        creationflags = _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        try:
            process = await asyncio.to_thread(
                self._launch_process,
                arguments,
                creationflags,
            )
        except OSError as exc:
            raise BrowserLaunchError(
                "managed Chrome could not be started",
                details={"executable": str(installation.path), "error": str(exc)},
            ) from exc

        identity = self._inspector.identity(process.pid)
        provisional = BrowserRuntimeState(
            owner=BrowserOwnership.MANAGED,
            endpoint=self._endpoint,
            user_data_dir=str(profile_dir),
            executable=str(installation.path),
            pid=process.pid,
            process_creation_time=identity.creation_time,
            chrome_version=None,
            started_at=datetime.now(UTC),
        )
        # Persist ownership before waiting so an interrupt or crash cannot hide
        # a running application-owned Chrome from `browser stop`.
        self._registry.save(provisional)
        try:
            probe = await self._cdp.wait_until_ready(
                self._settings.startup_timeout_seconds
            )
        except BaseException:
            self._cleanup_failed_launch(provisional)
            raise
        if not probe.reachable:
            self._cleanup_failed_launch(provisional)
            raise BrowserLaunchError(
                "Chrome started but CDP did not become ready in time",
                details={
                    "endpoint": self._endpoint,
                    "timeout_seconds": self._settings.startup_timeout_seconds,
                    "pid": process.pid,
                },
            )

        state = BrowserRuntimeState(
            owner=BrowserOwnership.MANAGED,
            endpoint=self._endpoint,
            user_data_dir=str(profile_dir),
            executable=str(installation.path),
            pid=process.pid,
            process_creation_time=identity.creation_time,
            chrome_version=probe.browser_version,
            started_at=provisional.started_at,
        )
        self._registry.save(state)
        return BrowserLaunchOutcome(
            state=state,
            chrome_version=probe.browser_version,
            tabs=(),
        )

    def _cleanup_failed_launch(self, state: BrowserRuntimeState) -> None:
        try:
            if state.pid is not None:
                self._inspector.terminate_verified(
                    pid=state.pid,
                    creation_time=state.process_creation_time,
                    executable=state.executable,
                    timeout_s=self._settings.shutdown_timeout_seconds,
                )
        except Exception:
            log.exception("failed to clean up Chrome after launch failure")
        finally:
            self._registry.clear()

    @staticmethod
    def _launch_process(
        arguments: list[str],
        creationflags: int,
    ) -> subprocess.Popen[bytes]:
        return subprocess.Popen(  # noqa: S603 - fixed executable, no shell
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=creationflags,
        )

    async def stop_owned(self) -> BrowserStopOutcome:
        state = self._registry.load()
        if state is None:
            return BrowserStopOutcome(
                stopped=False,
                ownership=BrowserOwnership.NONE,
                reason="no managed browser state was found",
            )
        if state.owner is not BrowserOwnership.MANAGED:
            return BrowserStopOutcome(
                stopped=False,
                ownership=state.owner,
                reason="attached Chrome is never stopped; only the CDP connection may be closed",
            )
        if not self._inspector.is_alive(
            state.pid, state.process_creation_time, state.executable
        ):
            self._registry.clear()
            return BrowserStopOutcome(
                stopped=False,
                ownership=BrowserOwnership.MANAGED,
                reason="managed Chrome was already stopped; stale registry cleared",
                pid=state.pid,
            )
        if state.pid is None:
            self._registry.clear()
            return BrowserStopOutcome(
                stopped=False,
                ownership=BrowserOwnership.MANAGED,
                reason="managed registry has no PID; stale registry cleared",
            )
        await self._cdp.disconnect()
        await asyncio.to_thread(
            self._inspector.terminate_verified,
            pid=state.pid,
            creation_time=state.process_creation_time,
            executable=state.executable,
            timeout_s=self._settings.shutdown_timeout_seconds,
        )
        self._registry.clear()
        log.info(
            "managed Chrome stopped",
            extra={"event": "browser.stopped", "data": {"pid": state.pid}},
        )
        return BrowserStopOutcome(
            stopped=True,
            ownership=BrowserOwnership.MANAGED,
            reason="managed Chrome process tree was stopped",
            pid=state.pid,
        )


def _chrome_from_registry() -> Path | None:
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
    locations = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    for root in locations:
        try:
            with winreg.OpenKey(root, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "")
                path = Path(str(value).strip('"'))
                if path.is_file():
                    return path
        except OSError:
            continue
    return None


def _process_creation_time(handle: int) -> float | None:
    creation = wintypes.FILETIME()
    exited = wintypes.FILETIME()
    kernel = wintypes.FILETIME()
    user = wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetProcessTimes(
        handle,
        ctypes.byref(creation),
        ctypes.byref(exited),
        ctypes.byref(kernel),
        ctypes.byref(user),
    ):
        return None
    ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
    return ticks / 10_000_000.0 - 11_644_473_600.0


def _process_image_path(handle: int) -> str | None:
    size = wintypes.DWORD(32768)
    buffer = ctypes.create_unicode_buffer(size.value)
    if not ctypes.windll.kernel32.QueryFullProcessImageNameW(
        handle, 0, buffer, ctypes.byref(size)
    ):
        return None
    return buffer.value
