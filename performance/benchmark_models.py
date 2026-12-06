"""Phase 6 performance benchmark models and statistics."""

from __future__ import annotations

from datetime import UTC, datetime
from statistics import mean, median, pstdev

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SystemInfo(_Model):
    os: str
    python: str
    machine: str
    cpu_count: int
    cpu_name: str = ""
    ram_mb: int = 0
    monitors: tuple[dict[str, object], ...] = ()
    chrome: str = "unknown"
    stockfish: str = "unknown"
    git_commit: str = "unknown"
    captured_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BenchmarkSample(_Model):
    name: str
    duration_ms: float
    ok: bool = True
    detail: str = ""


class BenchmarkSummary(_Model):
    name: str
    count: int
    minimum_ms: float
    maximum_ms: float
    mean_ms: float
    median_ms: float
    p90_ms: float
    p95_ms: float
    p99_ms: float
    stddev_ms: float

    @classmethod
    def from_samples(cls, name: str, samples: list[float]) -> BenchmarkSummary:
        ordered = sorted(samples)
        if not ordered:
            return cls(
                name=name,
                count=0,
                minimum_ms=0.0,
                maximum_ms=0.0,
                mean_ms=0.0,
                median_ms=0.0,
                p90_ms=0.0,
                p95_ms=0.0,
                p99_ms=0.0,
                stddev_ms=0.0,
            )
        return cls(
            name=name,
            count=len(ordered),
            minimum_ms=round(ordered[0], 3),
            maximum_ms=round(ordered[-1], 3),
            mean_ms=round(mean(ordered), 3),
            median_ms=round(median(ordered), 3),
            p90_ms=round(_percentile(ordered, 0.90), 3),
            p95_ms=round(_percentile(ordered, 0.95), 3),
            p99_ms=round(_percentile(ordered, 0.99), 3),
            stddev_ms=round(pstdev(ordered), 3) if len(ordered) > 1 else 0.0,
        )


class BenchmarkResult(_Model):
    name: str
    system: SystemInfo
    configuration: dict[str, object] = Field(default_factory=dict)
    summaries: dict[str, BenchmarkSummary] = Field(default_factory=dict)
    samples: tuple[BenchmarkSample, ...] = ()
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    notes: tuple[str, ...] = ()
    output_path: str | None = None


def _percentile(ordered: list[float], fraction: float) -> float:
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * fraction)))
    return ordered[index]
