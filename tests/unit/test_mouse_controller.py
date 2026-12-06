"""Guarded mouse controller tests with a fake backend (no real input)."""

from __future__ import annotations

import pytest

from chess_ai.core.config import ExecutionSettings
from chess_ai.errors import ExecutionDeniedError
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.execution.mouse_models import MouseButton, MousePoint, MouseStatus


class FakeBackend:
    available = True

    def __init__(self) -> None:
        self.cursor = MousePoint(x=0, y=0)
        self.pressed: set[str] = set()
        self.calls: list[tuple[object, ...]] = []
        self.raise_on_down = False
        self.raise_on_up = False
        self.cursor_override: MousePoint | None = None

    def move_to(self, x: int, y: int) -> None:
        self.calls.append(("move_to", x, y))
        self.cursor = MousePoint(x=x, y=y)

    def click(
        self,
        x: int,
        y: int,
        button: MouseButton = "left",
        *,
        hold_ms: int = 0,
        delay_ms: int = 0,
    ) -> None:
        self.calls.append(("click", x, y, button, hold_ms, delay_ms))
        self.cursor = MousePoint(x=x, y=y)

    def double_click(
        self,
        x: int,
        y: int,
        button: MouseButton = "left",
        *,
        hold_ms: int = 0,
        delay_ms: int = 0,
    ) -> None:
        self.calls.append(("double_click", x, y, button, hold_ms, delay_ms))

    def button_down(self, button: MouseButton = "left") -> None:
        self.calls.append(("button_down", button))
        if self.raise_on_down:
            raise RuntimeError("down failed")
        self.pressed.add(button)

    def button_up(self, button: MouseButton = "left") -> None:
        self.calls.append(("button_up", button))
        if self.raise_on_up:
            raise RuntimeError("up failed")
        self.pressed.discard(button)

    def cursor_position(self) -> MousePoint:
        return self.cursor_override or self.cursor

    def release_all(self) -> bool:
        self.calls.append(("release_all",))
        self.pressed.clear()
        return True

    def pressed_buttons(self) -> tuple[str, ...]:
        return tuple(sorted(self.pressed))


def _controller(
    backend: FakeBackend,
    *,
    mode: str = "enabled",
) -> WindowsMouseController:
    return WindowsMouseController(
        ExecutionSettings(mouse_execution_mode=mode),  # type: ignore[arg-type]
        backend=backend,
    )


async def test_disabled_controller_refuses_real_input() -> None:
    backend = FakeBackend()
    controller = _controller(backend, mode="disabled")
    with pytest.raises(ExecutionDeniedError):
        await controller.move_checked(10, 10)
    with pytest.raises(ExecutionDeniedError):
        await controller.click_checked(10, 10)
    with pytest.raises(ExecutionDeniedError):
        await controller.drag(0, 0, 10, 10)
    assert backend.calls == []


async def test_dry_run_controller_also_refuses_real_input() -> None:
    backend = FakeBackend()
    controller = _controller(backend, mode="dry_run")
    with pytest.raises(ExecutionDeniedError):
        await controller.click_checked(10, 10)
    assert backend.calls == []


async def test_move_checks_cursor_position() -> None:
    backend = FakeBackend()
    controller = _controller(backend)
    result = await controller.move_checked(120, 240)
    assert result.success is True
    assert result.delivered is True
    assert result.verified is True
    assert result.point == MousePoint(x=120, y=240)
    assert backend.cursor == MousePoint(x=120, y=240)


async def test_cursor_mismatch_is_reported_not_hidden() -> None:
    backend = FakeBackend()
    backend.cursor_override = MousePoint(x=1, y=1)
    controller = _controller(backend)
    result = await controller.move_checked(120, 240)
    assert result.delivered is True
    assert result.verified is False
    assert result.detail.startswith("cursor_mismatch")


async def test_click_releases_the_button() -> None:
    backend = FakeBackend()
    controller = _controller(backend)
    result = await controller.click_checked(10, 20)
    assert result.delivered is True
    assert result.released is True
    assert ("click", 10, 20, "left", 60, 60) in backend.calls
    assert ("release_all",) in backend.calls
    assert backend.pressed == set()


async def test_double_click_releases_the_button() -> None:
    backend = FakeBackend()
    controller = _controller(backend)
    result = await controller.double_click_checked(30, 40)
    assert result.delivered is True
    assert ("double_click", 30, 40, "left", 60, 60) in backend.calls
    assert backend.pressed == set()


async def test_drag_releases_even_when_button_down_fails() -> None:
    backend = FakeBackend()
    backend.raise_on_down = True
    controller = _controller(backend)
    with pytest.raises(RuntimeError):
        await controller.drag(0, 0, 50, 50)
    assert ("button_up", "left") in backend.calls
    assert backend.pressed == set()
    assert ("release_all",) in backend.calls


async def test_drag_delivers_move_and_releases() -> None:
    backend = FakeBackend()
    controller = _controller(backend)
    await controller.drag(10, 10, 60, 60)
    assert ("move_to", 10, 10) in backend.calls
    assert ("button_down", "left") in backend.calls
    assert ("move_to", 60, 60) in backend.calls
    assert ("button_up", "left") in backend.calls
    assert backend.pressed == set()


async def test_button_down_and_up_are_explicit() -> None:
    backend = FakeBackend()
    controller = _controller(backend)
    await controller.button_down("right")
    assert backend.pressed == {"right"}
    await controller.button_up("right")
    assert backend.pressed == set()


def test_status_reports_mode_and_buttons() -> None:
    backend = FakeBackend()
    controller = _controller(backend)
    status = controller.status()
    assert status["status"] == MouseStatus.READY.value
    assert status["mode"] == "enabled"
    assert status["pressed_buttons"] == []


def test_disabled_status_is_honest() -> None:
    controller = _controller(FakeBackend(), mode="disabled")
    assert controller.status()["status"] == MouseStatus.DISABLED.value


def test_release_all_delegates_to_backend() -> None:
    backend = FakeBackend()
    backend.pressed.add("left")
    controller = _controller(backend)
    assert controller.release_all() is True
    assert backend.pressed == set()
