"""Privacy-safe system metadata for reproducible benchmark reports."""

from __future__ import annotations

import ctypes
import os
import platform
import subprocess
from pathlib import Path

from chess_ai.browser.browser_process import ChromeLocator
from chess_ai.core.config import Settings
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.perception.screen_capture import ScreenCapture
from performance.benchmark_models import SystemInfo


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _ram_mb() -> int:
    if os.name != "nt":
        return 0
    status = _MemoryStatus()
    status.dwLength = ctypes.sizeof(_MemoryStatus)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return 0
    return int(status.ullTotalPhys / (1024 * 1024))


def _monitors() -> tuple[dict[str, object], ...]:
    try:
        return tuple(item.model_dump() for item in ScreenCapture().list_monitors())
    except Exception:
        return ()


def _git_commit() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if completed.returncode == 0:
            return completed.stdout.strip()[:40]
    except Exception:
        pass
    return "unknown"


def collect_system_info(settings: Settings) -> SystemInfo:
    chrome = "not found"
    try:
        chrome_installation = ChromeLocator(
            settings.browser.chrome_executable
        ).discover()
        chrome = str(chrome_installation.path)
    except Exception:
        pass
    stockfish = "not found"
    try:
        engine_installation = EngineLocator(settings.engine).discover()
        stockfish = str(Path(engine_installation.path))
        if engine_installation.sha256:
            stockfish += f" sha256={engine_installation.sha256[:12]}"
    except Exception:
        pass
    return SystemInfo(
        os=f"{platform.system()} {platform.release()} ({platform.version()})",
        python=platform.python_version(),
        machine=platform.machine(),
        cpu_count=os.cpu_count() or 0,
        cpu_name=(
            os.environ.get("PROCESSOR_IDENTIFIER")
            or platform.processor()
            or "unknown"
        ),
        ram_mb=_ram_mb(),
        monitors=_monitors(),
        chrome=chrome,
        stockfish=stockfish,
        git_commit=_git_commit(),
    )
