# Execution Safety

Phase 4 can execute one move, only on an explicitly authorized loopback fixture.
It cannot choose moves, start an autonomous loop, or play on a remote site. Phase
5 is intentionally not started.

## Layers

Every move must pass all of the following. A failure is a rejection with an
explicit code; it never becomes a silent success.

1. **Configuration**: `mouse_execution_mode` must be `enabled`. Default is
   `disabled`. `dry_run` never authorizes real system input.
2. **Central guard**: emergency-stop latch clear, phase >= 4, `EXECUTE_MOUSE`
   permission granted.
3. **Loopback origin**: target host must be `127.0.0.1`, `localhost`, or `::1`,
   and match the configured allowlist (including port when specified). Remote
   origins are `remote_origin_observe_only`.
4. **Current origin and tab**: the live page origin and tab id must both match
   the authorization.
5. **Authorization object**: target id must match, reason must be non-empty, and
   `expires_at` must still be valid (`authorization_ttl_seconds`, default 60 s).
6. **Browser process**: when both sides provide a PID, it must match.
7. **Calibration**: the observation must reference the same calibration id, the
   calibration must load, and fresh validation must have no stale reasons.
8. **Observation completeness**: completeness must be `COMPLETE`,
   `analysis_ready` true, FEN present, and the requested FEN must equal the
   observed FEN. Incomplete, low-confidence, or desynchronized positions cannot
   reach execution.
9. **Legal move**: `python-chess` must accept the UCI move in the supplied FEN;
   source/destination squares must match the UCI; expected FEN after the move
   must equal the legal result; promotion requires a mapped promotion widget.
10. **Coordinates**: source, destination, and optional promotion point must be
    inside the selected monitor and inside the validated board mapping.
11. **Rate limit**: `max_actions_per_minute` (default 30) caps authorized
    actions. Only allowed attempts consume budget.
12. **Audit**: every result/rejection is appended to a JSONL audit file with
    timestamp, target, authorization id, move, status, and verification flags.
13. **Release guarantee**: button-down paths use `try/finally`, the executor's
    finalizer calls `release_all()`, and the backend only releases buttons it
    actually pressed.
14. **Post-move verification**: re-observe the board; compare exact FEN and
    piece state. `SUCCESS` requires `verified=True`. Mismatch is
    `POSITION_CHANGED`; missing/incomplete observation is `UNCERTAIN`; timeout
    is `TIMEOUT`; delivery failure is `FAILED`.

## Emergency stop

`chess-ai execution stop`:

- engages the persisted emergency-stop latch,
- releases all tracked mouse buttons immediately,
- reports pressed buttons.

`chess-ai execution reset`:

- releases buttons first,
- refuses to clear the latch if any button remains pressed,
- clears the latch only when safe.

## Non-goals

- No autonomous or continuous play.
- No remote-origin execution.
- No move selection, evaluation, or strategy logic in the execution package.
- No mouse input when the fixture is not verified.
- No claim of success without post-move verification.
