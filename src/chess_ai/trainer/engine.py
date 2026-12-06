"""Stockfish-backed bot worker for the local browser training app."""

from __future__ import annotations

import asyncio
import contextlib
import os
import threading
from dataclasses import dataclass

from chess_ai.core.config import EngineSettings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.engine.engine_models import SearchLimit
from chess_ai.errors import ChessAIError


@dataclass(frozen=True, slots=True)
class BotMove:
    uci: str
    san: str
    evaluation: str
    depth: int | None
    elapsed_seconds: float


def strong_engine_settings(
    settings: EngineSettings,
    *,
    time_s: float = 3.0,
    depth: int = 24,
    skill_level: int = 20,
) -> EngineSettings:
    """Return a maximum-strength local Stockfish configuration."""

    data = settings.model_dump()
    data.update(
        {
            "threads": max(2, min(8, (os.cpu_count() or 4) - 1)),
            "hash_mb": 512,
            "skill_level": skill_level,
            "analysis_time_limit_seconds": time_s,
            "analysis_depth": depth,
            "multipv": 1,
            "show_wdl": True,
        }
    )
    return EngineSettings.model_validate(data)


class StockfishBot:
    """Persistent Stockfish in a dedicated asyncio loop thread."""

    def __init__(
        self,
        settings: EngineSettings,
        *,
        time_s: float = 3.0,
        depth: int = 24,
    ) -> None:
        self._settings = strong_engine_settings(
            settings,
            time_s=time_s,
            depth=depth,
        )
        self._time_s = time_s
        self._depth = depth
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="nexus-trainer-stockfish",
            daemon=True,
        )
        self._analysis: AnalysisManager | None = None
        self._error: Exception | None = None
        try:
            EngineLocator(self._settings).discover()
            self._available = True
        except Exception:
            self._available = False
        self._thread.start()
        self._ready.wait(20)

    @property
    def available(self) -> bool:
        return self._available

    @property
    def label(self) -> str:
        return "Stockfish 19 - SUPER STRONG"

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._analysis = AnalysisManager(self._settings)
            self._ready.set()
            self._loop.run_forever()
        except Exception as exc:  # pragma: no cover - engine/environment dependent
            self._error = exc
            self._ready.set()
        finally:
            with contextlib.suppress(Exception):
                self._loop.close()

    def choose_move(self, fen: str) -> BotMove:
        if self._error is not None:
            raise ChessAIError(f"Stockfish worker failed: {self._error}") from self._error
        analysis = self._analysis
        if analysis is None:
            raise ChessAIError("Stockfish worker is not ready")
        future = asyncio.run_coroutine_threadsafe(
            analysis.analyze_fen(
                fen,
                limit=SearchLimit(time_s=self._time_s, depth=self._depth),
                multipv=1,
            ),
            self._loop,
        )
        bundle = future.result(timeout=self._time_s + 25)
        result = bundle.result
        if not result.best_move_uci:
            raise ChessAIError("Stockfish returned no move")
        return BotMove(
            uci=result.best_move_uci,
            san=result.best_move_san or result.best_move_uci,
            evaluation=result.evaluation,
            depth=result.depth,
            elapsed_seconds=result.elapsed_seconds,
        )

    def close(self) -> None:
        if self._loop.is_running() and self._analysis is not None:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self._analysis.close(),
                    self._loop,
                )
                future.result(timeout=10)
            except Exception:
                pass
        if self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=10)
