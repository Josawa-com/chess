"""High-level analysis API, result parsing, and threat annotations."""

from __future__ import annotations

import time
from collections.abc import Sequence

import chess
import chess.engine

from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_history import parse_pgn
from chess_ai.core.config import EngineSettings
from chess_ai.engine.analysis_models import (
    AnalysisBundle,
    AnalysisResult,
    EvaluationType,
    MultiPVLine,
    PositionEvaluation,
)
from chess_ai.engine.engine_manager import EngineManager
from chess_ai.engine.engine_models import EngineHealth, EngineInfo, SearchLimit
from chess_ai.engine.evaluation import (
    evaluation_for_side,
    material_balance_cp,
    material_balance_label,
    score_view,
)
from chess_ai.engine.threat_analyzer import analyze_threats
from chess_ai.engine.variation_analyzer import build_variation
from chess_ai.errors import EngineNotReadyError, InvalidFenError


class AnalysisManager:
    """Reuse one persistent EngineManager across analyses."""

    def __init__(
        self,
        settings: EngineSettings,
        *,
        manager: EngineManager | None = None,
        fen_manager: FenManager | None = None,
    ) -> None:
        self._settings = settings
        self._manager = manager or EngineManager(settings)
        self._fen = fen_manager or FenManager()

    @property
    def manager(self) -> EngineManager:
        return self._manager

    async def start(self) -> EngineInfo:
        return await self._manager.start()

    async def restart(self) -> EngineInfo:
        return await self._manager.restart()

    async def close(self) -> None:
        await self._manager.close()

    async def health(self) -> EngineHealth:
        return await self._manager.health()

    def default_limit(self) -> SearchLimit:
        return SearchLimit(
            time_s=self._settings.analysis_time_limit_seconds,
            depth=self._settings.analysis_depth,
            nodes=self._settings.analysis_nodes,
        )

    async def analyze_fen(
        self,
        fen: str,
        *,
        limit: SearchLimit | None = None,
        multipv: int | None = None,
    ) -> AnalysisBundle:
        try:
            board = self._fen.parse(fen)
        except InvalidFenError:
            raise
        return await self.analyze_board(board, limit=limit, multipv=multipv)

    async def analyze_board(
        self,
        board: chess.Board,
        *,
        limit: SearchLimit | None = None,
        multipv: int | None = None,
    ) -> AnalysisBundle:
        selected_limit = limit or self.default_limit()
        lines = multipv if multipv is not None else self._settings.multipv
        if lines < 1 or lines > 3:
            raise EngineNotReadyError(
                "MultiPV for analysis must be between 1 and 3",
                details={"multipv": lines},
            )
        info = await self._manager.ensure_started()
        started = time.perf_counter()
        raw = await self._manager.analyse(
            board,
            selected_limit,
            multipv=lines,
            timeout_s=_timeout(selected_limit, self._settings),
        )
        elapsed = time.perf_counter() - started
        result, warnings = parse_analysis_result(
            board=board,
            raw=raw,
            engine_name=info.name,
            engine_version=info.name,
            elapsed_seconds=elapsed,
        )
        threats = analyze_threats(board, result)
        position = PositionEvaluation(
            fen=board.fen(),
            side_to_move=result.side_to_move,
            check=result.check,
            legal_moves=result.legal_moves,
            material_balance_cp=result.material_balance_cp,
            material_balance_label=material_balance_label(result.material_balance_cp),
            best_move_san=result.best_move_san,
            evaluation=result.evaluation,
            mate_in_white=result.mate_in_white,
            depth=result.depth,
            principal_variation=result.principal_variation,
            warnings=tuple(warnings),
        )
        return AnalysisBundle(result=result, threats=threats, position=position)

    async def analyze_pgn(
        self,
        pgn: str,
        *,
        limit: SearchLimit | None = None,
        multipv: int | None = None,
    ) -> AnalysisBundle:
        record = parse_pgn(pgn, fen_manager=self._fen)
        if record.board is None:
            raise InvalidFenError("PGN produced no board")
        bundle = await self.analyze_board(record.board, limit=limit, multipv=multipv)
        warnings = list(bundle.result.warnings)
        if record.result:
            warnings.append(f"pgn_result:{record.result}")
        return bundle.model_copy(
            update={
                "result": bundle.result.model_copy(update={"warnings": tuple(warnings)})
            }
        )


