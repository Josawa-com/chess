"""Windows SendInput mouse backend."""

from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes

from chess_ai.errors import PerceptionError
from chess_ai.execution.mouse_models import MouseButton, MousePoint
from chess_ai.perception.screen_capture import ensure_dpi_awareness

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_MOVE_NOCOALESCE = 0x2000
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]


_BUTTON_FLAGS: dict[str, tuple[int, int]] = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


class SendInputBackend:
    def __init__(self) -> None:
        ensure_dpi_awareness()
        self._pressed: set[str] = set()
        self._lock = threading.RLock()

    @property
    def available(self) -> bool:
        return os.name == "nt"

    def virtual_bounds(self) -> tuple[int, int, int, int]:
        self._require_windows()
        user32 = ctypes.windll.user32
        left = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
        top = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
        width = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
        height = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
        if width <= 0 or height <= 0:
            raise PerceptionError("virtual desktop metrics are unavailable")
        return left, top, width, height

    def cursor_position(self) -> MousePoint:
        self._require_windows()
        point = wintypes.POINT()
        if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
            raise PerceptionError("GetCursorPos failed")
        return MousePoint(x=int(point.x), y=int(point.y))

    def move_to(self, x: int, y: int) -> None:
        self._require_windows()
        nx, ny = self._normalize(x, y)
        move = self._mouse(
            nx,
            ny,
            MOUSEEVENTF_MOVE
            | MOUSEEVENTF_ABSOLUTE
            | MOUSEEVENTF_VIRTUALDESK
            | MOUSEEVENTF_MOVE_NOCOALESCE,
        )
        for _ in range(5):
            self._send(move)
            time.sleep(0.01)
            current = self.cursor_position()
            if abs(current.x - x) <= 1 and abs(current.y - y) <= 1:
                return

    def button_down(self, button: MouseButton = "left") -> None:
        self._require_windows()
        if button not in _BUTTON_FLAGS:
            raise PerceptionError("unknown mouse button", details={"button": button})
        with self._lock:
            self._send(self._mouse(0, 0, _BUTTON_FLAGS[button][0]))
            self._pressed.add(button)

    def button_up(self, button: MouseButton = "left") -> None:
        self._require_windows()
        if button not in _BUTTON_FLAGS:
            raise PerceptionError("unknown mouse button", details={"button": button})
        with self._lock:
            if button not in self._pressed:
                return
            self._send(self._mouse(0, 0, _BUTTON_FLAGS[button][1]))
            self._pressed.discard(button)

    def click(
        self,
        x: int,
        y: int,
        button: MouseButton = "left",
        *,
        hold_ms: int = 0,
        delay_ms: int = 0,
    ) -> None:
        self.move_to(x, y)
        if delay_ms > 0:
            time.sleep(delay_ms / 1000)
        with self._lock:
            try:
                self.button_down(button)
                if hold_ms > 0:
                    time.sleep(hold_ms / 1000)
            finally:
                self.button_up(button)

    def double_click(
        self,
        x: int,
        y: int,
        button: MouseButton = "left",
        *,
        hold_ms: int = 0,
        delay_ms: int = 0,
    ) -> None:
        self.click(x, y, button, hold_ms=hold_ms, delay_ms=delay_ms)
        self.click(x, y, button, hold_ms=hold_ms, delay_ms=delay_ms)

    def release_all(self) -> bool:
        if os.name != "nt":
            return True
        with self._lock:
            try:
                for button in tuple(self._pressed):
                    self._send(self._mouse(0, 0, _BUTTON_FLAGS[button][1]))
                self._pressed.clear()
                return True
            except Exception:
                return False

    def pressed_buttons(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._pressed))

    def _normalize(self, x: int, y: int) -> tuple[int, int]:
        left, top, width, height = self.virtual_bounds()
        if not (left <= x < left + width and top <= y < top + height):
            raise PerceptionError(
                "mouse coordinate is outside the virtual desktop",
                details={"x": x, "y": y, "virtual": [left, top, width, height]},
            )
        nx = int(round((x - left) * 65535 / max(1, width - 1)))
        ny = int(round((y - top) * 65535 / max(1, height - 1)))
        return nx, ny

    @staticmethod
    def _mouse(dx: int, dy: int, flags: int) -> INPUT:
        return INPUT(
            type=INPUT_MOUSE,
            union=_INPUTUNION(
                mi=MOUSEINPUT(
                    dx=dx,
                    dy=dy,
                    mouseData=0,
                    dwFlags=flags,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )

    @staticmethod
    def _send(item: INPUT) -> None:
        sent = ctypes.windll.user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT))
        if sent != 1:
            raise PerceptionError("SendInput rejected the mouse event")

    @staticmethod
    def _require_windows() -> None:
        if os.name != "nt":
            raise PerceptionError("Windows mouse input requires Windows")
