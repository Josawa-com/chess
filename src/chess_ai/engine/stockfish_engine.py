"""Stockfish engine boundary.

No subprocess is started in Phase 1. The status method checks only the configured
executable path and tells the truth about integration being Phase 3 work.
"""

from __future__ import annotations

from chess_ai.contracts import ComponentState, ComponentStatus, EngineAnalysis
from chess_ai.core.config import EngineSettings
from chess_ai.errors import FeatureNotAvailableError


class StockfishEngine:
    def __init__(self, settings: EngineSettings) -> None:
        self._settings = settings

    async def status(self) -> ComponentStatus:
        path = self._settings.stockfish_path
        details = {
            "threads": str(self._settings.threads),
            "hash_mb": str(self._settings.hash_mb),
            "analysis_time_limit_seconds": str(self._settings.analysis_time_limit_seconds),
        }
        if path is None:
            return ComponentStatus(
                component="stockfish",
                state=ComponentState.NOT_CONFIGURED,
                phase=3,
                detail="NOT_CONFIGURED: Stockfish executable path is not configured.",
                details=details,
            )
        if not path.is_file():
            return ComponentStatus(
                component="stockfish",
                state=ComponentState.NOT_CONFIGURED,
                phase=3,
                detail="NOT_CONFIGURED: configured Stockfish executable does not exist.",
                details={**details, "stockfish_path": str(path)},
            )
        return ComponentStatus(
            component="stockfish",
            state=ComponentState.NOT_IMPLEMENTED,
            phase=3,
            detail=(
                "NOT_IMPLEMENTED: Stockfish executable found, but engine analysis "
                "is not implemented in Phase 1. No process was started."
            ),
            details={**details, "stockfish_path": str(path)},
        )

    async def analyze(
        self,
        fen: str,
        *,
        time_limit_s: float | None = None,
        depth: int | None = None,
    ) -> EngineAnalysis:
        raise FeatureNotAvailableError(
            "Stockfish analysis is not implemented until Phase 3",
            details={"fen_length": len(fen)},
        )

    async def close(self) -> None:
        # No engine process exists in Phase 1.
        return None
