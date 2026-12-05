"""Measured browser/CDP performance on the local fixture.

CPU and memory numbers describe the Python observer process only. Chrome's own
process tree is intentionally not attributed because this project has no psutil
dependency; the report states that limitation explicitly.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import time
import tracemalloc
from pathlib import Path

import pytest

from chess_ai.bootstrap import create_browser_connector
from chess_ai.browser.observer_models import MutationEvent, MutationEventType
from tests.browser_support import (
    LocalFixtureServer,
    chrome_available,
    make_settings,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.browser,
    pytest.mark.live_chrome,
    pytest.mark.performance,
]


async def _wait_until(predicate, timeout_s: float = 5.0) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return predicate()


async def test_browser_observation_performance(tmp_path: Path) -> None:
    if not chrome_available():
        pytest.skip("Chrome not installed in this environment")
    pytest.importorskip("playwright")
    settings = make_settings(tmp_path)
    connector = create_browser_connector(settings)
    events: list[MutationEvent] = []
    observer = None
    metrics: dict[str, float | int | str] = {}
    try:
        with LocalFixtureServer() as server:
            launch_started = time.perf_counter()
            launch = await connector.launch()
            metrics["launch_ms"] = round((time.perf_counter() - launch_started) * 1000, 2)
            metrics["chrome_version"] = launch.chrome_version or "unknown"

            connect_started = time.perf_counter()
            await connector.connect()
            metrics["cdp_connect_ms"] = round((time.perf_counter() - connect_started) * 1000, 2)

            tab_id, page = await connector.open_page()
            await page.goto(
                server.base_url + "/index.html",
                wait_until="domcontentloaded",
            )

            tab_times: list[float] = []
            for _ in range(5):
                started = time.perf_counter()
                await connector.list_tabs()
                tab_times.append(time.perf_counter() - started)
            metrics["tab_enumeration_avg_ms"] = round(statistics.mean(tab_times) * 1000, 2)

            inspect_times: list[float] = []
            for _ in range(5):
                started = time.perf_counter()
                await connector.inspect(tab_id)
                inspect_times.append(time.perf_counter() - started)
            metrics["page_inspection_avg_ms"] = round(
                statistics.mean(inspect_times) * 1000, 2
            )

            observer, _, _ = await connector.create_observer(on_event=events.append)
            await observer.start()
            await asyncio.sleep(0.2)

            latencies: list[float] = []
            for index in range(5):
                text = f"latency-{index}"
                started = time.perf_counter()
                await page.evaluate(
                    "(text) => { document.getElementById('status').textContent = text; }",
                    text,
                )
                matched = await _wait_until(
                    lambda current=text: any(
                        event.new_value == current
                        and event.event_type is MutationEventType.TEXT_CHANGED
                        for event in events
                    )
                )
                assert matched
                latencies.append((time.perf_counter() - started) * 1000)
            metrics["mutation_latency_median_ms"] = round(statistics.median(latencies), 2)
            metrics["mutation_latency_p95_ms"] = round(
                sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)],
                2,
            )

            before = len(events)
            burst_started = time.perf_counter()
            await page.evaluate(
                "() => { const el = document.getElementById('status'); "
                "for (let i = 0; i < 100; i += 1) el.textContent = 'burst-' + i; }"
            )
            assert await _wait_until(lambda: len(events) - before >= 100, timeout_s=8.0)
            elapsed = time.perf_counter() - burst_started
            metrics["mutation_events"] = len(events) - before
            metrics["mutation_throughput_per_s"] = round((len(events) - before) / elapsed, 2)

            await page.evaluate(
                "() => { window.__perfTimer = setInterval("
                "() => window.nexusFixture.changeText(), 50); }"
            )
            tracemalloc.start()
            cpu_started = time.process_time()
            wall_started = time.perf_counter()
            await asyncio.sleep(1.5)
            cpu_seconds = time.process_time() - cpu_started
            wall_seconds = time.perf_counter() - wall_started
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            await page.evaluate("() => clearInterval(window.__perfTimer)")
            metrics["observer_cpu_seconds"] = round(cpu_seconds, 3)
            metrics["observer_cpu_percent_one_core"] = round(
                (cpu_seconds / max(wall_seconds, 0.001)) * 100, 2
            )
            metrics["python_heap_current_kb"] = round(current / 1024, 2)
            metrics["python_heap_peak_kb"] = round(peak / 1024, 2)
            metrics["observer_emitted"] = observer.stats.emitted
            metrics["observer_dropped"] = observer.stats.dropped
            metrics["observer_duplicates"] = observer.stats.duplicates

            assert metrics["cdp_connect_ms"] < 5000
            assert metrics["tab_enumeration_avg_ms"] < 2000
            assert metrics["page_inspection_avg_ms"] < 2000
            assert metrics["mutation_latency_p95_ms"] < 2000
            assert metrics["mutation_throughput_per_s"] > 20
            assert metrics["observer_dropped"] == 0

            print("\nPERFORMANCE_METRICS=" + json.dumps(metrics, sort_keys=True))

            await observer.stop()
            await connector.disconnect()
            await connector.stop()
    finally:
        if observer is not None and observer.running:
            await observer.stop()
        await connector.stop()
