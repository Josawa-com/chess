"""MSS-based Windows screen capture with monitor/DPI metadata."""

from __future__ import annotations

import contextlib
import ctypes
import os
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from chess_ai.errors import PerceptionError
from chess_ai.perception.perception_models import CapturedFrame, MonitorInfo

_MONITORINFOF_PRIMARY = 0x1
_MONITOR_DEFAULTTONEAREST = 2
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
_MDT_EFFECTIVE_DPI = 0


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


_MONITORENUMPROC = ctypes.WINFUNCTYPE(
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(RECT),
    ctypes.c_void_p,
)

_dpi_aware = False
_local_mss = threading.local()


def ensure_dpi_awareness() -> None:
    """Enable Per-Monitor V2 DPI awareness before capture/input."""
    global _dpi_aware
    if _dpi_aware or os.name != "nt":
        return
    user32 = ctypes.windll.user32
    try:
        if user32.SetProcessDpiAwarenessContext(
            ctypes.c_void_p(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
        ):
            _dpi_aware = True
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        with contextlib.suppress(AttributeError, OSError):
            user32.SetProcessDPIAware()
    _dpi_aware = True


def _mss_factory() -> Any:
    import mss

    return getattr(mss, "MSS", mss.mss)


def _cached_mss(factory: Any) -> Any:
    instance = getattr(_local_mss, "instance", None)
    if instance is None:
        instance = factory()
        _local_mss.instance = instance
    return instance


def close_capture_resources() -> None:
    instance = getattr(_local_mss, "instance", None)
    if instance is not None:
        with contextlib.suppress(Exception):
            instance.close()
        _local_mss.instance = None


class ScreenCapture:
    """Local screen capture. It never reads browser storage or credentials."""

    def __init__(self) -> None:
        ensure_dpi_awareness()

    def list_monitors(self) -> list[MonitorInfo]:
        if os.name == "nt":
            return _enum_windows_monitors()
        return _mss_monitors()

    def virtual_bounds(self) -> tuple[int, int, int, int]:
        monitors = self.list_monitors()
        if not monitors:
            raise PerceptionError("no monitors detected")
        left = min(item.left for item in monitors)
        top = min(item.top for item in monitors)
        right = max(item.left + item.width for item in monitors)
        bottom = max(item.top + item.height for item in monitors)
        return left, top, right - left, bottom - top

    def capture_all(self) -> CapturedFrame:
        left, top, width, height = self.virtual_bounds()
        return self.capture_region(left, top, width, height, source="virtual-desktop")

    def capture_monitor(self, monitor_id: str | None = None) -> CapturedFrame:
        monitors = self.list_monitors()
        if not monitors:
            raise PerceptionError("no monitors detected")
        selected: MonitorInfo | None
        if monitor_id is None:
            selected = next((item for item in monitors if item.is_primary), monitors[0])
        else:
            selected = next(
                (item for item in monitors if item.monitor_id == monitor_id),
                None,
            )
            if selected is None:
                raise PerceptionError(
                    "unknown monitor id",
                    details={"monitor_id": monitor_id},
                )
        return self.capture_region(
            selected.left,
            selected.top,
            selected.width,
            selected.height,
            monitor_id=selected.monitor_id,
            source="monitor",
            dpi_scale=selected.scale,
        )

    def capture_region(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        *,
        monitor_id: str | None = None,
        source: str = "region",
        dpi_scale: float = 1.0,
    ) -> CapturedFrame:
        validate_capture_region(
            (left, top, width, height),
            self.virtual_bounds(),
        )
        try:
            factory = _mss_factory()
        except ImportError as exc:
            raise PerceptionError(
                "mss is not installed; run 'uv sync --group perception'"
            ) from exc
        sct = _cached_mss(factory)
        shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
        image = np.asarray(shot, dtype=np.uint8)[:, :, :3].copy()
        if image.shape[0] != height or image.shape[1] != width:
            raise PerceptionError("screen capture returned unexpected dimensions")
        return CapturedFrame(
            image=image,
            left=left,
            top=top,
            width=width,
            height=height,
            monitor_id=monitor_id,
            source=source,
            dpi_scale=dpi_scale,
        )

    def capture_window(self, hwnd: int) -> CapturedFrame:
        """Capture the visible screen rectangle of a window.

        This is region capture, not occlusion-independent PrintWindow capture.
        """
        if os.name != "nt":
            raise PerceptionError("window capture requires Windows")
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(int(hwnd), ctypes.byref(rect)):
            raise PerceptionError("GetWindowRect failed", details={"hwnd": hwnd})
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        frame = self.capture_region(rect.left, rect.top, width, height, source="window")
        frame.reliable = False
        return frame

    def capture_browser_viewport(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        *,
        dpi_scale: float = 1.0,
    ) -> CapturedFrame:
        return self.capture_region(
            left,
            top,
            width,
            height,
            source="browser-viewport",
            dpi_scale=dpi_scale,
        )

    @staticmethod
    def save_png(frame: CapturedFrame, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(path), frame.image):
            raise PerceptionError("could not write screenshot", details={"path": str(path)})
        return path

    def close(self) -> None:
        close_capture_resources()


def validate_capture_region(
    region: tuple[int, int, int, int],
    virtual: tuple[int, int, int, int],
) -> None:
    left, top, width, height = region
    vx, vy, vw, vh = virtual
    if width <= 0 or height <= 0:
        raise PerceptionError("capture width and height must be positive")
    if left < vx or top < vy or left + width > vx + vw or top + height > vy + vh:
        raise PerceptionError(
            "capture region is outside the virtual desktop",
            details={"region": list(region), "virtual": list(virtual)},
        )


def _enum_windows_monitors() -> list[MonitorInfo]:
    ensure_dpi_awareness()
    user32 = ctypes.windll.user32
    handles: list[int] = []

    def callback(handle, _hdc, _rect, _data):  # type: ignore[no-untyped-def]
        handles.append(int(handle))
        return 1

    proc = _MONITORENUMPROC(callback)
    if not user32.EnumDisplayMonitors(None, None, proc, 0):
        raise PerceptionError("EnumDisplayMonitors failed")
    result: list[MonitorInfo] = []
    for handle in handles:
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if not user32.GetMonitorInfoW(ctypes.c_void_p(handle), ctypes.byref(info)):
            continue
        width = info.rcMonitor.right - info.rcMonitor.left
        height = info.rcMonitor.bottom - info.rcMonitor.top
        dpi_x, dpi_y = _monitor_dpi(handle)
        device = info.szDevice or f"display-{handle}"
        result.append(
            MonitorInfo(
                monitor_id=device,
                name=device,
                left=info.rcMonitor.left,
                top=info.rcMonitor.top,
                width=width,
                height=height,
                dpi_x=dpi_x,
                dpi_y=dpi_y,
                scale=round(dpi_x / 96.0, 3),
                is_primary=bool(info.dwFlags & _MONITORINFOF_PRIMARY),
            )
        )
    return sorted(result, key=lambda item: (not item.is_primary, item.left, item.top))


def _monitor_dpi(handle: int) -> tuple[int, int]:
    try:
        dpi_x = wintypes.UINT()
        dpi_y = wintypes.UINT()
        if (
            ctypes.windll.shcore.GetDpiForMonitor(
                ctypes.c_void_p(handle),
                _MDT_EFFECTIVE_DPI,
                ctypes.byref(dpi_x),
                ctypes.byref(dpi_y),
            )
            == 0
        ):
            return int(dpi_x.value), int(dpi_y.value)
    except (AttributeError, OSError):
        pass
    try:
        dpi = int(ctypes.windll.user32.GetDpiForSystem())
        return dpi, dpi
    except (AttributeError, OSError):
        return 96, 96


def _mss_monitors() -> list[MonitorInfo]:
    sct = _cached_mss(_mss_factory())
    raw = sct.monitors
    result: list[MonitorInfo] = []
    for index, monitor in enumerate(raw):
        if index == 0:
            continue
        result.append(
            MonitorInfo(
                monitor_id=f"monitor-{index}",
                name=f"Monitor {index}",
                left=int(monitor["left"]),
                top=int(monitor["top"]),
                width=int(monitor["width"]),
                height=int(monitor["height"]),
                is_primary=index == 1,
            )
        )
    return result
