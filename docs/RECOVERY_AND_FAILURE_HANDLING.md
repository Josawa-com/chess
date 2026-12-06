# Recovery and Failure Handling

## Failure classes

| Condition | Behaviour |
| --- | --- |
| board not detected | `PositionUnstableError`; pause, record, bounded recovery |
| observation incomplete/desynced | pause; require stable reconciliation; never analyze |
| analysis timeout/crash | `AnalysisFailedError`; record `ANALYSIS_FAILED`; pause/stop cycle; no manual move |
| board changed during analysis | `StaleAnalysisError`; discard result; pause; next cycle must re-observe |
| candidate illegal/stale | validation false; pause |
| execution rejected | no click; report `REJECTED` |
| execution uncertain | no re-click; re-observe/reconcile; expected FEN reached -> recovered success, otherwise pause |
| execution failed/timed out | record status/snapshot; pause; no second click |
| tab/page/zoom/calibration/monitor changed | interference `PAUSE` |
| browser disconnected / engine crash | interference `STOP` |
| emergency latch | release inputs, stop session |
| repeated failures | bounded `max_recoveries`; then `ERROR`/stop |

## Human interference

`InterferenceDetector` compares the session baseline with current tab, URL,
viewport/zoom, calibration, monitor, browser/engine health, position ID, and
(expected vs actual) cursor during execution.

- `WARNING`: record only (e.g. cursor moved away during execution).
- `PAUSE`: pause and require fresh observation/reconciliation.
- `STOP`: stop safely.

A manual board change is classified as `USER_INTERACTION`; the orchestrator pauses
and never treats it as a system move. Resume is accepted only after a stable,
valid position is re-established.

## Bounded recovery

`RecoveryManager` increments attempts on failures/interference. It returns
`RESYNC`, `PAUSE`, `CONTINUE`, or `STOP`; once `max_recoveries` is exceeded it
stops. There is no infinite retry loop.

## Checkpoints and shutdown

Checkpoints are written after session creation and each accepted move. Shutdown:

1. releases mouse buttons,
2. stops the DOM observer,
3. closes Stockfish if configured,
4. disconnects/stops owned Chrome,
5. saves the final record/checkpoint/status,
6. releases the target lock,
7. clears the control signal.

Emergency stop is never reset automatically. `chess-ai execution reset` (or
`session emergency-stop` followed by the explicit reset path) is required.
