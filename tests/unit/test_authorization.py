"""Explicit execution authorization, origin checks, and audit tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from chess_ai.chess.board_observation import BoardObservation, ObservationCompleteness
from chess_ai.core.config import Settings
from chess_ai.execution.authorization import (
    ExecutionAuditor,
    ExecutionAuthorizer,
    ExecutionRateLimiter,
    issue_local_authorization,
)
from chess_ai.execution.mouse_models import ExecutionAuthorization, ExecutionTarget
from chess_ai.perception.calibration_models import (
    CalibrationState,
    CalibrationValidation,
)
from chess_ai.safety.emergency_stop import EmergencyStop
from chess_ai.safety.execution_guard import ExecutionGuard

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
ORIGIN = "http://127.0.0.1:8765"


def _settings(tmp_path: Path, mode: str = "enabled") -> Settings:
    return Settings.model_validate(
        {
            "data_dir": tmp_path / "data",
            "execution": {"mouse_execution_mode": mode},
        }
    )


def _guard(settings: Settings) -> ExecutionGuard:
    return ExecutionGuard(settings, EmergencyStop(settings.emergency_stop_path))


def _target() -> ExecutionTarget:
    return ExecutionTarget(
        target_id="local-fixture",
        origin=ORIGIN,
        tab_id="tab-1",
        process_id=4242,
    )


def _observation(**updates: object) -> BoardObservation:
    base = BoardObservation(
        source_tab_id="tab-1",
        source_url=ORIGIN + "/index.html",
        current_fen=START_FEN,
        board_orientation="white",
        observation_confidence=0.99,
        observation_completeness=ObservationCompleteness.COMPLETE,
        source_type="DOM",
        calibration_id="cal_x",
    )
    return base.model_copy(update=updates)


def _validation(valid: bool = True) -> CalibrationValidation:
    return CalibrationValidation(
        valid=valid,
        state=CalibrationState.ACTIVE if valid else CalibrationState.STALE,
        reasons=() if valid else ("board_position_or_size_changed",),
    )


def _authorize(
    authorizer: ExecutionAuthorizer,
    *,
    target: ExecutionTarget | None = None,
    authorization: ExecutionAuthorization | None = None,
    observation: BoardObservation | None = None,
    validation: CalibrationValidation | None = None,
    current_origin: str = ORIGIN,
    current_tab_id: str = "tab-1",
    requested_fen: str = START_FEN,
    process_id: int | None = 4242,
    now: datetime | None = None,
):
    execution_target = target or _target()
    return authorizer.authorize(
        target=execution_target,
        authorization=authorization
        or issue_local_authorization(execution_target),
        calibration_id="cal_x",
        calibration_validation=validation or _validation(),
        observation=observation or _observation(),
        current_origin=current_origin,
        current_tab_id=current_tab_id,
        requested_fen=requested_fen,
        process_id=process_id,
        now=now,
    )


def test_valid_local_authorization_is_allowed(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer)
    assert decision.allowed is True
    assert decision.code == "allowed"
    assert decision.origin_scope == "local"


def test_disabled_execution_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path, mode="disabled")
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer)
    assert decision.allowed is False
    assert decision.code == "execution_disabled"


def test_dry_run_is_not_a_system_input_authorization(tmp_path: Path) -> None:
    settings = _settings(tmp_path, mode="dry_run")
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer)
    assert decision.allowed is False
    assert decision.code == "execution_disabled"


def test_remote_origin_is_observe_only(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    remote = ExecutionTarget(
        target_id="remote",
        origin="https://example.com",
        tab_id="tab-1",
    )
    decision = _authorize(
        authorizer,
        target=remote,
        authorization=issue_local_authorization(remote),
        current_origin=remote.origin,
    )
    assert decision.allowed is False
    assert decision.code == "remote_origin_observe_only"
    assert decision.origin_scope == "remote"


def test_origin_change_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer, current_origin="http://127.0.0.1:9999")
    assert decision.allowed is False
    assert decision.code == "origin_changed"


def test_tab_change_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer, current_tab_id="tab-2")
    assert decision.code == "tab_changed"


def test_expired_authorization_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    target = _target()
    expired = issue_local_authorization(target).model_copy(
        update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
    )
    decision = _authorize(authorizer, target=target, authorization=expired)
    assert decision.allowed is False
    assert decision.code == "authorization_expired"


def test_authorization_for_another_target_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    target = _target()
    other = issue_local_authorization(target).model_copy(
        update={"target_id": "another-fixture"}
    )
    decision = _authorize(authorizer, target=target, authorization=other)
    assert decision.code == "authorization_mismatch"


def test_process_change_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer, process_id=9999)
    assert decision.code == "process_changed"


def test_observation_from_another_calibration_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(
        authorizer,
        observation=_observation(calibration_id="cal_other"),
    )
    assert decision.code == "calibration_mismatch"


def test_stale_calibration_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer, validation=_validation(valid=False))
    assert decision.code == "calibration_stale"


@pytest.mark.parametrize(
    "observation",
    [
        _observation(observation_completeness=ObservationCompleteness.INCOMPLETE),
        _observation(observation_completeness=ObservationCompleteness.POSITION_DESYNC),
        _observation(observation_confidence=0.4),
        _observation(current_fen=None),
    ],
)
def test_unverified_observation_is_denied(
    tmp_path: Path,
    observation: BoardObservation,
) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(authorizer, observation=observation)
    assert decision.allowed is False
    assert decision.code in {"observation_not_verified", "position_changed"}


def test_position_change_since_analysis_is_denied(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    authorizer = ExecutionAuthorizer(settings.execution, _guard(settings))
    decision = _authorize(
        authorizer,
        requested_fen=START_FEN.replace(" w ", " b "),
    )
    assert decision.allowed is False
    assert decision.code == "position_changed"


def test_emergency_stop_blocks_authorization(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    emergency = EmergencyStop(settings.emergency_stop_path)
    emergency.engage("test")
    authorizer = ExecutionAuthorizer(
        settings.execution,
        ExecutionGuard(settings, emergency),
    )
    decision = _authorize(authorizer)
    assert decision.allowed is False
    assert decision.code == "emergency_stop_active"


def test_rate_limiter_enforces_the_per_minute_cap() -> None:
    limiter = ExecutionRateLimiter(2)
    assert limiter.allow(1000.0) is True
    assert limiter.allow(1000.1) is True
    assert limiter.allow(1000.2) is False
    assert limiter.allow(1061.0) is True


def test_authorization_ttl_is_bounded_by_configuration(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    target = _target()
    authorization = issue_local_authorization(
        target,
        ttl_seconds=settings.execution.authorization_ttl_seconds,
    )
    now = datetime.now(UTC)
    assert authorization.is_valid_at(now) is True
    assert authorization.is_valid_at(now + timedelta(seconds=61)) is False


def test_auditor_appends_json_lines(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    auditor = ExecutionAuditor(path)
    auditor.record({"event": "one", "value": 1})
    auditor.record({"event": "two", "value": 2})
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    entries = [json.loads(line) for line in lines]
    assert entries[0]["event"] == "one"
    assert entries[1]["value"] == 2
    assert "timestamp" in entries[0]


def test_issue_local_authorization_marks_local_only() -> None:
    authorization = issue_local_authorization(_target())
    assert authorization.local_only is True
    assert authorization.origin == ORIGIN
    assert authorization.tab_id == "tab-1"
