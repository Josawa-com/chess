"""Real Phase 4 integration: MSS capture, OpenCV vision, and SendInput execution.

This test uses the real interactive Windows desktop and a headful, dedicated
Chrome window. It never touches a public chess site: the fixture is localhost.

If Chrome, Playwright, or the interactive desktop is unavailable, the test is
reported as BLOCKED (pytest skip) rather than replaced by a mock pass.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import chess
import pytest

from chess_ai.bootstrap import create_browser_connector
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.core.config import Settings
from chess_ai.errors import PerceptionError
from chess_ai.execution.authorization import (
    ExecutionAuditor,
    ExecutionAuthorizer,
    issue_local_authorization,
)
from chess_ai.execution.execution_models import ExecutionRequest, ExecutionStatus
from chess_ai.execution.execution_store import ExecutionStore
from chess_ai.execution.execution_verifier import ExecutionVerifier
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.execution.mouse_diagnostics import (
    WindowsWindowInspector,
    activate_window,
)
from chess_ai.execution.mouse_models import ExecutionTarget
from chess_ai.execution.move_executor import MoveExecutor
from chess_ai.perception.board_detector import BoardDetector
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.calibration import CalibrationManager
from chess_ai.perception.calibration_models import ViewportSnapshot
from chess_ai.perception.piece_recognition import PieceRecognizer
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from tests.browser_support import chrome_available, free_port
from tests.fixtures.chess_execution.server import FixtureServer
from tests.perception_support import STANDARD_THEME, STARTING_PIECES

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.live_chrome,
    pytest.mark.live_mouse,
    pytest.mark.real_desktop,
]


def _require_real_environment() -> None:
    if os.name != "nt":
        pytest.skip("BLOCKED: Windows interactive desktop is required")
    if not chrome_available():
        pytest.skip("BLOCKED: Chrome is not installed")
    pytest.importorskip("playwright")
    try:
        monitors = ScreenCapture().list_monitors()
    except (PerceptionError, OSError) as exc:
        pytest.skip(f"BLOCKED: screen capture unavailable: {exc}")
    if not monitors:
        pytest.skip("BLOCKED: no desktop monitors were reported")


def _settings(tmp_path: Path) -> Settings:
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "browser": {
                "debug_port": free_port(),
                "user_data_dir": tmp_path / "ChromeProfile",
                "headless": False,
                "connection_timeout_seconds": 5.0,
                "startup_timeout_seconds": 30.0,
                "shutdown_timeout_seconds": 15.0,
                "request_timeout_seconds": 2.0,
            },
            "execution": {
                "mouse_execution_mode": "enabled",
                "click_settle_ms": 700,
                "click_hold_ms": 60,
                "verification_timeout_ms": 5000,
            },
            "logging": {"level": "DEBUG"},
        }
    )


async def _wait_for_window(settings: Settings, attempts: int = 20) -> int | None:
    inspector = WindowsWindowInspector()
    for _ in range(attempts):
        state = BrowserRegistry(settings.data_dir / "browser-state.json").load()
        if state is not None and state.pid is not None:
            metrics = inspector.find_window_for_pid(state.pid)
            if metrics is not None:
                return metrics.hwnd
        await asyncio.sleep(0.2)
    return None


async def test_real_capture_detection_recognition_and_authorized_e2e4(
    tmp_path: Path,
) -> None:
    _require_real_environment()
    server = FixtureServer(host="127.0.0.1", port=0).start()
    settings = _settings(tmp_path)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    capture = ScreenCapture()
    detector = BoardDetector(STANDARD_THEME)
    recognizer = PieceRecognizer(STANDARD_THEME)
    calibrations = CalibrationManager(tmp_path / "calibration.json")
    mouse: WindowsMouseController | None = None
    original_cursor = None
    try:
        await connector.launch()
        await connector.connect()
        tab_id, page = await connector.open_page()
        await page.goto(server.base_url + "/index.html", wait_until="networkidle")
        await page.wait_for_function(
            "() => document.querySelectorAll('#board .square').length === 64"
        )
        await page.bring_to_front()
        hwnd = await _wait_for_window(settings)
        if hwnd is None:
            pytest.skip("BLOCKED: managed Chrome window was not found")
        assert activate_window(hwnd) is True
        await asyncio.sleep(0.8)

        primary = capture.list_monitors()[0]
        frame = capture.capture_monitor(primary.monitor_id)
        detection = detector.detect(frame.image, orientation="white")
        if not detection.detected:
            screenshot = tmp_path / "failed-detection.png"
            capture.save_png(frame, screenshot)
            pytest.fail(
                "real board was not detected; screenshot at "
                f"{screenshot} ({frame.width}x{frame.height})"
            )
        assert detection.bbox is not None
        assert detection.confidence >= 0.9

        geometry = BoardGeometry(*detection.bbox, orientation="white")
        visual = recognizer.recognize(frame.image, geometry)
        assert visual.piece_map == STARTING_PIECES
        assert visual.unknown_squares == []
        capture.save_png(frame, tmp_path / "phase4-capture.png")

        calibration = calibrations.create(
            detection=detection,
            monitor=primary,
            frame=frame,
            orientation="white",
            viewport=ViewportSnapshot(
                width=await page.evaluate("window.innerWidth"),
                height=await page.evaluate("window.innerHeight"),
                device_scale_factor=await page.evaluate("window.devicePixelRatio"),
            ),
            theme="standard",
        )
        calibrations.write_overlay(
            calibration,
            frame,
            tmp_path / "phase4-calibration-overlay.png",
        )

        second_frame = capture.capture_monitor(primary.monitor_id)
        second_detection = detector.detect(second_frame.image, orientation="white")
        validation = calibrations.validate(
            calibration,
            monitor=primary,
            frame=second_frame,
            detection=second_detection,
        )
        assert validation.valid is True, validation.reasons

        snapshot = await connector.inspect(tab_id)
        observation = await adapter.observe(snapshot)
        assert observation.observation_completeness is ObservationCompleteness.COMPLETE
        assert observation.analysis_ready is True
        assert observation.current_fen == chess.STARTING_FEN
        observation = observation.model_copy(
            update={"calibration_id": calibration.calibration_id}
        )

        state = BrowserRegistry(settings.data_dir / "browser-state.json").load()
        origin = f"{urlparse(page.url).scheme}://{urlparse(page.url).netloc}"
        target = ExecutionTarget(
            target_id="local-fixture",
            origin=origin,
            tab_id=tab_id,
            process_id=state.pid if state else None,
            window_handle=hwnd,
        )
        guard = ExecutionGuard(
            settings,
            EmergencyStop(settings.emergency_stop_path),
        )
        mouse = WindowsMouseController(settings.execution, guard=guard)
        original_cursor = mouse.cursor_position()
        executor = MoveExecutor(
            settings.execution,
            mouse=mouse,
            calibration_manager=calibrations,
            authorizer=ExecutionAuthorizer(settings.execution, guard),
            auditor=ExecutionAuditor(tmp_path / "execution-audit.jsonl"),
        )
        store = ExecutionStore(tmp_path / "last-execution.json")

        board = chess.Board(observation.current_fen or chess.STARTING_FEN)
        move = chess.Move.from_uci("e2e4")
        board_after = board.copy()
        san = board_after.san(move)
        board_after.push(move)
        request = ExecutionRequest(
            target=target,
            authorization=issue_local_authorization(target),
            calibration_id=calibration.calibration_id,
            board_fen=board.fen(),
            uci=move.uci(),
            san=san,
            source_square=chess.square_name(move.from_square),
            destination_square=chess.square_name(move.to_square),
            expected_fen_after=board_after.fen(),
        )

        async def observe_after() -> BoardObservation:
            current = await connector.inspect(tab_id)
            return await adapter.observe(current)

        result = await executor.execute(
            request,
            observation=observation,
            calibration_validation=validation,
            current_origin=origin,
            current_tab_id=tab_id,
            monitor=primary,
            process_id=target.process_id,
            observe_after=observe_after,
        )
        store.save(
            result,
            calibration_id=calibration.calibration_id,
            tab_id=tab_id,
            origin=origin,
        )
        assert result.status is ExecutionStatus.SUCCESS, result.detail
        assert result.delivered is True
        assert result.verified is True
        assert result.observed_fen == board_after.fen()
        assert (tmp_path / "execution-audit.jsonl").is_file()
        assert list(mouse.backend.pressed_buttons()) == []

        final_observation = await adapter.observe(await connector.inspect(tab_id))
        verification = ExecutionVerifier().verify(
            before_fen=request.board_fen,
            expected_fen_after=request.expected_fen_after or "",
            actual=final_observation,
            expected_move_uci="e2e4",
        )
        assert verification.status is ExecutionStatus.SUCCESS
        assert verification.verified is True
        assert final_observation.move_history[-1] == "e4"
    finally:
        if mouse is not None:
            mouse.release_all()
            if original_cursor is not None:
                mouse.backend.move_to(original_cursor.x, original_cursor.y)
            assert list(mouse.backend.pressed_buttons()) == []
        await connector.disconnect()
        await connector.stop()
        server.stop()


async def test_real_emergency_stop_releases_buttons(tmp_path: Path) -> None:
    _require_real_environment()
    settings = _settings(tmp_path)
    guard = ExecutionGuard(settings, EmergencyStop(settings.emergency_stop_path))
    mouse = WindowsMouseController(settings.execution, guard=guard)
    original = mouse.cursor_position()
    try:
        await mouse.button_down("left")
        assert "left" in mouse.backend.pressed_buttons()
        released = mouse.release_all()
        assert released is True
        assert list(mouse.backend.pressed_buttons()) == []
    finally:
        mouse.release_all()
        mouse.backend.move_to(original.x, original.y)


async def _run_cli(
    settings: Settings,
    *args: str,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(
        {
            "CHESS_AI_DATA_DIR": str(settings.data_dir),
            "CHESS_AI_BROWSER__DEBUG_PORT": str(settings.browser.debug_port),
            "CHESS_AI_BROWSER__USER_DATA_DIR": str(
                settings.browser.user_data_dir
            ),
            "CHESS_AI_BROWSER__HEADLESS": "false",
            "CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE": "enabled",
            "CHESS_AI_EXECUTION__CLICK_SETTLE_MS": "700",
        }
    )
    return await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "chess_ai", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=90,
    )


async def test_cli_calibrate_validate_and_execute_real_local_move(
    tmp_path: Path,
) -> None:
    _require_real_environment()
    server = FixtureServer(host="127.0.0.1", port=0).start()
    settings = _settings(tmp_path)
    connector = create_browser_connector(settings)
    adapter = LocalFixtureChessAdapter(settings.chess)
    mouse: WindowsMouseController | None = None
    original = None
    try:
        await connector.launch()
        await connector.connect()
        tab_id, page = await connector.open_page()
        await page.goto(server.base_url + "/index.html", wait_until="networkidle")
        await page.wait_for_function(
            "() => document.querySelectorAll('#board .square').length === 64"
        )
        await page.bring_to_front()
        hwnd = await _wait_for_window(settings)
        if hwnd is None:
            pytest.skip("BLOCKED: managed Chrome window was not found")
        assert activate_window(hwnd) is True
        await asyncio.sleep(0.8)

        calibrate = await _run_cli(
            settings,
            "perception",
            "calibrate",
            "--orientation",
            "white",
        )
        assert calibrate.returncode == 0, calibrate.stdout + calibrate.stderr

        validate = await _run_cli(settings, "perception", "validate")
        assert validate.returncode == 0, validate.stdout + validate.stderr

        guard = ExecutionGuard(
            settings,
            EmergencyStop(settings.emergency_stop_path),
        )
        mouse = WindowsMouseController(settings.execution, guard=guard)
        original = mouse.cursor_position()

        execution = await _run_cli(
            settings,
            "execution",
            "test",
            "--target",
            "local-fixture",
            "--uci",
            "e2e4",
        )
        assert execution.returncode == 0, execution.stdout + execution.stderr
        assert "SUCCESS" in execution.stdout

        observed = await adapter.observe(await connector.inspect(tab_id))
        assert observed.move_history[-1] == "e4"
        assert "4P3" in (observed.current_fen or "")
    finally:
        if mouse is not None:
            mouse.release_all()
            if original is not None:
                mouse.backend.move_to(original.x, original.y)
        await connector.disconnect()
        await connector.stop()
        server.stop()
