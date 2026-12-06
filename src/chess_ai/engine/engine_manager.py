"""Persistent asynchronous Stockfish UCI process management."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, cast

import chess
import chess.engine

from chess_ai.core.config import EngineSettings
from chess_ai.core.logging import get_logger
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.engine.engine_models import (
    EngineHealth,
    EngineInfo,
    EngineInstallation,
    EngineState,
    SearchLimit,
)
from chess_ai.engine.engine_options import apply_engine_options, read_option_specs
from chess_ai.errors import (
    EngineCrashError,
    EngineNotReadyError,
    EngineStartupError,
    EngineTimeoutError,
)

log = get_logger("engine.manager")

# Stockfish emits benign `info string Using N threads` lines while applying
# options. python-chess logs those as warnings even though they are valid UCI
# output. Real protocol failures still raise EngineError/EngineTerminatedError.
logging.getLogger("chess.engine").setLevel(logging.ERROR)

PopenEngine = Callable[[str], Awaitable[tuple[Any, Any]]]


class EngineManager:
    """One persistent engine process per manager.

    All lifecycle and analysis transitions are serialized. The engine is never
    started for every analysis; callers reuse the same manager.
    """

    def __init__(
        self,
        settings: EngineSettings,
        *,
        locator: EngineLocator | None = None,
        popen: PopenEngine | None = None,
    ) -> None:
        self._settings = settings
        self._locator = locator or EngineLocator(settings)
        self._popen = popen or _default_popen
        self._state = EngineState.STOPPED
        self._info: EngineInfo | None = None
        self._installation: EngineInstallation | None = None
        self._engine: Any = None
        self._transport: Any = None
        self._max_multipv = 10
        self._lifecycle_lock = asyncio.Lock()
        self._analysis_lock = asyncio.Lock()

    @property
    def state(self) -> EngineState:
        return self._state

    @property
    def info(self) -> EngineInfo | None:
        return self._info

    @property
    def installation(self) -> EngineInstallation | None:
        return self._installation

    @property
    def pid(self) -> int | None:
        if self._transport is None:
            return None
        try:
            return int(self._transport.get_pid())
        except Exception:
            return None

    async def start(self) -> EngineInfo:
        async with self._lifecycle_lock:
            if self._state is EngineState.READY:
                if self._info is None:
                    raise EngineNotReadyError("engine is ready but has no identification")
                return self._info
            if self._state is EngineState.ANALYZING:
                raise EngineNotReadyError("cannot start while analysis is running")
            if self._state is EngineState.STARTING:
                raise EngineNotReadyError("engine is already starting")

            self._state = EngineState.STARTING
            try:
                installation = self._locator.discover()
                self._installation = installation
                result = await asyncio.wait_for(
                    self._popen(str(installation.path)),
                    timeout=self._settings.startup_timeout_seconds,
                )
                transport, engine = result
                self._transport = transport
                self._engine = engine
                await asyncio.wait_for(
                    engine.ping(),
                    timeout=self._settings.startup_timeout_seconds,
                )
                specs = read_option_specs(engine.options)
                multipv_spec = next((spec for spec in specs if spec.name == "MultiPV"), None)
                self._max_multipv = min(10, multipv_spec.max or 10 if multipv_spec else 10)
                option_application = await apply_engine_options(
                    engine,
                    self._settings,
                    specs,
                )
                identification = getattr(engine, "id", None) or {}
                name = str(identification.get("name") or installation.path.name)
                author = str(identification.get("author") or "unknown")
                self._info = EngineInfo(
                    name=name,
                    author=author,
                    path=installation.path,
                    source=installation.source,
                    sha256=installation.sha256,
                    pid=self.pid,
                    options=specs,
                    threads=self._settings.threads,
                    hash_mb=self._settings.hash_mb,
                    multipv=self._settings.multipv,
                    show_wdl=self._settings.show_wdl,
                    skill_level=self._settings.skill_level,
                    warnings=option_application.warnings,
                )
                self._state = EngineState.READY
                log.info(
                    "Stockfish ready",
                    extra={
                        "event": "engine.ready",
                        "data": {
                            "name": name,
                            "path": str(installation.path),
                            "pid": self.pid,
                            "threads": self._settings.threads,
                            "hash_mb": self._settings.hash_mb,
                        },
                    },
                )
                return self._info
            except TimeoutError as exc:
                await self._shutdown_transport()
                self._state = EngineState.ERROR
                raise EngineStartupError(
                    "Stockfish UCI startup timed out",
                    details={"timeout_seconds": self._settings.startup_timeout_seconds},
                ) from exc
            except Exception as exc:
                await self._shutdown_transport()
                self._state = EngineState.ERROR
                if isinstance(exc, (EngineStartupError, EngineNotReadyError)):
                    raise
                raise EngineStartupError(
                    "Stockfish failed to start or complete the UCI handshake",
                    details={"error": str(exc)},
                ) from exc

    async def ensure_started(self) -> EngineInfo:
        if self._state is EngineState.READY and self._info is not None:
            return self._info
        if self._state is EngineState.ERROR:
            raise EngineNotReadyError(
                "engine is in ERROR state; call restart() before analysis"
            )
        return await self.start()

    async def analyse(
        self,
        board: chess.Board,
        limit: SearchLimit,
        *,
        multipv: int = 1,
        timeout_s: float | None = None,
    ) -> dict[int, chess.engine.Info] | chess.engine.Info:
        async with self._analysis_lock:
            info = await self.ensure_started()
            if multipv < 1 or multipv > self._max_multipv:
                raise EngineNotReadyError(
                    "MultiPV is outside the engine limit",
                    details={"multipv": multipv, "engine_limit": self._max_multipv},
                )
            if self._state is EngineState.ANALYZING:
                raise EngineNotReadyError("another analysis is already running")
            await self._assert_alive()
            self._state = EngineState.ANALYZING
            search_limit = chess.engine.Limit(
                time=limit.time_s,
                depth=limit.depth,
                nodes=limit.nodes,
            )
            timeout = timeout_s or (
                (limit.time_s or 0) + self._settings.analysis_timeout_grace_seconds
            )
            started = time.perf_counter()
            try:
                raw = await asyncio.wait_for(
                    self._engine.analyse(board, search_limit, multipv=multipv),
                    timeout=max(0.1, timeout),
                )
                log.info(
                    "Stockfish analysis complete",
                    extra={
                        "event": "engine.analysis_complete",
                        "data": {
                            "engine": info.name,
                            "multipv": multipv,
                            "elapsed_seconds": round(time.perf_counter() - started, 3),
                        },
                    },
                )
                return cast(dict[int, chess.engine.Info] | chess.engine.Info, raw)
            except TimeoutError as exc:
                await self._cancel_search()
                raise EngineTimeoutError(
                    "Stockfish analysis timed out",
                    details={"timeout_seconds": timeout},
                ) from exc
            except asyncio.CancelledError:
                await self._cancel_search()
                raise
            except Exception as exc:
                self._state = EngineState.ERROR
                raise EngineCrashError(
                    "Stockfish analysis failed",
                    details={"error": str(exc)},
                ) from exc
            finally:
                if self._state is EngineState.ANALYZING:
                    self._state = EngineState.READY

    async def health(self) -> EngineHealth:
        if self._state is EngineState.STOPPED:
            return EngineHealth(
                state=self._state,
                ready=False,
                detail="engine process is not running",
            )
        if self._state is EngineState.ERROR or self._engine is None:
            return EngineHealth(
                state=EngineState.ERROR,
                ready=False,
                pid=self.pid,
                detail="engine is in ERROR state",
            )
        try:
            await asyncio.wait_for(self._engine.ping(), timeout=1.0)
            alive = True
            detail = "UCI ping succeeded"
        except Exception as exc:
            alive = False
            detail = f"UCI ping failed: {exc}"
            self._state = EngineState.ERROR
        info = self._info
        return EngineHealth(
            state=self._state,
            ready=alive and self._state in (EngineState.READY, EngineState.ANALYZING),
            pid=self.pid,
            name=info.name if info else None,
            author=info.author if info else None,
            path=info.path if info else None,
            options_count=len(info.options) if info else 0,
            threads=info.threads if info else None,
            hash_mb=info.hash_mb if info else None,
            multipv=info.multipv if info else None,
            show_wdl=info.show_wdl if info else None,
            warnings=info.warnings if info else (),
            detail=detail,
        )

    async def restart(self) -> EngineInfo:
        await self.close()
        self._state = EngineState.STOPPED
        return await self.start()

    async def close(self) -> None:
        async with self._lifecycle_lock:
            if self._state is EngineState.STOPPED and self._engine is None:
                return
            self._state = EngineState.STOPPING
            await self._shutdown_transport()
            self._state = EngineState.STOPPED

    async def _shutdown_transport(self) -> None:
        engine = self._engine
        transport = self._transport
        self._engine = None
        self._transport = None
        self._info = None
        if engine is not None:
            try:
                await asyncio.wait_for(
                    engine.quit(),
                    timeout=self._settings.shutdown_timeout_seconds,
                )
            except Exception:
                log.debug("engine.quit failed", exc_info=True)
        if transport is not None:
            try:
                if transport.get_returncode() is None:
                    transport.terminate()
            except Exception:
                log.debug("engine terminate failed", exc_info=True)
            deadline = asyncio.get_running_loop().time() + self._settings.shutdown_timeout_seconds
            while (  # noqa: ASYNC110 - transport has no asyncio.Event
                transport.get_returncode() is None
                and asyncio.get_running_loop().time() < deadline
            ):
                await asyncio.sleep(0.05)
            if transport.get_returncode() is None:
                try:
                    transport.kill()
                except Exception:
                    log.debug("engine kill failed", exc_info=True)
        log.info("Stockfish stopped", extra={"event": "engine.stopped"})

    async def _assert_alive(self) -> None:
        if self._engine is None or self._transport is None:
            raise EngineNotReadyError("engine process is missing")
        if self._transport.get_returncode() is not None:
            self._state = EngineState.ERROR
            raise EngineCrashError(
                "engine process exited unexpectedly",
                details={"returncode": self._transport.get_returncode()},
            )
        try:
            await asyncio.wait_for(self._engine.ping(), timeout=1.0)
        except Exception as exc:
            self._state = EngineState.ERROR
            raise EngineCrashError(
                "engine health check failed",
                details={"error": str(exc)},
            ) from exc

    async def _cancel_search(self) -> None:
        engine = self._engine
        if engine is None:
            return
        try:
            engine.send_line("stop")
            await asyncio.wait_for(engine.ping(), timeout=1.0)
        except Exception as exc:
            log.warning(
                "engine did not recover after search cancellation",
                extra={"event": "engine.cancel_failed", "data": {"error": str(exc)}},
            )
            self._state = EngineState.ERROR


async def _default_popen(path: str) -> tuple[Any, Any]:
    return await chess.engine.popen_uci(path)
