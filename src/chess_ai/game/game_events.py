"""Stable Phase 5 event names and lightweight event construction."""

from __future__ import annotations

from datetime import UTC, datetime


class GameEventName:
    SESSION_STARTED = "session.started"
    SESSION_PAUSED = "session.paused"
    SESSION_RESUMED = "session.resumed"
    SESSION_STOPPING = "session.stopping"
    SESSION_STOPPED = "session.stopped"
    SESSION_ERROR = "session.error"
    SESSION_FINISHED = "session.finished"
    BROWSER_CONNECTED = "session.browser_connected"
    BOARD_DETECTED = "session.board_detected"
    COLOR_DETECTED = "session.color_detected"
    POSITION_OBSERVED = "session.position_observed"
    POSITION_STABILIZED = "session.position_stabilized"
    POSITION_RECONCILED = "session.position_reconciled"
    POSITION_DESYNC = "session.position_desync"
    OPPONENT_MOVE = "session.opponent_move"
    ANALYSIS_STARTED = "session.analysis_started"
    ANALYSIS_COMPLETED = "session.analysis_completed"
    ANALYSIS_FAILED = "session.analysis_failed"
    ANALYSIS_STALE = "session.analysis_stale"
    MOVE_VALIDATED = "session.move_validated"
    AUTHORIZATION_GRANTED = "session.authorization_granted"
    AUTHORIZATION_DENIED = "session.authorization_denied"
    EXECUTION_STARTED = "session.execution_started"
    EXECUTION_FINISHED = "session.execution_finished"
    EXECUTION_UNCERTAIN = "session.execution_uncertain"
    EXECUTION_DUPLICATE_BLOCKED = "session.execution_duplicate_blocked"
    VERIFICATION_SUCCEEDED = "session.verification_succeeded"
    VERIFICATION_FAILED = "session.verification_failed"
    INTERFERENCE_DETECTED = "session.interference_detected"
    RECOVERY_STARTED = "session.recovery_started"
    RECOVERY_FINISHED = "session.recovery_finished"
    EMERGENCY_STOP = "session.emergency_stop"
    GAME_OVER = "session.game_over"
    CHECKPOINT_SAVED = "session.checkpoint_saved"


def make_event(event_type: str, event_id: str | None = None) -> dict[str, object]:
    return {
        "event_type": event_type,
        "timestamp": datetime.now(UTC).isoformat(),
        "event_id": event_id or "",
    }
