"""Guarded Windows mouse controller."""

from __future__ import annotations

import asyncio
import time
from typing import Any, cast

from chess_ai.core.config import ExecutionSettings
from chess_ai.errors import ExecutionDeniedError, PerceptionError
from chess_ai.execution.mouse_models import (
    MouseButton,
    MouseOperationResult,
    MousePoint,
    MouseStatus,
)
from chess_ai.execution.windows_input import SendInputBackend
from chess_ai.safety.execution_guard import ExecutionGuard


class WindowsMouseController:
    """Mouse delivery only. It never chooses chess moves or strategies."""

    def __init__(
        self,
        settings: ExecutionSettings,
        *,
        guard: ExecutionGuard | None = None,
        backend: Any | None = None,
    ) -> None:
        self._settings = settings
        self._guard = guard
        self._backend = backend or SendInputBackend()

    @property
    def backend(self) -> Any:
        return self._backend

    def status(self) -> dict[str, object]:
        mode = self._settings.mouse_execution_mode
        state = MouseStatus.DISABLED
        if mode != "disabled":
            state = MouseStatus.READY
        if self._guard is not None:
            decision = self._guard.evaluate("mouse status")
            if decision.code == "emergency_stop_active":
                state = MouseStatus.EMERGENCY_STOP
            elif decision.code == "execution_disabled":
                state = MouseStatus.DISABLED
        return {
            "status": state.value,
            "mode": mode,
            "available": bool(getattr(self._backend, "available", True)),
            "pressed_buttons": list(self._backend.pressed_buttons()),
        }

    def cursor_position(self) -> MousePoint:
        return self._backend.cursor_position()

    def release_all(self) -> bool:
        return bool(self._backend.release_all())

    async def move(self, x: int, y: int) -> None:
        await self.move_checked(x, y)

    async def move_checked(self, x: int, y: int) -> MouseOperationResult:
        await self._guard_action("mouse move")
        result: MouseOperationResult | None = None
        for attempt in range(5):
            result = await self._run(
                "move",
                lambda: self._backend.move_to(x, y),
                point=MousePoint(x=x, y=y),
                verify=True,
            )
            if result.verified:
                return result
            if attempt < 4:
                await asyncio.sleep(self._settings.action_delay_ms / 1000)
        assert result is not None
        return result

    async def click(self, x: int, y: int, *, button: str = "left") -> None:
        await self.click_checked(x, y, button=button)  # type: ignore[arg-type]

    async def click_checked(
        self,
        x: int,
        y: int,
        *,
        button: MouseButton = "left",
    ) -> MouseOperationResult:
        await self._guard_action("mouse click")
        result = await self._run(
            "click",
            lambda: self._backend.click(
                x,
                y,
                button,
                hold_ms=self._settings.click_hold_ms,
                delay_ms=self._settings.click_move_delay_ms,
            ),
            point=MousePoint(x=x, y=y),
            verify=True,
        )
        self._backend.release_all()
        return result

    async def double_click_checked(
        self,
        x: int,
        y: int,
        *,
        button: MouseButton = "left",
    ) -> MouseOperationResult:
        await self._guard_action("mouse double click")
        result = await self._run(
            "double_click",
            lambda: self._backend.double_click(
                x,
                y,
                button,
                hold_ms=self._settings.click_hold_ms,
                delay_ms=self._settings.click_move_delay_ms,
            ),
            point=MousePoint(x=x, y=y),
            verify=True,
        )
        self._backend.release_all()
        return result

    async def button_down(self, button: MouseButton = "left") -> None:
        await self._guard_action("mouse button down")
        await self._run("button_down", lambda: self._backend.button_down(button))

    async def button_up(self, button: MouseButton = "left") -> None:
        await self._run("button_up", lambda: self._backend.button_up(button))

    async def drag(
        self,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        *,
        button: str = "left",
    ) -> None:
        await self._guard_action("mouse drag")
        backend = self._backend
        typed_button = cast(MouseButton, button)
        try:
            await asyncio.to_thread(backend.move_to, from_x, from_y)
            await asyncio.to_thread(lambda: backend.button_down(typed_button))
            await asyncio.sleep(self._settings.click_settle_ms / 1000)
            await asyncio.to_thread(backend.move_to, to_x, to_y)
        finally:
            await asyncio.to_thread(lambda: backend.button_up(typed_button))
            backend.release_all()

    async def _run(
        self,
        operation: str,
        action: Any,
        *,
        point: MousePoint | None = None,
        verify: bool = False,
    ) -> MouseOperationResult:
        timeout = self._settings.input_timeout_ms / 1000
        try:
            await asyncio.wait_for(asyncio.to_thread(action), timeout=timeout)
            verified = True
            detail = "delivered"
            if verify and point is not None:
                await asyncio.sleep(self._settings.action_delay_ms / 1000)
                actual = await asyncio.to_thread(self._backend.cursor_position)
                verified = (
                    abs(actual.x - point.x) <= 2 and abs(actual.y - point.y) <= 2
                )
                detail = (
                    "cursor_verified"
                    if verified
                    else f"cursor_mismatch: got {actual.x},{actual.y}"
                )
            return MouseOperationResult(
                success=True,
                delivered=True,
                verified=verified,
                operation=operation,
                point=point,
                detail=detail,
                released=not self._backend.pressed_buttons(),
            )
        except TimeoutError as exc:
            self._backend.release_all()
            raise PerceptionError(
                "mouse input timed out",
                details={
                    "operation": operation,
                    "timeout_ms": self._settings.input_timeout_ms,
                },
            ) from exc
        except Exception:
            self._backend.release_all()
            raise

    async def _guard_action(self, action: str) -> None:
        if self._settings.mouse_execution_mode != "enabled":
            raise ExecutionDeniedError(
                "mouse execution is disabled",
                details={
                    "action": action,
                    "mode": self._settings.mouse_execution_mode,
                },
            )
        if self._guard is not None:
            self._guard.require(action)


def wait_for_cursor(
    backend: Any,
    expected: MousePoint,
    *,
    timeout_s: float = 0.5,
    tolerance: int = 2,
) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        position = backend.cursor_position()
        if abs(position.x - expected.x) <= tolerance and abs(position.y - expected.y) <= tolerance:
            return True
        time.sleep(0.01)
    return False
