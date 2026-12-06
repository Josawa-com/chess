"""Windows monitor/window/DPI diagnostics for mouse mapping."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from chess_ai.execution.mouse_models import MouseDiagnostics, MouseStatus, WindowMetrics
from chess_ai.execution.windows_input import SendInputBackend
from chess_ai.perception.screen_capture import ScreenCapture


class WindowsWindowInspector:
    def find_window_for_pid(self, pid: int) -> WindowMetrics | None:
        if os.name != "nt":
            return None
        handles: list[int] = []

        def callback(handle, _data):  # type: ignore[no-untyped-def]
            process_id = wintypes.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(handle, ctypes.byref(process_id))
            if process_id.value == pid and ctypes.windll.user32.IsWindowVisible(handle):
                length = ctypes.windll.user32.GetWindowTextLengthW(handle)
                if length > 0:
                    handles.append(int(handle))
            return True

        proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(callback)
        ctypes.windll.user32.EnumWindows(proc, 0)
        if not handles:
            return None
        return self.metrics(handles[0])

    def metrics(self, hwnd: int) -> WindowMetrics:
        if os.name != "nt":
            raise RuntimeError("Windows only")
        user32 = ctypes.windll.user32
        window_rect = wintypes.RECT()
        client_rect = wintypes.RECT()
        if not user32.GetWindowRect(int(hwnd), ctypes.byref(window_rect)):
            raise RuntimeError("GetWindowRect failed")
        if not user32.GetClientRect(int(hwnd), ctypes.byref(client_rect)):
            raise RuntimeError("GetClientRect failed")
        point = wintypes.POINT()
        user32.ClientToScreen(int(hwnd), ctypes.byref(point))
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(int(hwnd), ctypes.byref(pid))
        length = user32.GetWindowTextLengthW(int(hwnd))
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(int(hwnd), buffer, length + 1)
        dpi = _dpi_for_window(int(hwnd))
        return WindowMetrics(
            hwnd=int(hwnd),
            pid=int(pid.value),
            title=buffer.value,
            left=int(window_rect.left),
            top=int(window_rect.top),
            width=max(0, int(window_rect.right - window_rect.left)),
            height=max(0, int(window_rect.bottom - window_rect.top)),
            client_left=0,
            client_top=0,
            client_width=max(0, int(client_rect.right - client_rect.left)),
            client_height=max(0, int(client_rect.bottom - client_rect.top)),
            client_origin_screen=(int(point.x), int(point.y)),
            dpi=dpi,
            scale=round(dpi / 96.0, 3),
        )

    def diagnostics(self) -> MouseDiagnostics:
        capture = ScreenCapture()
        monitors = capture.list_monitors()
        backend = SendInputBackend()
        try:
            cursor = backend.cursor_position()
        except Exception:
            cursor = None
        try:
            left, top, width, height = backend.virtual_bounds()
        except Exception:
            left = top = width = height = 0
        foreground = None
        if os.name == "nt":
            foreground = int(ctypes.windll.user32.GetForegroundWindow()) or None
        primary = next(
            (item for item in monitors if item.is_primary),
            monitors[0] if monitors else None,
        )
        return MouseDiagnostics(
            status=_status(),
            windows=os.name == "nt",
            cursor=cursor,
            virtual_left=left,
            virtual_top=top,
            virtual_width=width,
            virtual_height=height,
            monitors=len(monitors),
            dpi_scale=primary.scale if primary else 1.0,
            foreground_window=foreground,
            notes=("window capture is visible-region only",),
        )


def _dpi_for_window(hwnd: int) -> int:
    try:
        return int(ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd)))
    except (AttributeError, OSError):
        return 96


def _status() -> MouseStatus:
    return MouseStatus.READY if os.name == "nt" else MouseStatus.NOT_WINDOWS


def activate_window(hwnd: int) -> bool:
    """Raise and focus a window so visible-region capture sees the fixture.

    Windows may refuse foreground changes from a background process. Attaching
    the current thread to the current and target input queues is the standard
    cooperative workaround. This function never sends synthetic input.
    """

    if os.name != "nt":
        return False
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.AttachThreadInput.argtypes = [
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.BOOL,
    ]
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL

    target = wintypes.HWND(hwnd)
    user32.ShowWindow(target, 9)
    foreground = user32.GetForegroundWindow()
    current_thread = int(kernel32.GetCurrentThreadId())
    target_thread = int(
        user32.GetWindowThreadProcessId(target, None)
    )
    foreground_thread = (
        int(user32.GetWindowThreadProcessId(foreground, None))
        if foreground
        else 0
    )
    attached: list[int] = []
    try:
        for thread in (foreground_thread, target_thread):
            if (
                thread
                and thread != current_thread
                and user32.AttachThreadInput(current_thread, thread, True)
            ):
                attached.append(thread)
        user32.SetForegroundWindow(target)
        user32.BringWindowToTop(target)
        flags = 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
        user32.SetWindowPos(target, wintypes.HWND(-1), 0, 0, 0, 0, flags)
        user32.SetWindowPos(target, wintypes.HWND(-2), 0, 0, 0, 0, flags)
    finally:
        for thread in attached:
            user32.AttachThreadInput(current_thread, thread, False)
    return int(user32.GetForegroundWindow() or 0) == int(hwnd)
