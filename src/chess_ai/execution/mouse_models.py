"""Mouse/input data models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MouseButton = Literal["left", "right", "middle"]


class MouseStatus(StrEnum):
    READY = "READY"
    DISABLED = "DISABLED"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    NOT_WINDOWS = "NOT_WINDOWS"
    ERROR = "ERROR"


class ExecutionTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str = "local-fixture"
    origin: str
    tab_id: str
    process_id: int | None = None
    window_handle: int | None = None
    title: str = ""


class ExecutionAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorization_id: str
    target_id: str
    origin: str
    tab_id: str
    authorized_by: str
    reason: str
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    local_only: bool = True

    def is_valid_at(self, now: datetime) -> bool:
        return now <= self.expires_at and bool(self.reason.strip())


class MousePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: int
    y: int


class MouseOperationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    delivered: bool
    verified: bool
    operation: str
    point: MousePoint | None = None
    detail: str = ""
    released: bool = True


class ViewportMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    screen_x: float = 0.0
    screen_y: float = 0.0
    outer_width: float = 0.0
    outer_height: float = 0.0
    inner_width: float = 0.0
    inner_height: float = 0.0
    device_scale_factor: float = 1.0
    scroll_x: float = 0.0
    scroll_y: float = 0.0
    board_css_bbox: tuple[float, float, float, float] | None = None

    @property
    def border_px(self) -> float:
        return max(0.0, (self.outer_width - self.inner_width) / 2.0)

    @property
    def viewport_origin(self) -> tuple[float, float]:
        border = self.border_px
        top_chrome = max(0.0, self.outer_height - self.inner_height - border)
        return self.screen_x + border, self.screen_y + top_chrome

    def viewport_to_screen(self, css_x: float, css_y: float) -> tuple[int, int]:
        origin_x, origin_y = self.viewport_origin
        scale = self.device_scale_factor
        return int(round(origin_x + css_x * scale)), int(round(origin_y + css_y * scale))


class WindowMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hwnd: int
    pid: int
    title: str = ""
    left: int
    top: int
    width: int
    height: int
    client_left: int
    client_top: int
    client_width: int
    client_height: int
    client_origin_screen: tuple[int, int]
    dpi: int = 96
    scale: float = 1.0


class MouseDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: MouseStatus
    windows: bool
    cursor: MousePoint | None = None
    virtual_left: int = 0
    virtual_top: int = 0
    virtual_width: int = 0
    virtual_height: int = 0
    monitors: int = 0
    dpi_scale: float = 1.0
    foreground_window: int | None = None
    notes: tuple[str, ...] = ()
