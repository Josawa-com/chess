"""Adapter boundary from PageSnapshot data to a chess BoardObservation."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Literal, Protocol, runtime_checkable

import chess

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.chess.fen_manager import FenManager
from chess_ai.chess.game_history import replay_moves
from chess_ai.chess.observation_reconciler import reconcile
from chess_ai.contracts import DOMElementSummary, PageSnapshot
from chess_ai.core.config import ChessSettings
from chess_ai.errors import InvalidFenError

Side = Literal["white", "black"]

_UCI_MOVE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")


@runtime_checkable
class ChessPageAdapter(Protocol):
    """Platform-specific extraction. No generic selector is assumed."""

    adapter_id: str

    def supports(self, snapshot: PageSnapshot) -> bool: ...

    async def observe(self, snapshot: PageSnapshot) -> BoardObservation: ...


class LocalFixtureChessAdapter:
    """Adapter for the local Phase 3 test fixture only."""

    adapter_id = "local-fixture-v1"

    def __init__(self, settings: ChessSettings | None = None) -> None:
        self._settings = settings or ChessSettings()
        self._fen = FenManager(self._settings)

    def supports(self, snapshot: PageSnapshot) -> bool:
        return any(
            element.data_attributes.get("data-chess-fixture") == "local"
            for element in snapshot.elements
        )

    async def observe(self, snapshot: PageSnapshot) -> BoardObservation:
        root = _root_element(snapshot)
        if root is None:
            return BoardObservation(
                source_tab_id=snapshot.tab_id,
                source_url=snapshot.url,
                observation_timestamp=datetime.now(UTC),
                observation_completeness=ObservationCompleteness.INVALID,
                observation_confidence=0.0,
                warnings=["chess_fixture_root_not_found"],
            )
        data = root.data_attributes
        squares = {
            element.data_attributes["data-square"]: element.data_attributes.get("data-piece", "")
            for element in snapshot.elements
            if "data-square" in element.data_attributes
        }
        pieces = {square: code for square, code in squares.items() if code}
        current_fen = (data.get("data-current-fen") or "").strip() or None
        initial_fen = (data.get("data-initial-fen") or "").strip() or None
        move_history = _parse_history(data.get("data-move-history") or data.get("data-moves") or "")
        side = _as_side((data.get("data-side-to-move") or "").strip().lower())
        orientation = _as_side((data.get("data-orientation") or "").strip().lower())

        warnings: list[str] = []
        metadata: dict[str, object] = {
            "adapter_id": self.adapter_id,
            "board_elements": len(squares),
            "platform_status": (data.get("data-game-status") or "").strip().lower(),
        }
        if len(squares) < 64:
            warnings.append("board_square_count_incomplete")

        if current_fen:
            validation = self._fen.validate(current_fen)
            if not validation.valid or validation.normalized is None:
                return BoardObservation(
                    source_tab_id=snapshot.tab_id,
                    source_url=snapshot.url,
                    observation_timestamp=datetime.now(UTC),
                    board_elements=len(squares),
                    piece_positions=pieces,
                    side_to_move=side,
                    move_history=move_history,
                    initial_position=initial_fen,
                    current_fen=current_fen,
                    board_orientation=orientation,
                    observation_confidence=0.0,
                    observation_completeness=ObservationCompleteness.INVALID,
                    warnings=[*warnings, "invalid_current_fen", validation.error or "invalid"],
                    metadata={**metadata, "current_fen_source": "page"},
                )
            board = chess.Board(validation.normalized)
            metadata["current_fen_source"] = "page"
            if side is None:
                side = "white" if board.turn == chess.WHITE else "black"
            history_board = None
            if initial_fen and move_history:
                try:
                    history_board = replay_moves(
                        initial_fen,
                        move_history,
                        notation=_notation(move_history),
                        fen_manager=self._fen,
                    )
                except Exception as exc:
                    warnings.append(f"history_replay_failed: {exc}")
            if history_board is not None and history_board.fen() != board.fen():
                warnings.append("history_final_fen_disagrees_with_current_fen")
                return BoardObservation(
                    source_tab_id=snapshot.tab_id,
                    source_url=snapshot.url,
                    observation_timestamp=datetime.now(UTC),
                    board_elements=len(squares),
                    piece_positions=pieces,
                    side_to_move=side,
                    move_history=move_history,
                    initial_position=initial_fen,
                    current_fen=board.fen(),
                    board_orientation=orientation,
                    observation_confidence=0.0,
                    observation_completeness=ObservationCompleteness.POSITION_DESYNC,
                    warnings=[*warnings, "POSITION_DESYNC"],
                    metadata=metadata,
                )
            result = reconcile(
                board=board,
                observed_pieces=pieces,
                observed_side=side,
                observed_fen=current_fen,
                fen_manager=self._fen,
                completeness=ObservationCompleteness.COMPLETE,
            )
            if not result.matches:
                return BoardObservation(
                    source_tab_id=snapshot.tab_id,
                    source_url=snapshot.url,
                    observation_timestamp=datetime.now(UTC),
                    board_elements=len(squares),
                    piece_positions=pieces,
                    side_to_move=side,
                    move_history=move_history,
                    initial_position=initial_fen,
                    current_fen=board.fen(),
                    board_orientation=orientation,
                    observation_confidence=0.0,
                    observation_completeness=ObservationCompleteness.POSITION_DESYNC,
                    warnings=[*warnings, "POSITION_DESYNC", *result.warnings],
                    metadata={
                        **metadata,
                        "piece_mismatches": [
                            item.model_dump() for item in result.piece_mismatches[:20]
                        ],
                    },
                )
            return BoardObservation(
                source_tab_id=snapshot.tab_id,
                source_url=snapshot.url,
                observation_timestamp=datetime.now(UTC),
                board_elements=len(squares),
                piece_positions=pieces,
                side_to_move=side,
                move_history=move_history,
                initial_position=initial_fen,
                current_fen=board.fen(),
                board_orientation=orientation,
                observation_confidence=1.0 if len(squares) >= 64 else 0.9,
                observation_completeness=ObservationCompleteness.COMPLETE,
                warnings=warnings,
                metadata=metadata,
            )

        if initial_fen and move_history:
            try:
                board = replay_moves(
                    initial_fen,
                    move_history,
                    notation=_notation(move_history),
                    fen_manager=self._fen,
                )
            except Exception as exc:
                return BoardObservation(
                    source_tab_id=snapshot.tab_id,
                    source_url=snapshot.url,
                    observation_timestamp=datetime.now(UTC),
                    board_elements=len(squares),
                    piece_positions=pieces,
                    side_to_move=side,
                    move_history=move_history,
                    initial_position=initial_fen,
                    board_orientation=orientation,
                    observation_confidence=0.0,
                    observation_completeness=ObservationCompleteness.POSITION_DESYNC,
                    warnings=[*warnings, f"history_replay_failed: {exc}"],
                    metadata={**metadata, "current_fen_source": "history"},
                )
            result = reconcile(
                board=board,
                observed_pieces=pieces,
                observed_side=side or ("white" if board.turn == chess.WHITE else "black"),
                fen_manager=self._fen,
                completeness=ObservationCompleteness.COMPLETE,
            )
            if not result.matches:
                return BoardObservation(
                    source_tab_id=snapshot.tab_id,
                    source_url=snapshot.url,
                    observation_timestamp=datetime.now(UTC),
                    board_elements=len(squares),
                    piece_positions=pieces,
                    side_to_move=side,
                    move_history=move_history,
                    initial_position=initial_fen,
                    current_fen=board.fen(),
                    board_orientation=orientation,
                    observation_confidence=0.0,
                    observation_completeness=ObservationCompleteness.POSITION_DESYNC,
                    warnings=[*warnings, "POSITION_DESYNC"],
                    metadata={**metadata, "current_fen_source": "history"},
                )
            return BoardObservation(
                source_tab_id=snapshot.tab_id,
                source_url=snapshot.url,
                observation_timestamp=datetime.now(UTC),
                board_elements=len(squares),
                piece_positions=pieces,
                side_to_move=side or ("white" if board.turn == chess.WHITE else "black"),
                move_history=move_history,
                initial_position=initial_fen,
                current_fen=board.fen(),
                board_orientation=orientation,
                observation_confidence=0.95 if len(squares) >= 64 else 0.85,
                observation_completeness=ObservationCompleteness.COMPLETE,
                warnings=warnings,
                metadata={**metadata, "current_fen_source": "history"},
            )

        synthetic_side = side or self._settings.position_only_default_side
        if side is None:
            warnings.append("side_to_move_unknown_synthetic")
        warnings.extend(
            [
                "castling_rights_unknown",
                "en_passant_unknown",
                "halfmove_clock_unknown",
                "fullmove_number_unknown",
                "repetition_history_unknown",
            ]
        )
        try:
            board = self._fen.from_pieces(
                pieces,
                side_to_move=synthetic_side,
                castling="",
                en_passant="-",
                halfmove_clock=0,
                fullmove_number=1,
            )
        except InvalidFenError as exc:
            return BoardObservation(
                source_tab_id=snapshot.tab_id,
                source_url=snapshot.url,
                observation_timestamp=datetime.now(UTC),
                board_elements=len(squares),
                piece_positions=pieces,
                side_to_move=side,
                move_history=move_history,
                initial_position=initial_fen,
                current_fen=None,
                board_orientation=orientation,
                observation_confidence=0.0,
                observation_completeness=ObservationCompleteness.INVALID,
                warnings=[*warnings, f"position_only_invalid: {exc}"],
                metadata={**metadata, "position_mode": "position_only"},
            )
        self._fen.parse(board.fen())
        return BoardObservation(
            source_tab_id=snapshot.tab_id,
            source_url=snapshot.url,
            observation_timestamp=datetime.now(UTC),
            board_elements=len(squares),
            piece_positions=pieces,
            side_to_move=synthetic_side,
            move_history=move_history,
            initial_position=initial_fen,
            current_fen=board.fen(),
            board_orientation=orientation,
            observation_confidence=0.55 if len(squares) >= 64 else 0.45,
            observation_completeness=ObservationCompleteness.INCOMPLETE,
            warnings=warnings,
            metadata={
                **metadata,
                "position_mode": "position_only",
                "synthetic_metadata": True,
                "analysis_ready": False,
            },
        )


def _root_element(snapshot: PageSnapshot) -> DOMElementSummary | None:
    for element in snapshot.elements:
        if element.data_attributes.get("data-chess-fixture") == "local":
            return element
    for element in snapshot.elements:
        if element.element_id == "chess-fixture":
            return element
    return None


def _parse_history(value: str) -> list[str]:
    text = value.strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except ValueError:
        pass
    return [part for part in re.split(r"[\s,]+", text) if part]


def _notation(moves: list[str]) -> str:
    return "uci" if moves and all(_UCI_MOVE.match(move) for move in moves) else "san"


def _as_side(value: str) -> Side | None:
    if value == "white":
        return "white"
    if value == "black":
        return "black"
    return None
