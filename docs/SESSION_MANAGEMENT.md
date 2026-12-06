# Session Management

## Session identity

Each session gets a local `game_<id>` record with: start/update times, status,
phase, mode, target, origin, tab, requested/resolved color, initial/current FEN,
position ID, ply, move count, opponent/executed moves, termination reason,
last event/error, recovery count, cycle/analysis/execution counts, cycle metrics,
warnings, and metadata.

## Single active session

`SessionRegistry` uses `data_dir/session.lock` and `active-session.json`.

- A live PID owning a lock for another session raises `SessionConflictError`.
- A stale/dead PID lock is removed and recovered.
- Release only succeeds for the owning session ID.
- In-process `asyncio.Lock`s separately serialize analysis and execution.

## Cross-process control

`SessionControl` writes `session-control.json` atomically with an action
(`PAUSE`, `RESUME`, `STOP`), session ID, reason, and timestamp. The running
orchestrator polls this file at each loop boundary and while waiting for the
opponent. No global keyboard hook and no network control channel are used.

CLI:

```powershell
chess-ai session pause
chess-ai session resume
chess-ai session stop
chess-ai session emergency-stop
```

`PAUSE` holds the loop. `STOP` ends the session. `emergency-stop` also engages
the persisted safety latch and releases tracked mouse buttons.

## Persistence

`Storage` (SQLite) now has:

- `game_sessions` (upserted JSON record),
- `game_events` (typed event log),
- `game_moves` (ply, UCI, SAN, position ID, result, payload).

`SessionManager` writes records/moves/events and per-session checkpoints under
`data_dir/session-checkpoints/`.

The CLI reads the latest record, moves, and events for:

```powershell
chess-ai session status
chess-ai session position
chess-ai session history
chess-ai session logs
chess-ai session report
```

No cookies, passwords, tokens, login state, or unrelated page data are stored.
