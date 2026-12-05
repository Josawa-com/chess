"""Windows mouse boundary.

The real adapter intentionally contains no SendInput call in Phase 1. This keeps
the "execution disabled" guarantee structural rather than a CLI-only warning.
"""

from __future__ import annotations

from chess_ai.errors import FeatureNotAvailableError


class WindowsMouseController:
    """Phase 4 placeholder that cannot move the user's cursor."""

    async def move(self, x: int, y: int) -> None:
        raise FeatureNotAvailableError(
            "mouse movement is not implemented until Phase 4",
            details={"x": x, "y": y},
        )

    async def click(self, x: int, y: int, *, button: str = "left") -> None:
        raise FeatureNotAvailableError(
            "mouse click is not implemented until Phase 4",
            details={"x": x, "y": y, "button": button},
        )

    async def drag(
        self,
        from_x: int,
        from_y: int,
        to_x: int,
        to_y: int,
        *,
        button: str = "left",
    ) -> None:
        raise FeatureNotAvailableError(
            "mouse drag is not implemented until Phase 4",
            details={
                "from_x": from_x,
                "from_y": from_y,
                "to_x": to_x,
                "to_y": to_y,
                "button": button,
            },
        )
