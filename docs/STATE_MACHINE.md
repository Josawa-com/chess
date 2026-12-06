# State Machine

`game/state_machine.py` owns the explicit Phase 5 phase map. A transition not in
the map raises `InvalidGameTransition`; there is no wildcard path.

## Phases

IDLE, INITIALIZING, CONNECTING_BROWSER, DETECTING_BOARD, DETECTING_COLOR,
WAITING_FOR_OPPONENT, OBSERVING_POSITION, RECONCILING_POSITION, ANALYZING,
VALIDATING_MOVE, AWAITING_EXECUTION_AUTHORIZATION, EXECUTING,
VERIFYING_EXECUTION, RECOVERING, PAUSED, GAME_FINISHED, ERROR, STOPPING, STOPPED.

## Primary path

```text
IDLE
 -> INITIALIZING
 -> CONNECTING_BROWSER
 -> DETECTING_BOARD
 -> DETECTING_COLOR
 -> OBSERVING_POSITION
 -> RECONCILING_POSITION
 -> ANALYZING
 -> VALIDATING_MOVE
 -> AWAITING_EXECUTION_AUTHORIZATION
 -> EXECUTING
 -> VERIFYING_EXECUTION
 -> WAITING_FOR_OPPONENT
 -> OBSERVING_POSITION ...
 -> GAME_FINISHED
 -> STOPPING
 -> STOPPED
```

`DETECTING_COLOR` may also go directly to `WAITING_FOR_OPPONENT` (local player is
not on move). `RECONCILING_POSITION` may go to `GAME_FINISHED` (terminal FEN) or
`WAITING_FOR_OPPONENT` (not the player's turn). `ANALYZING`/`VALIDATING_MOVE` may
go to `WAITING_FOR_OPPONENT` in observe/analysis-only modes.

## Safety invariants

- No transition from IDLE or observation directly to EXECUTING.
- Execution requires `VALIDATING_MOVE -> AWAITING_EXECUTION_AUTHORIZATION ->
  EXECUTING`. It cannot skip analysis, validation, or authorization.
- `ERROR` only goes to `STOPPING`; `STOPPING` only goes to `STOPPED`.
- `STOPPED` only goes to IDLE for a new session.
- Pause/resume is explicit: Pause is only accepted from active states, and resume
  returns to observation.
- Emergency stop transitions through STOPPING/STOPPED and releases inputs.

## Tests

`tests/unit/test_game_state_machine.py` covers the full success path, illegal
shortcuts, analysis-before-execution, stop, failure, and no-execution-after-stop.
