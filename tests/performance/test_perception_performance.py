"""Measured Phase 4 capture, detection, and recognition performance.

Thresholds are deliberately generous so the test reports evidence without
becoming flaky on a slow CI desktop. The JSON line records real measurements.
"""

from __future__ import annotations

import json
import os
import time
from statistics import mean

import pytest

from chess_ai.errors import PerceptionError
from chess_ai.perception.board_detector import BoardDetector
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.piece_recognition import PieceRecognizer
from chess_ai.perception.screen_capture import ScreenCapture
from tests.perception_support import (
    STANDARD_THEME,
    STARTING_PIECES,
    make_board_image,
)

pytestmark = [pytest.mark.integration, pytest.mark.performance]


def _desktop_capture() -> ScreenCapture:
    if os.name != "nt":
        pytest.skip("BLOCKED: interactive Windows desktop is required")
    try:
        capture = ScreenCapture()
        monitors = capture.list_monitors()
    except (PerceptionError, OSError) as exc:
        pytest.skip(f"BLOCKED: screen capture unavailable: {exc}")
    if not monitors:
        pytest.skip("BLOCKED: no desktop monitors were reported")
    return capture


def test_real_monitor_capture_latency() -> None:
    capture = _desktop_capture()
    primary = capture.list_monitors()[0]
    samples: list[float] = []
    for _ in range(5):
        started = time.perf_counter()
        frame = capture.capture_monitor(primary.monitor_id)
        samples.append(time.perf_counter() - started)
        assert frame.width == primary.width
        assert frame.height == primary.height
    report = {
        "metric": "real_monitor_capture",
        "resolution": [primary.width, primary.height],
        "samples": len(samples),
        "mean_ms": round(mean(samples) * 1000, 2),
        "max_ms": round(max(samples) * 1000, 2),
    }
    print(json.dumps(report))
    assert mean(samples) < 1.5, report


def test_detection_latency_on_full_hd_frame() -> None:
    image = make_board_image(
        width=500,
        height=500,
        left=700,
        top=300,
        canvas_width=1920,
        canvas_height=1080,
        pieces=STARTING_PIECES,
    )
    detector = BoardDetector(STANDARD_THEME)
    samples: list[float] = []
    for _ in range(8):
        started = time.perf_counter()
        detection = detector.detect(image)
        samples.append(time.perf_counter() - started)
        assert detection.detected is True
        assert detection.bbox is not None
    report = {
        "metric": "board_detection",
        "resolution": [1920, 1080],
        "runs": len(samples),
        "mean_ms": round(mean(samples) * 1000, 2),
        "max_ms": round(max(samples) * 1000, 2),
    }
    print(json.dumps(report))
    assert mean(samples) < 2.0, report


def test_piece_recognition_latency_for_twelve_pieces() -> None:
    image = make_board_image(
        width=400,
        height=400,
        left=50,
        top=50,
        canvas_width=500,
        canvas_height=500,
        pieces={
            "a1": "wK",
            "b1": "wQ",
            "c1": "wR",
            "d1": "wB",
            "e1": "wN",
            "f1": "wP",
            "a8": "bK",
            "b8": "bQ",
            "c8": "bR",
            "d8": "bB",
            "e8": "bN",
            "f8": "bP",
        },
    )
    geometry = BoardGeometry(left=50, top=50, width=400, height=400)
    recognizer = PieceRecognizer(STANDARD_THEME)
    samples: list[float] = []
    for _ in range(8):
        started = time.perf_counter()
        result = recognizer.recognize(image, geometry)
        samples.append(time.perf_counter() - started)
        assert len(result.piece_map) == 12
    report = {
        "metric": "piece_recognition_64_squares",
        "runs": len(samples),
        "mean_ms": round(mean(samples) * 1000, 2),
        "max_ms": round(max(samples) * 1000, 2),
    }
    print(json.dumps(report))
    assert mean(samples) < 2.0, report
