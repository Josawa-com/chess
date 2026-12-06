"""Plain-text analysis formatting helpers.

Rich terminal layout belongs to the CLI; these helpers keep engine output
reusable for logs and tests without importing Rich.
"""

from __future__ import annotations

from chess_ai.engine.analysis_models import AnalysisResult, ThreatReport
from chess_ai.engine.evaluation import evaluation_for_side


def format_evaluation(result: AnalysisResult) -> str:
    side_value = evaluation_for_side(
        result.evaluation_type,
        result.score_cp_stm,
        result.mate_in_stm,
    )
    return f"{result.evaluation} (White) / {side_value} (side to move)"


def format_pv(result: AnalysisResult) -> str:
    if not result.principal_variation:
        return "(no principal variation)"
    return " ".join(result.principal_variation)


def format_lines(result: AnalysisResult) -> list[str]:
    lines: list[str] = []
    for line in result.multipv_lines:
        pv = " ".join(line.principal_variation[:8])
        lines.append(f"{line.rank}. {line.move_san or line.move_uci} | {line.evaluation} | {pv}")
    return lines


def format_threats(report: ThreatReport) -> list[str]:
    return [
        f"[{threat.severity}/{threat.confidence.value}] {threat.description}"
        for threat in report.threats
    ]
