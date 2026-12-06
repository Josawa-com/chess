"""High-level Stockfish facade used by the application and CLI."""

from __future__ import annotations

from chess_ai.contracts import ComponentState, ComponentStatus, EngineAnalysis
from chess_ai.core.config import EngineSettings
from chess_ai.engine.analysis_manager import AnalysisManager
from chess_ai.engine.engine_locator import EngineLocator
from chess_ai.engine.engine_manager import EngineManager
from chess_ai.engine.engine_models import (
    EngineHealth,
    EngineInfo,
    EngineInstallation,
    EngineState,
    SearchLimit,
)
from chess_ai.errors import StockfishNotFoundError


class StockfishEngine:
    """One persistent engine process plus analysis helpers."""

    def __init__(
        self,
        settings: EngineSettings,
        *,
        manager: EngineManager | None = None,
        analysis: AnalysisManager | None = None,
    ) -> None:
        self._settings = settings
        self._manager = manager or EngineManager(settings)
        self._analysis = analysis or AnalysisManager(settings, manager=self._manager)

    @property
    def manager(self) -> EngineManager:
        return self._manager

    @property
    def analysis(self) -> AnalysisManager:
        return self._analysis

    @property
    def state(self) -> EngineState:
        return self._manager.state

    @property
    def info(self) -> EngineInfo | None:
        return self._manager.info

    async def status(self) -> ComponentStatus:
        state = self._manager.state
        info = self._manager.info
        if state in (EngineState.READY, EngineState.ANALYZING):
            return ComponentStatus(
                component="stockfish",
                state=ComponentState.AVAILABLE,
                phase=3,
                detail=f"READY: {info.name if info else 'Stockfish'}",
                details=self._details(info),
            )
        if state is EngineState.ERROR:
            return ComponentStatus(
                component="stockfish",
                state=ComponentState.ERROR,
                phase=3,
                detail="ERROR: Stockfish process failed; run 'chess-ai engine test'",
                details=self._details(info),
            )
        try:
            installation = EngineLocator(self._settings).discover()
        except StockfishNotFoundError as exc:
            return ComponentStatus(
                component="stockfish",
                state=ComponentState.NOT_CONFIGURED,
                phase=3,
                detail=f"NOT_CONFIGURED: {exc.message}",
                details={
                    **self._details(None),
                    "hint": str(exc.details.get("hint", "")),
                },
            )
        return ComponentStatus(
            component="stockfish",
            state=ComponentState.NOT_RUNNING,
            phase=3,
            detail="NOT_RUNNING: Stockfish found but no persistent process is running.",
            details={
                **self._details(None),
                "stockfish_path": str(installation.path),
                "source": installation.source,
                "sha256": installation.sha256,
            },
        )

    async def locate(self) -> EngineInstallation:
        return EngineLocator(self._settings).discover()

    async def start(self) -> EngineInfo:
        return await self._manager.start()

    async def restart(self) -> EngineInfo:
        return await self._manager.restart()

    async def stop(self) -> None:
        await self._manager.close()

    async def close(self) -> None:
        await self._manager.close()

    async def health(self) -> EngineHealth:
        return await self._manager.health()

    async def analyze(
        self,
        fen: str,
        *,
        time_limit_s: float | None = None,
        depth: int | None = None,
    ) -> EngineAnalysis:
        limit = SearchLimit(
            time_s=(
                time_limit_s
                if time_limit_s is not None
                else self._settings.analysis_time_limit_seconds
            ),
            depth=depth if depth is not None else self._settings.analysis_depth,
            nodes=self._settings.analysis_nodes,
        )
        bundle = await self._analysis.analyze_fen(fen, limit=limit)
        result = bundle.result
        return EngineAnalysis(
            best_move_uci=result.best_move_uci,
            score_cp=result.score_cp_white,
            mate_in=result.mate_in_white,
            depth=result.depth or 0,
            principal_variation=result.principal_variation_uci,
            engine_name=result.engine_name,
            elapsed_seconds=result.elapsed_seconds,
        )

    def _details(self, info: EngineInfo | None) -> dict[str, str]:
        return {
            "threads": str(info.threads if info else self._settings.threads),
            "hash_mb": str(info.hash_mb if info else self._settings.hash_mb),
            "multipv": str(info.multipv if info else self._settings.multipv),
            "show_wdl": str(info.show_wdl if info else self._settings.show_wdl).lower(),
            "state": self._manager.state.value,
        }
