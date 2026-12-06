"""Move idempotency keys and a single-flight pending action registry."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from chess_ai.errors import DuplicateActionError
from chess_ai.game.game_models import ExecutionAttempt


def idempotency_key(session_id: str, position_id: str, move_uci: str) -> str:
    return f"{session_id}:{position_id}:{move_uci}"


class PendingActionRegistry:
    """Reserve a move before clicking; never re-click an uncertain attempt."""

    def __init__(self) -> None:
        self._actions: dict[str, ExecutionAttempt] = {}
        self._lock = asyncio.Lock()

    async def reserve(self, attempt: ExecutionAttempt) -> None:
        async with self._lock:
            existing = self._actions.get(attempt.idempotency_key)
            if existing is not None and existing.status in {
                "EXECUTING",
                "SUCCESS",
                "UNCERTAIN",
            }:
                raise DuplicateActionError(
                    "this move was already reserved for the position",
                    details={
                        "key": attempt.idempotency_key,
                        "status": existing.status,
                    },
                )
            self._actions[attempt.idempotency_key] = attempt

    async def finish(
        self,
        key: str,
        *,
        status: str,
        delivered: bool,
        verified: bool,
        detail: str = "",
    ) -> ExecutionAttempt | None:
        async with self._lock:
            attempt = self._actions.get(key)
            if attempt is None:
                return None
            updated = attempt.model_copy(
                update={
                    "status": status,
                    "delivered": delivered,
                    "verified": verified,
                    "detail": detail,
                    "finished_at": datetime.now(UTC),
                }
            )
            self._actions[key] = updated
            return updated

    def get(self, key: str) -> ExecutionAttempt | None:
        return self._actions.get(key)

    def all(self) -> tuple[ExecutionAttempt, ...]:
        return tuple(self._actions.values())
