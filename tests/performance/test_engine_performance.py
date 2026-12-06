"""Measured Stockfish startup, analysis, reuse, CPU, and memory."""

from __future__ import annotations

import ctypes
import json
import time
import tracemalloc
from ctypes import wintypes
from statistics import mean

import pytest

from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_history import parse_pgn
from chess_ai.core.config import EngineSettings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.engine.engine_manager import EngineManager
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.errors import StockfishNotFoundError

pytestmark = [
    pytest.mark.integration,
    pytest.mark.engine,
    pytest.mark.live_engine,
    pytest.mark.performance,
]

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
TACTICAL = "2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1"
PGN = """[Event "Performance"]
[Site "Local"]
[Date "2026.12.06"]
[Round "1"]
[White "A"]
[Black "B"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 1-0
"""


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _process_metrics(pid: int | None) -> tuple[float | None, float | None]:
    if pid is None:
        return None, None
    process = ctypes.windll.kernel32.OpenProcess(0x0400 | 0x0010, False, int(pid))
    if not process:
        return None, None
    try:
        counters = _ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(_ProcessMemoryCounters)
        working_set = None
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            process, ctypes.byref(counters), counters.cb
        ):
            working_set = counters.WorkingSetSize / (1024 * 1024)
        creation = wintypes.FILETIME()
        exited = wintypes.FILETIME()
        kernel = wintypes.FILETIME()
        user = wintypes.FILETIME()
        cpu = None
        if ctypes.windll.kernel32.GetProcessTimes(
            process,
            ctypes.byref(creation),
            ctypes.byref(exited),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            kernel_ticks = (kernel.dwHighDateTime << 32) | kernel.dwLowDateTime
            user_ticks = (user.dwHighDateTime << 32) | user.dwLowDateTime
            cpu = (kernel_ticks + user_ticks) / 10_000_000
        return cpu, working_set
    finally:
        ctypes.windll.kernel32.CloseHandle(process)


async def test_engine_performance_and_reuse(tmp_path) -> None:
    settings = EngineSettings(threads=2, hash_mb=128, multipv=3)
    try:
        EngineLocator(settings).discover()
    except StockfishNotFoundError:
        pytest.skip("verified Stockfish binary not available")

    manager = EngineManager(settings)
    analysis = AnalysisManager(settings, manager=manager)
    fen_manager = FenManager()
    metrics: dict[str, object] = {}
    try:
        tracemalloc.start()
        startup_started = time.perf_counter()
        info = await manager.start()
        metrics["startup_and_handshake_ms"] = round(
            (time.perf_counter() - startup_started) * 1000, 2
        )
        assert manager.pid is not None
        engine_cpu_before, engine_rss_before = _process_metrics(manager.pid)

        started = time.perf_counter()
        for _ in range(500):
            fen_manager.validate(START)
        metrics["fen_validation_avg_ms"] = round(
            (time.perf_counter() - started) * 1000 / 500, 4
        )

        started = time.perf_counter()
        for _ in range(100):
            parse_pgn(PGN)
        metrics["pgn_parse_avg_ms"] = round(
            (time.perf_counter() - started) * 1000 / 100, 4
        )

        first_started = time.perf_counter()
        first = await analysis.analyze_fen(
            START,
            limit=SearchLimit(time_s=0.5, depth=14),
            multipv=3,
        )
        metrics["first_analysis_total_ms"] = round(
            (time.perf_counter() - first_started) * 1000, 2
        )
        pid_after_first = manager.pid

        reuse_times = []
        for _ in range(3):
            started = time.perf_counter()
            await analysis.analyze_fen(
                START,
                limit=SearchLimit(time_s=0.3, depth=12),
                multipv=1,
            )
            reuse_times.append((time.perf_counter() - started) * 1000)
        metrics["reused_analysis_avg_ms"] = round(mean(reuse_times), 2)
        metrics["engine_reused"] = manager.pid == pid_after_first == info.pid

        tactical_started = time.perf_counter()
        tactical = await analysis.analyze_fen(
            TACTICAL,
            limit=SearchLimit(time_s=0.8, depth=16),
            multipv=2,
        )
        metrics["tactical_analysis_total_ms"] = round(
            (time.perf_counter() - tactical_started) * 1000, 2
        )
        assert tactical.result.mate_in_white is not None

        engine_cpu_after, engine_rss_after = _process_metrics(manager.pid)
        if engine_cpu_before is not None and engine_cpu_after is not None:
            metrics["engine_cpu_seconds"] = round(engine_cpu_after - engine_cpu_before, 3)
        if engine_rss_after is not None:
            metrics["engine_rss_mb"] = round(engine_rss_after, 1)
        current, peak = tracemalloc.get_traced_memory()
        metrics["python_heap_current_kb"] = round(current / 1024, 1)
        metrics["python_heap_peak_kb"] = round(peak / 1024, 1)
        tracemalloc.stop()

        metrics["engine_name"] = info.name
        metrics["threads"] = info.threads
        metrics["hash_mb"] = info.hash_mb
        metrics["multipv"] = len(first.result.multipv_lines)
        metrics["first_best_move"] = first.result.best_move_san
        metrics["first_eval"] = first.result.evaluation
        metrics["tactical_best_move"] = tactical.result.best_move_san
        print("\nENGINE_PERFORMANCE_METRICS=" + json.dumps(metrics, sort_keys=True))

        assert metrics["startup_and_handshake_ms"] < 15000
        assert metrics["first_analysis_total_ms"] < 10000
        assert metrics["engine_reused"] is True
        assert metrics["multipv"] == 3
    finally:
        await analysis.close()
