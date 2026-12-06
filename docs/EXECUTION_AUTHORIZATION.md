# Execution Authorization

Phase 5 prioritizes fair play and target restrictions. The existence of CDP does
not imply permission to automate a site.

## Allowed execution scope

Execution is allowed only when all are true:

1. session mode is `AUTHORIZED_SANDBOX_EXECUTION`;
2. target is `local-fixture` (or an explicitly configured sandbox target);
3. current origin is loopback (`127.0.0.1`, `localhost`, `::1`);
4. `ExecutionSettings.mouse_execution_mode == "enabled"`;
5. origin appears in the configured allowlist;
6. execution guard passes;
7. emergency latch is clear;
8. calibration is fresh;
9. observation is complete, analysis-ready, and matches the analyzed FEN;
10. the move is legal and the target tab/process still match.

Remote/competitive-human targets are not executable. There is no `--force`,
`--bypass-policy`, or similar flag.

## Pre-execution revalidation

`GameOrchestrator.execute()` revalidates:

- mode/origin loopback,
- no prior execution for this position,
- guard/emergency,
- fresh screen capture/detection/calibration validation,
- current target tab/process/window,
- legal UCI move and expected FEN,
- optional promotion widget is mapped and inside the monitor.

Then `MoveExecutor` rechecks the authorizer, calibration id, observation
completeness, origin/tab/process, coordinates, and rate limit. Any failure is a
rejection before a click.

## Post-execution

`ExecutionVerifier`/orchestrator require the expected post-move FEN and move
history. `SUCCESS` means delivered and verified. `UNCERTAIN` is re-observed and
never re-clicked. A duplicate position/move idempotency key is blocked.

## Modes versus targets

| Mode | Local fixture | Remote target |
| --- | --- | --- |
| OBSERVE_ONLY | allowed | default |
| ANALYSIS_ONLY | allowed | allowed (analysis only) |
| AUTHORIZED_SANDBOX_EXECUTION | allowed | rejected |

## Tests

`tests/unit/test_game_orchestrator_security.py` proves analysis-only and remote
origins cannot execute. `tests/integration/test_phase5_real_game_loop.py` proves
authorized local white/black flows execute and verify real moves.