def parse_analysis_result(
    *,
    board: chess.Board,
    raw: object,
    engine_name: str,
    engine_version: str,
    elapsed_seconds: float,
) -> tuple[AnalysisResult, list[str]]:
    infos = _normalized_infos(raw)
    warnings: list[str] = []
    lines: list[MultiPVLine] = []
    for info in infos:
        score = info.get("score")
        view = score_view(score, board.turn)
        pv = list(info.get("pv") or [])
        variation = build_variation(board, pv)
        warnings.extend(variation.warnings)
        lines.append(
            MultiPVLine(
                rank=int(info.get("multipv") or len(lines) + 1),
                move_uci=variation.best_move_uci or "",
                move_san=variation.best_move_san or "",
                evaluation=view.evaluation,
                evaluation_type=view.evaluation_type,
                score_cp_white=view.score_cp_white,
                score_cp_stm=view.score_cp_stm,
                mate_in_white=view.mate_in_white,
                mate_in_stm=view.mate_in_stm,
                depth=_optional_int(info.get("depth")),
                selective_depth=_optional_int(info.get("seldepth")),
                principal_variation=variation.pv_san,
                principal_variation_uci=variation.pv_uci,
            )
        )
    lines.sort(key=lambda line: line.rank)
    main = lines[0] if lines else None
    if main is None:
        warnings.append("no_engine_lines")
    if board.is_game_over(claim_draw=True):
        warnings.append("terminal_position")
    if board.is_check():
        warnings.append("side_to_move_in_check")

    depth = max((line.depth or 0 for line in lines), default=0) or None
    seldepth = max((line.selective_depth or 0 for line in lines), default=0) or None
    nodes = _max_int([info.get("nodes") for info in infos])
    nps = _max_int([info.get("nps") for info in infos])
    result = AnalysisResult(
        position_fen=board.fen(),
        side_to_move="white" if board.turn == chess.WHITE else "black",
        best_move_uci=main.move_uci if main and main.move_uci else None,
        best_move_san=main.move_san if main and main.move_san else None,
        evaluation=main.evaluation if main else _terminal_evaluation(board),
        evaluation_type=main.evaluation_type if main else EvaluationType.NONE,
        score_cp_white=main.score_cp_white if main else None,
        score_cp_stm=main.score_cp_stm if main else None,
        mate_in_white=main.mate_in_white if main else None,
        mate_in_stm=main.mate_in_stm if main else None,
        depth=depth,
        selective_depth=seldepth,
        nodes=nodes,
        nodes_per_second=nps,
        elapsed_seconds=round(elapsed_seconds, 3),
        principal_variation=main.principal_variation if main else (),
        principal_variation_uci=main.principal_variation_uci if main else (),
        multipv_lines=tuple(lines),
        material_balance_cp=material_balance_cp(board),
        check=board.is_check(),
        legal_moves=board.legal_moves.count(),
        engine_name=engine_name,
        engine_version=engine_version,
        warnings=tuple(dict.fromkeys(warnings)),
    )
    return result, list(result.warnings)


def evaluation_display(result: AnalysisResult) -> str:
    if result.evaluation_type is EvaluationType.MATE:
        return f"{result.evaluation} (White perspective)"
    side_value = evaluation_for_side(
        result.evaluation_type,
        result.score_cp_stm,
        result.mate_in_stm,
    )
    return (
        f"{result.evaluation} (White perspective) / "
        f"{side_value} (side to move)"
    )


def _normalized_infos(raw: object) -> list[dict]:
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(raw, dict):
        return [raw]
    return []


def _optional_int(value: object) -> int | None:
    try:
        return int(str(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def _max_int(values: Sequence[object]) -> int | None:
    parsed = [_optional_int(value) for value in values]
    candidates = [value for value in parsed if value is not None]
    return max(candidates) if candidates else None


def _timeout(limit: SearchLimit, settings: EngineSettings) -> float:
    baseline = limit.time_s or settings.analysis_time_limit_seconds
    return max(0.5, baseline + settings.analysis_timeout_grace_seconds)


def _terminal_evaluation(board: chess.Board) -> str:
    if board.is_checkmate():
        return "#0"
    if board.is_stalemate() or board.is_insufficient_material():
        return "0.00"
    return "n/a"
