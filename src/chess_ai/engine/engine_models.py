"""Engine process, option, and health models."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EngineState(StrEnum):
    STOPPED = "stopped"
    STARTING = "starting"
    READY = "ready"
    ANALYZING = "analyzing"
    STOPPING = "stopping"
    ERROR = "error"


class EngineInstallation(_Model):
    """A discovered Stockfish executable before it is executed."""

    path: Path
    source: str
    sha256: str
    pe_header: bool
    verified_checksum: bool = False


class EngineOptionSpec(_Model):
    name: str
    type: str
    default: Any = None
    min: int | None = None
    max: int | None = None
    var: tuple[str, ...] = ()


class EngineInfo(_Model):
    name: str
    author: str
    path: Path
    source: str
    sha256: str
    pid: int | None
    options: tuple[EngineOptionSpec, ...]
    threads: int
    hash_mb: int
    multipv: int
    show_wdl: bool
    skill_level: int | None
    warnings: tuple[str, ...] = ()


class SearchLimit(_Model):
    time_s: float | None = Field(default=2.0, gt=0, le=300)
    depth: int | None = Field(default=None, ge=1, le=100)
    nodes: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _has_limit(self) -> SearchLimit:
        if self.time_s is None and self.depth is None and self.nodes is None:
            raise ValueError("at least one search limit is required")
        return self


class EngineHealth(_Model):
    state: EngineState
    ready: bool
    pid: int | None = None
    name: str | None = None
    author: str | None = None
    path: Path | None = None
    options_count: int = 0
    threads: int | None = None
    hash_mb: int | None = None
    multipv: int | None = None
    show_wdl: bool | None = None
    warnings: tuple[str, ...] = ()
    detail: str = ""


class OptionApplication(_Model):
    applied: dict[str, Any] = Field(default_factory=dict)
    warnings: tuple[str, ...] = ()
