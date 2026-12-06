"""Screen capture region validation tests."""

from __future__ import annotations

import pytest

from chess_ai.errors import PerceptionError
from chess_ai.perception.screen_capture import validate_capture_region

VIRTUAL = (-1920, 0, 3456, 1080)


@pytest.mark.parametrize(
    "region",
    [
        (-1920, 0, 1920, 1080),
        (0, 0, 1536, 864),
        (0, 0, 1536, 1080),
        (-1920, 0, 3456, 1080),
    ],
)
def test_regions_inside_the_virtual_desktop_are_accepted(
    region: tuple[int, int, int, int],
) -> None:
    validate_capture_region(region, VIRTUAL)


@pytest.mark.parametrize(
    "region",
    [
        (0, 0, 0, 100),
        (0, 0, 100, 0),
        (-2000, 0, 100, 100),
        (0, -10, 100, 100),
        (1500, 0, 100, 100),
        (0, 1000, 100, 100),
        (-1920, 0, 3457, 1080),
    ],
)
def test_regions_outside_the_virtual_desktop_are_rejected(
    region: tuple[int, int, int, int],
) -> None:
    with pytest.raises(PerceptionError):
        validate_capture_region(region, VIRTUAL)
