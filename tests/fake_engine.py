"""Deterministic fake UCI engine used by unit tests."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess
import chess.engine

from chess_ai.engine.engine_models import EngineInstallation


@dataclass
class FakeOption:
    type: str
    default: Any
    min: int | None = None
    max: int | None = None
    var: tuple[str, ...] = ()


_NEXT_PID = 4200


class FakeTransport:
    def __init__(self) -> None:
        global _NEXT_PID
        _NEXT_PID += 1
        self._pid = _NEXT_PID
        self._returncode: int | None = None

    def get_pid(self) -> int:
        return self._pid

    def get_returncode(self) -> int | None:
        return self._returncode

    def terminate(self) -> None:
        self._returncode = -9

    def kill(self) -> None:
        self._returncode = -9


class FakeEngine:
    def __init__(self, *, mode: str = "normal", multipv: int = 3) -> None:
        self.mode = mode
        self.id = {"name": "Fakefish 1", "author": "NEXUS tests"}
        self.options = {
            "Threads": FakeOption("spin", 1, 1, 16),
            "Hash": FakeOption("spin", 16, 1, 2048),
            "MultiPV": FakeOption("spin", 1, 1, 8),
            "UCI_ShowWDL": FakeOption("check", False),
            "Skill Level": FakeOption("spin", 20, 0, 20),
        }
        self.configured: dict[str, Any] = {}
        self._max_multipv = multipv
        self.stopped = False
        self.sent_lines: list[str] = []
        self.transport: FakeTransport | None = None
        self.ping_count = 0

    async def ping(self) -> None:
        self.ping_count += 1
        if self.mode == "crash_ping":
            raise chess.engine.EngineError("simulated crash")
        await asyncio.sleep(0)

    async def configure(self, options: dict[str, Any]) -> None:
        self.configured.update(options)

    async def analyse(
        self,
        board: chess.Board,
        limit: chess.engine.Limit,
        *,
        multipv: int = 1,
    ) -> list[dict[str, Any]]:
        del limit
        if self.mode == "timeout":
            await asyncio.sleep(30)
        if self.mode == "crash_analysis":
            raise chess.engine.EngineError("simulated analysis crash")
        lines: list[dict[str, Any]] = []
        legal = list(board.legal_moves)
        for index in range(multipv):
            score = (
                chess.engine.PovScore(chess.engine.Mate(2), board.turn)
                if self.mode == "mate"
                else chess.engine.PovScore(
                    chess.engine.Cp(35 - index * 5),
                    board.turn,
                )
            )
            pv = legal[: min(5, len(legal))]
            lines.append(
                {
                    "multipv": index + 1,
                    "score": score,
                    "depth": 12 + index,
                    "seldepth": 20 + index,
                    "nodes": 1000 + index,
                    "nps": 5000 + index,
                    "time": 0.1,
                    "pv": pv,
                }
            )
        return lines

    async def quit(self) -> None:
        if self.transport is not None:
            self.transport._returncode = 0

    def send_line(self, line: str) -> None:
        self.sent_lines.append(line)
        self.stopped = True


class FakeLocator:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path("C:/fake/stockfish.exe")

    def discover(self) -> EngineInstallation:
        return EngineInstallation(
            path=self.path,
            source="fake",
            sha256="0" * 64,
            pe_header=True,
            verified_checksum=True,
        )


class FakePopen:
    def __init__(self, *, mode: str = "normal") -> None:
        self.mode = mode
        self.engines: list[FakeEngine] = []

    async def __call__(self, path: str) -> tuple[FakeTransport, FakeEngine]:
        del path
        transport = FakeTransport()
        engine = FakeEngine(mode=self.mode)
        engine.transport = transport
        self.engines.append(engine)
        return transport, engine
