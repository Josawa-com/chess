"""Resolve board orientation from verified metadata or calibration."""

from __future__ import annotations

from chess_ai.perception.perception_models import Orientation


class OrientationResolver:
    """DOM metadata wins only when well-formed; calibration is the fallback."""

    @staticmethod
    def from_value(value: str | None) -> Orientation | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if normalized in {"white", "w", "white-bottom", "white_at_bottom"}:
            return "white"
        if normalized in {"black", "b", "black-bottom", "black_at_bottom"}:
            return "black"
        return None

    def resolve(
        self,
        *,
        dom_value: str | None,
        calibration: Orientation | None,
        default: Orientation = "white",
    ) -> Orientation:
        return self.from_value(dom_value) or calibration or default
