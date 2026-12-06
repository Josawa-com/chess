"""Benchmark serialization and Rich/JSON/CSV reporting."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import cast

from rich.console import Console
from rich.table import Table

from performance.benchmark_models import BenchmarkResult

console = Console(width=160)


def save_json(result: BenchmarkResult, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return path


def save_csv(result: BenchmarkResult, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "name": summary.name,
            "count": summary.count,
            "min_ms": summary.minimum_ms,
            "mean_ms": summary.mean_ms,
            "median_ms": summary.median_ms,
            "p90_ms": summary.p90_ms,
            "p95_ms": summary.p95_ms,
            "p99_ms": summary.p99_ms,
            "max_ms": summary.maximum_ms,
            "stddev_ms": summary.stddev_ms,
        }
        for summary in result.summaries.values()
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["name"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def print_report(result: BenchmarkResult) -> None:
    console.print(
        f"[bold]NEXUS CHESS AI benchmark[/bold] {result.name} "
        f"({result.system.os}, Python {result.system.python})"
    )
    console.print(
        f"CPU: {result.system.cpu_name} | cores: {result.system.cpu_count} | "
        f"RAM: {result.system.ram_mb} MB"
    )
    console.print(f"Chrome: {result.system.chrome}")
    console.print(f"Stockfish: {result.system.stockfish}")
    table = Table(title="Benchmark summary (ms)")
    table.add_column("Metric", style="bold")
    for column in (
        "N",
        "Min",
        "Mean",
        "Median",
        "p90",
        "p95",
        "p99",
        "Max",
        "StdDev",
    ):
        table.add_column(column, justify="right")
    for summary in sorted(result.summaries.values(), key=lambda item: item.name):
        table.add_row(
            summary.name,
            str(summary.count),
            f"{summary.minimum_ms:.1f}",
            f"{summary.mean_ms:.1f}",
            f"{summary.median_ms:.1f}",
            f"{summary.p90_ms:.1f}",
            f"{summary.p95_ms:.1f}",
            f"{summary.p99_ms:.1f}",
            f"{summary.maximum_ms:.1f}",
            f"{summary.stddev_ms:.1f}",
        )
    console.print(table)
    for note in result.notes:
        console.print(f"[dim]{note}[/dim]")


def result_payload(result: BenchmarkResult) -> dict[str, object]:
    return cast(dict[str, object], json.loads(result.model_dump_json()))
