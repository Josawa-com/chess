"""Conservative threat annotations derived from board state and engine output."""

from __future__ import annotations

import chess

from chess_ai.engine.analysis_models import (
    AnalysisResult,
    EvaluationType,
    Threat,
    ThreatConfidence,
    ThreatReport,
    ThreatType,
)
from chess_ai.engine.evaluation import material_for_side


def analyze_threats(board: chess.Board, analysis: AnalysisResult) -> ThreatReport:
    threats: list[Threat] = []
    side = "White" if board.turn == chess.WHITE else "Black"
    opponent = "Black" if board.turn == chess.WHITE else "White"

    if board.is_checkmate():
        threats.append(
            Threat(
                threat_type=ThreatType.CHECKMATE,
                severity="critical",
                confidence=ThreatConfidence.CONFIRMED,
                description=f"{side} is checkmated.",
            )
        )
    elif board.is_check():
        threats.append(
            Threat(
                threat_type=ThreatType.CURRENT_CHECK,
                severity="warning",
                confidence=ThreatConfidence.CONFIRMED,
                description=f"{side} is in check.",
            )
        )

    if analysis.mate_in_stm is not None:
        if analysis.mate_in_stm > 0:
            threats.append(
                Threat(
                    threat_type=ThreatType.FORCED_MATE,
                    severity="critical" if analysis.mate_in_stm <= 3 else "warning",
                    confidence=ThreatConfidence.CONFIRMED,
                    description=(
                        f"{side} can force mate in {analysis.mate_in_stm} move(s) "
                        "according to the engine's principal variation."
                    ),
                )
            )
        elif analysis.mate_in_stm < 0:
            threats.append(
                Threat(
                    threat_type=ThreatType.FORCED_MATE,
                    severity="critical",
                    confidence=ThreatConfidence.CONFIRMED,
                    description=(
                        f"{side} is being mated in {abs(analysis.mate_in_stm)} move(s) "
                        "according to the engine."
                    ),
                )
            )

    if analysis.best_move_san and analysis.best_move_san.endswith("#"):
        threats.append(
            Threat(
                threat_type=ThreatType.IMMEDIATE_CHECKMATE_THREAT,
                severity="critical",
                confidence=ThreatConfidence.CONFIRMED,
                description=f"The engine's best move is checkmate: {analysis.best_move_san}.",
            )
        )

    if (
        len(analysis.principal_variation) >= 4
        and analysis.evaluation_type is EvaluationType.CENTIPAWNS
        and analysis.score_cp_stm is not None
        and abs(analysis.score_cp_stm) >= 80
    ):
        threats.append(
            Threat(
                threat_type=ThreatType.TACTICAL_CONTINUATION,
                severity="info",
                confidence=ThreatConfidence.CONFIRMED,
                description=(
                    "The engine's principal variation contains a forced tactical "
                    f"sequence of {len(analysis.principal_variation)} plies."
                ),
            )
        )

    own_material = material_for_side(board, board.turn)
    enemy_material = material_for_side(board, not board.turn)
    material_delta = own_material - enemy_material
    if material_delta <= -200:
        threats.append(
            Threat(
                threat_type=ThreatType.MATERIAL_LOSS,
                severity="warning",
                confidence=ThreatConfidence.CONFIRMED,
                description=(
                    f"{side} is down {abs(material_delta) / 100:.2f} pawns of material "
                    f"against {opponent}."
                ),
            )
        )

    checking_moves = sum(1 for move in board.legal_moves if board.gives_check(move))
    if checking_moves and not board.is_check():
        threats.append(
            Threat(
                threat_type=ThreatType.POSSIBLE_ATTACK,
                severity="info",
                confidence=ThreatConfidence.POSSIBLE,
                description=f"{side} has {checking_moves} legal checking move(s).",
            )
        )

    if (
        analysis.evaluation_type is EvaluationType.CENTIPAWNS
        and analysis.score_cp_stm is not None
        and abs(analysis.score_cp_stm) >= 100
        and not any(
            threat.threat_type is ThreatType.TACTICAL_CONTINUATION for threat in threats
        )
    ):
        leader = side if analysis.score_cp_stm > 0 else opponent
        threats.append(
            Threat(
                threat_type=ThreatType.STRATEGIC_PRESSURE,
                severity="info",
                confidence=ThreatConfidence.CONFIRMED,
                description=f"{leader} has a strategic advantage of at least one pawn.",
            )
        )

    if not threats:
        summary = "No confirmed tactical threats detected."
    else:
        confirmed = sum(
            1 for threat in threats if threat.confidence is ThreatConfidence.CONFIRMED
        )
        summary = (
            f"{len(threats)} annotation(s), {confirmed} confirmed by board state or engine."
        )
    return ThreatReport(threats=tuple(threats), summary=summary)
