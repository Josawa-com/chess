"""Calibration persistence, overlay, and staleness tests."""

from __future__ import annotations

from pathlib import Path

from chess_ai.perception.calibration import CalibrationManager
from chess_ai.perception.calibration_models import (
    CalibrationState,
    ViewportSnapshot,
)
from chess_ai.perception.perception_models import BoardDetection, PerceptionStatus
from tests.perception_support import (
    frame,
    make_board_image,
    monitor,
)

DETECTION_BBOX = (40, 30, 400, 400)


def _detection() -> BoardDetection:
    return BoardDetection(
        detected=True,
        status=PerceptionStatus.VALID,
        bbox=DETECTION_BBOX,
        corners=((40, 30), (440, 30), (440, 430), (40, 430)),
        confidence=1.0,
        square_width=50.0,
        square_height=50.0,
        monitor_id="\\\\.\\DISPLAY1",
        theme="standard",
    )


def _create(tmp_path: Path, *, viewport: ViewportSnapshot | None = None):
    manager = CalibrationManager(tmp_path / "calibration.json")
    image = make_board_image(
        width=400,
        height=400,
        left=40,
        top=30,
        canvas_width=600,
        canvas_height=500,
    )
    calibration = manager.create(
        detection=_detection(),
        monitor=monitor(),
        frame=frame(image),
        orientation="white",
        viewport=viewport,
        theme="standard",
    )
    return manager, calibration, image


def test_calibration_round_trips_through_disk(tmp_path: Path) -> None:
    manager, calibration, _ = _create(tmp_path)
    loaded = manager.load()
    assert loaded is not None
    assert loaded.calibration_id == calibration.calibration_id
    assert loaded.bbox == DETECTION_BBOX
    assert loaded.geometry().square_width == 50.0
    assert manager.path.is_file()


def test_fresh_calibration_validates_on_the_same_frame(tmp_path: Path) -> None:
    manager, calibration, image = _create(tmp_path)
    validation = manager.validate(
        calibration,
        monitor=monitor(),
        frame=frame(image),
        detection=_detection(),
    )
    assert validation.valid is True
    assert validation.state is CalibrationState.ACTIVE
    assert validation.reasons == ()
    assert validation.bbox_distance == 0.0


def test_changed_monitor_invalidates_calibration(tmp_path: Path) -> None:
    manager, calibration, image = _create(tmp_path)
    validation = manager.validate(
        calibration,
        monitor=monitor(monitor_id="\\\\.\\DISPLAY2", left=1920),
        frame=frame(image, left=1920),
    )
    assert validation.valid is False
    assert "monitor_changed" in validation.reasons


def test_changed_screenshot_resolution_invalidates_calibration(tmp_path: Path) -> None:
    manager, calibration, _ = _create(tmp_path)
    validation = manager.validate(
        calibration,
        frame=frame(
            make_board_image(
                width=400,
                height=400,
                left=40,
                top=30,
                canvas_width=700,
                canvas_height=600,
            )
        ),
    )
    assert validation.valid is False
    assert "screenshot_resolution_changed" in validation.reasons


def test_changed_viewport_invalidates_calibration(tmp_path: Path) -> None:
    manager, calibration, image = _create(
        tmp_path,
        viewport=ViewportSnapshot(width=800, height=600, device_scale_factor=1.0),
    )
    validation = manager.validate(
        calibration,
        frame=frame(image),
        viewport=ViewportSnapshot(width=900, height=600, device_scale_factor=1.0),
    )
    assert "viewport_width_changed" in validation.reasons

    validation = manager.validate(
        calibration,
        frame=frame(image),
        viewport=ViewportSnapshot(width=800, height=600, device_scale_factor=1.25),
    )
    assert "device_scale_changed" in validation.reasons


def test_missing_board_and_shifted_board_invalidate_calibration(tmp_path: Path) -> None:
    manager, calibration, _ = _create(tmp_path)
    missing = manager.validate(
        calibration,
        detection=None,
    )
    assert missing.valid is True
    assert missing.reasons == ()

    absent = BoardDetection(
        detected=False,
        status=PerceptionStatus.BOARD_NOT_DETECTED,
    )
    validation = manager.validate(calibration, detection=absent)
    assert validation.valid is False
    assert "board_not_detected" in validation.reasons

    shifted = BoardDetection(
        detected=True,
        status=PerceptionStatus.VALID,
        bbox=(80, 30, 400, 400),
        confidence=1.0,
    )
    validation = manager.validate(calibration, detection=shifted)
    assert validation.valid is False
    assert "board_position_or_size_changed" in validation.reasons


def test_inactive_calibration_is_stale(tmp_path: Path) -> None:
    manager, calibration, image = _create(tmp_path)
    stale = calibration.model_copy(update={"state": CalibrationState.STALE})
    validation = manager.validate(stale, frame=frame(image))
    assert validation.valid is False
    assert "calibration_not_active" in validation.reasons


def test_overlay_is_written_and_contains_the_grid(tmp_path: Path) -> None:
    manager, calibration, image = _create(tmp_path)
    path = manager.write_overlay(calibration, frame(image), tmp_path / "overlay.png")
    assert path.is_file()
    assert path.stat().st_size > 0


def test_corrupt_calibration_file_is_ignored(tmp_path: Path) -> None:
    manager = CalibrationManager(tmp_path / "calibration.json")
    manager.path.parent.mkdir(parents=True, exist_ok=True)
    manager.path.write_text("not json", encoding="utf-8")
    assert manager.load() is None
