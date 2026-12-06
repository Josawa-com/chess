"""Phase 6 benchmark runner for component and real local-fixture pipelines."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import time
from datetime import UTC, datetime
from typing import Any

import chess
import numpy as np

from chess_ai.bootstrap import create_browser_connector
from chess_ai.browser.browser_registry import BrowserRegistry
from chess_ai.chess.board_observation import BoardObservation
from chess_ai.chess.browser_position_adapter import LocalFixtureChessAdapter
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.move_validator import parse_uci
from chess_ai.chess.observation_reconciler import reconcile
from chess_ai.core.config import Settings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.errors import ExecutionDeniedError
from chess_ai.execution.authorization import (
    ExecutionAuditor,
    ExecutionAuthorizer,
    issue_local_authorization,
)
from chess_ai.execution.coordinate_mapper import ScreenCoordinateMapper
from chess_ai.execution.execution_models import ExecutionRequest
from chess_ai.execution.mouse_controller import WindowsMouseController
from chess_ai.execution.mouse_diagnostics import (
    WindowsWindowInspector,
    activate_window,
)
from chess_ai.execution.mouse_models import ExecutionTarget, MousePoint
from chess_ai.execution.move_executor import MoveExecutor
from chess_ai.game.position_change_detector import snapshot_from_observation
from chess_ai.perception.board_detector import BoardDetector
from chess_ai.perception.board_geometry import BoardGeometry
from chess_ai.perception.calibration_models import Calibration
from chess_ai.perception.perception_manager import PerceptionManager
from chess_ai.perception.piece_recognition import PieceRecognizer
from chess_ai.perception.screen_capture import ScreenCapture
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard
from performance.benchmark_models import BenchmarkResult, BenchmarkSample, BenchmarkSummary
from performance.system_info import collect_system_info

START_FEN = chess.STARTING_FEN


class BenchmarkRunner:
    def __init__(
        self,
        settings: Settings,
        *,
        cycles: int = 100,
        execute: bool = False,
        fixture_url: str | None = None,
        live: bool = True,
    ) -> None:
        self._settings = settings
        self._cycles = max(1, cycles)
        self._execute = execute
        self._fixture_url = fixture_url or settings.game.fixture_url
        self._live = live
        self._samples: list[BenchmarkSample] = []
        self._notes: list[str] = []

    async def run(self) -> BenchmarkResult:
        started = datetime.now(UTC)
        system = collect_system_info(self._settings)
        synthetic = self._synthetic_benchmarks()
        summaries: dict[str, BenchmarkSummary] = {}
        for name, values in synthetic.items():
            summaries[name] = BenchmarkSummary.from_samples(name, values)
        if self._live:
            try:
                live_samples = await self._live_benchmark()
                self._samples.extend(live_samples)
                grouped: dict[str, list[float]] = {}
                for sample in live_samples:
                    if sample.ok:
                        grouped.setdefault(sample.name, []).append(sample.duration_ms)
                for name, values in grouped.items():
                    summaries[name] = BenchmarkSummary.from_samples(name, values)
            except Exception as exc:
                self._notes.append(f"live benchmark BLOCKED/FAILED: {exc}")
        return BenchmarkResult(
            name=f"phase6-{self._cycles}-cycles",
            system=system,
            configuration={
                "cycles": self._cycles,
                "execute": self._execute,
                "analysis_time_s": self._settings.game.analysis_time_s,
                "multipv": self._settings.game.multipv,
                "stockfish_threads": self._settings.engine.threads,
                "stockfish_hash_mb": self._settings.engine.hash_mb,
                "execution_mode": self._settings.execution.mouse_execution_mode,
            },
            summaries=summaries,
            samples=tuple(self._samples),
            started_at=started,
            finished_at=datetime.now(UTC),
            notes=tuple(self._notes),
        )

    def _synthetic_benchmarks(self) -> dict[str, list[float]]:
        image = _synthetic_board_image()
        detector = BoardDetector()
        recognizer = PieceRecognizer()
        geometry = BoardGeometry(40, 30, 400, 400)
        fen_manager = FenManager(self._settings.chess)
        board = chess.Board()
        results: dict[str, list[float]] = {
            "synthetic_board_detection": [],
            "synthetic_piece_recognition": [],
            "synthetic_fen_validation": [],
            "synthetic_reconciliation": [],
            "synthetic_move_validation": [],
            "synthetic_coordinate_mapping": [],
        }
        for _ in range(self._cycles):
            started = time.perf_counter()
            detector.detect(image)
            results["synthetic_board_detection"].append(
                (time.perf_counter() - started) * 1000
            )
            started = time.perf_counter()
            recognizer.recognize(image, geometry)
            results["synthetic_piece_recognition"].append(
                (time.perf_counter() - started) * 1000
            )
            started = time.perf_counter()
            fen_manager.validate(board.fen())
            results["synthetic_fen_validation"].append(
                (time.perf_counter() - started) * 1000
            )
            started = time.perf_counter()
            reconcile(
                board=board,
                observed_pieces={},
                observed_side="white",
                observed_fen=board.fen(),
            )
            results["synthetic_reconciliation"].append(
                (time.perf_counter() - started) * 1000
            )
            started = time.perf_counter()
            parse_uci(board, "e2e4")
            results["synthetic_move_validation"].append(
                (time.perf_counter() - started) * 1000
            )
            started = time.perf_counter()
            ScreenCoordinateMapper(
                self._calibration_stub()
            ).square_center("e2")
            results["synthetic_coordinate_mapping"].append(
                (time.perf_counter() - started) * 1000
            )
        return results

    def _calibration_stub(self) -> Calibration:
        from chess_ai.perception.calibration_models import Calibration

        return Calibration(
            calibration_id="cal_benchmark",
            bbox=(40, 30, 400, 400),
            corners=((40, 30), (440, 30), (440, 430), (40, 430)),
            square_width=50.0,
            square_height=50.0,
            orientation="white",
            screenshot_width=1920,
            screenshot_height=1080,
        )

    async def _live_benchmark(self) -> list[BenchmarkSample]:
        if self._execute and self._settings.execution.mouse_execution_mode != "enabled":
            raise ExecutionDeniedError(
                "live execute benchmark requires mouse_execution_mode=enabled"
            )
        connector = create_browser_connector(self._settings)
        adapter = LocalFixtureChessAdapter(self._settings.chess)
        perception = PerceptionManager(
            self._settings.perception,
            self._settings.chess,
            data_dir=self._settings.data_dir,
        )
        analysis = AnalysisManager(self._settings.engine)
        guard = ExecutionGuard(
            self._settings,
            EmergencyStop(self._settings.emergency_stop_path),
        )
        mouse = WindowsMouseController(self._settings.execution, guard=guard)
        execution_settings = self._settings.execution.model_copy(
            update={
                "max_actions_per_minute": 600,
                "click_settle_ms": max(400, self._settings.execution.click_settle_ms),
                "click_move_delay_ms": max(
                    80, self._settings.execution.click_move_delay_ms
                ),
                "click_hold_ms": max(80, self._settings.execution.click_hold_ms),
                "verification_timeout_ms": 700,
            }
        )
        executor = MoveExecutor(
            execution_settings,
            mouse=mouse,
            calibration_manager=perception.calibration,
            authorizer=ExecutionAuthorizer(execution_settings, guard),
            auditor=ExecutionAuditor(
                self._settings.data_dir / "benchmark-execution-audit.jsonl"
            ),
        )
        captured = ScreenCapture()
        original = None
        samples: list[BenchmarkSample] = []
        try:
            await connector.launch()
            await connector.connect()
            tab_id, page = await connector.open_page()
            await page.goto(self._fixture_url, wait_until="domcontentloaded")
            await page.wait_for_function(
                "() => document.querySelectorAll('#board .square').length === 64"
            )
            await page.bring_to_front()
            registry = BrowserRegistry(
                self._settings.data_dir / "browser-state.json"
            ).load()
            window = (
                WindowsWindowInspector().find_window_for_pid(registry.pid)
                if registry is not None and registry.pid is not None
                else None
            )
            if window is not None:
                _set_topmost(window.hwnd, True)
                activate_window(window.hwnd)
            await asyncio.sleep(0.5)
            frame, monitor = perception.snapshot()
            detection = perception.detect(frame, monitor)
            if not detection.detected:
                raise RuntimeError("benchmark board was not detected")
            calibration = perception.calibration.create(
                detection=detection,
                monitor=monitor,
                frame=frame,
                orientation="white",
                theme=perception.theme.name,
            )
            original = mouse.cursor_position()
            retries = 0
            for index in range(self._cycles):
                batch: list[BenchmarkSample] = []
                for _attempt in range(2):
                    batch = await self._live_cycle(
                        page=page,
                        connector=connector,
                        window_handle=window.hwnd if window is not None else None,
                        tab_id=tab_id,
                        origin=f"http://{registry_endpoint(page)}",
                        adapter=adapter,
                        perception=perception,
                        analysis=analysis,
                        executor=executor,
                        mouse=mouse,
                        monitor=monitor,
                        calibration=calibration,
                        index=index,
                    )
                    execution = next(
                        (item for item in batch if item.name == "live_execution"),
                        None,
                    )
                    if execution is None or execution.ok:
                        break
                    retries += 1
                    await page.bring_to_front()
                    if window is not None:
                        activate_window(window.hwnd)
                    await asyncio.sleep(0.25)
                samples.extend(batch)
            if retries:
                self._notes.append(
                    f"{retries} interrupted benchmark execution attempts were "
                    "reset and retried; no uncertain click was repeated"
                )
            return samples
        finally:
            if window is not None:
                with contextlib.suppress(Exception):
                    _set_topmost(window.hwnd, False)
            mouse.release_all()
            if original is not None:
                with_suppress_move(mouse, original)
            await analysis.close()
            captured.close()
            await connector.disconnect()
            await connector.stop()

    async def _live_cycle(
        self,
        *,
        page: Any,
        connector: Any,
        window_handle: int | None,
        tab_id: str,
        origin: str,
        adapter: LocalFixtureChessAdapter,
        perception: PerceptionManager,
        analysis: AnalysisManager,
        executor: MoveExecutor,
        mouse: WindowsMouseController,
        monitor: Any,
        calibration: Calibration,
        index: int,
    ) -> list[BenchmarkSample]:
        samples: list[BenchmarkSample] = []
        await page.evaluate(
            """([fen, orientation]) => window.nexusReset(fen, orientation)""",
            [START_FEN, "white"],
        )
        await asyncio.sleep(0.03)
        started = time.perf_counter()
        observation_times: list[float] = []
        stable_observation = None
        for _ in range(2):
            stage = time.perf_counter()
            candidate = await adapter.observe(await connector.inspect(tab_id))
            observation_times.append((time.perf_counter() - stage) * 1000)
            stable_observation = candidate
            if candidate.current_fen is not None:
                snapshot_from_observation(candidate)
            await asyncio.sleep(0.03)
        if stable_observation is None or stable_observation.current_fen is None:
            raise RuntimeError("benchmark observation has no FEN")
        samples.append(
            BenchmarkSample(
                name="live_observation",
                duration_ms=round(sum(observation_times), 3),
            )
        )
        board = FenManager(self._settings.chess).parse(
            stable_observation.current_fen
        )
        stage = time.perf_counter()
        reconciliation = reconcile(
            board=board,
            observed_pieces=stable_observation.piece_positions,
            observed_side=stable_observation.side_to_move,
            observed_fen=stable_observation.current_fen,
            completeness=stable_observation.observation_completeness,
        )
        samples.append(
            BenchmarkSample(
                name="live_reconciliation",
                duration_ms=(time.perf_counter() - stage) * 1000,
                ok=reconciliation.verified,
            )
        )
        stage = time.perf_counter()
        bundle = await analysis.analyze_board(
            board,
            limit=SearchLimit(time_s=self._settings.game.analysis_time_s),
            multipv=self._settings.game.multipv,
        )
        samples.append(
            BenchmarkSample(
                name="live_analysis",
                duration_ms=(time.perf_counter() - stage) * 1000,
            )
        )
        if not bundle.result.best_move_uci:
            raise RuntimeError("benchmark analysis returned no move")
        stage = time.perf_counter()
        move = parse_uci(board, bundle.result.best_move_uci)
        mapper = ScreenCoordinateMapper(calibration)
        source = mapper.square_center(
            chess.square_name(move.from_square), monitor=monitor
        )
        target = mapper.square_center(
            chess.square_name(move.to_square), monitor=monitor
        )
        samples.append(
            BenchmarkSample(
                name="live_validation_mapping",
                duration_ms=(time.perf_counter() - stage) * 1000,
                ok=source.valid and target.valid,
            )
        )
        if self._execute:
            stage = time.perf_counter()
            validation = None
            detection = None
            frame = None
            monitor_now = monitor
            for _attempt in range(3):
                if window_handle is not None:
                    from chess_ai.execution.mouse_diagnostics import activate_window

                    activate_window(window_handle)
                    await asyncio.sleep(0.1)
                frame, monitor_now = perception.snapshot()
                detection = perception.detect(frame, monitor_now)
                validation = perception.calibration.validate(
                    calibration,
                    monitor=monitor_now,
                    frame=frame,
                    detection=detection,
                )
                if validation.valid and detection.detected:
                    break
            validation_reasons = (
                validation.reasons if validation is not None else ("none",)
            )
            detected_now = detection.detected if detection is not None else False
            if (
                validation is None
                or not validation.valid
                or detection is None
                or not source.valid
                or not target.valid
            ):
                samples.append(
                    BenchmarkSample(
                        name="live_execution",
                        duration_ms=(time.perf_counter() - stage) * 1000,
                        ok=False,
                        detail=(
                            "pre-execution validation failed: "
                            + ",".join(validation_reasons)
                            + f" detected={detected_now}"
                            + f" source={source.valid} target={target.valid}"
                        ),
                    )
                )
                return samples
            expected = board.copy()
            expected.push(move)
            target_obj = ExecutionTarget(
                target_id="local-fixture",
                origin=origin,
                tab_id=tab_id,
                process_id=None,
                window_handle=None,
            )
            request = ExecutionRequest(
                target=target_obj,
                authorization=issue_local_authorization(target_obj),
                calibration_id=calibration.calibration_id,
                board_fen=board.fen(),
                uci=move.uci(),
                san=bundle.result.best_move_san,
                source_square=chess.square_name(move.from_square),
                destination_square=chess.square_name(move.to_square),
                promotion=(
                    chess.piece_symbol(move.promotion)
                    if move.promotion is not None
                    else None
                ),
                expected_fen_after=expected.fen(),
            )
            calibrated = stable_observation.model_copy(
                update={"calibration_id": calibration.calibration_id}
            )

            async def observe_after() -> BoardObservation:
                return await adapter.observe(await connector.inspect(tab_id))

            result = await executor.execute(
                request,
                observation=calibrated,
                calibration_validation=validation,
                current_origin=origin,
                current_tab_id=tab_id,
                monitor=monitor_now,
                observe_after=observe_after,
            )
            samples.append(
                BenchmarkSample(
                    name="live_execution",
                    duration_ms=(time.perf_counter() - stage) * 1000,
                    ok=result.status.value == "SUCCESS" and result.verified,
                    detail=f"{move.uci()} {result.detail}",
                )
            )
            stage = time.perf_counter()
            after = await adapter.observe(await connector.inspect(tab_id))
            verified = (
                after.current_fen == expected.fen()
                and result.status.value == "SUCCESS"
                and result.verified
            )
            samples.append(
                BenchmarkSample(
                    name="live_verification",
                    duration_ms=(time.perf_counter() - stage) * 1000,
                    ok=verified,
                )
            )
        samples.append(
            BenchmarkSample(
                name="live_total_cycle",
                duration_ms=(time.perf_counter() - started) * 1000,
                ok=all(item.ok for item in samples if item.name != "live_total_cycle"),
            )
        )
        return samples


def registry_endpoint(page: Any) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(str(page.url))
    return f"{parsed.hostname}:{parsed.port}"


def with_suppress_move(mouse: WindowsMouseController, point: MousePoint) -> None:
    with contextlib.suppress(Exception):
        mouse.backend.move_to(point.x, point.y)



def _set_topmost(hwnd: int, enabled: bool) -> None:
    HWND_TOPMOST = ctypes.c_void_p(-1)
    HWND_NOTOPMOST = ctypes.c_void_p(-2)
    flags = 0x0001 | 0x0002
    ctypes.windll.user32.SetWindowPos(
        hwnd,
        HWND_TOPMOST if enabled else HWND_NOTOPMOST,
        0,
        0,
        0,
        0,
        flags,
    )


def _synthetic_board_image() -> np.ndarray:
    image = np.full((700, 800, 3), 245, dtype=np.uint8)
    for rank in range(8):
        for file_index in range(8):
            left = 40 + file_index * 50
            top = 30 + rank * 50
            rgb = (240, 217, 181) if (file_index + rank) % 2 == 0 else (181, 136, 99)
            image[top : top + 50, left : left + 50] = rgb[::-1]
    return image
