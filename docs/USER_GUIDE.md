# User Guide — NEXUS CHESS AI 1.0.0

NEXUS CHESS AI is a local Windows terminal application for:

- observing a chessboard in an authorized browser tab;
- reconstructing/validating the current FEN with `python-chess`;
- analyzing positions with local Stockfish;
- recognizing the board from real screenshots (MSS/OpenCV);
- executing verified moves only on an explicitly authorized local fixture/sandbox;
- running a bounded autonomous session with pause/resume/stop, recovery, and
  persisted history.

It is **not** a GUI, cloud service, chess engine, or remote automation service.

## First run

```powershell
chess-ai --version
chess-ai doctor
chess-ai config show
```

`doctor` checks Python/Windows, perception dependencies, Chrome, Stockfish,
SQLite, safety latch, execution mode, and browser/engine readiness. Warnings do
not fail the command; FAIL checks do.

## Safe defaults

- `mouse_execution_mode=disabled`
- `game.mode=observe_only`
- remote targets are observe-only
- execution requires loopback/local-fixture authorization
- emergency latch blocks all input
- no policy/captcha/anti-cheat bypass exists

## Browser observation

```powershell
chess-ai browser launch
chess-ai browser status
chess-ai browser tabs
chess-ai browser inspect --tab <id>
chess-ai browser observe --tab <id>
```

Use a dedicated Chrome profile. `browser stop` stops only managed Chrome, never
an attached user-owned Chrome.

## Local board perception (Phase 4)

```powershell
chess-ai perception status
chess-ai perception snapshot --output snapshots\screen.png
chess-ai perception detect --overlay snapshots\grid.png
chess-ai perception board
chess-ai perception calibrate --orientation white
chess-ai perception validate
```

Calibration must match the monitor, screenshot resolution, viewport/DPI, and
board bbox. A stale calibration blocks execution.

## Analysis (Phase 3)

```powershell
chess-ai board validate --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
chess-ai analyze --fen "..." --time 2 --multipv 3
chess-ai analyze --pgn game.pgn
```

The engine process is reused within a command/manager, never started per move.

## Local fixture sessions (Phase 5)

Recommended workflow:

```powershell
# Terminal 1: loopback fixture only.
uv run python tests/fixtures/chess_execution/server.py --port 8765

# Terminal 2: explicit sandbox execution.
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "enabled"
chess-ai start --color white --target local-fixture --mode execute `
  --url http://127.0.0.1:8765/index.html --max-cycles 10
```

Modes:

| Mode | Behavior |
| --- | --- |
| `observe` | observe only; no analysis/input |
| `analyze` | Stockfish analysis and decision records; no input |
| `execute` | authorized local-fixture analysis + mouse + verification |

Session control from another terminal:

```powershell
chess-ai session status
chess-ai session pause
chess-ai session resume
chess-ai session stop
chess-ai session emergency-stop
```

Inspect persisted history:

```powershell
chess-ai session position
chess-ai session history
chess-ai session logs
chess-ai session report
```

## Color and turn behavior

- Explicit `--color white|black` wins.
- `auto` uses verified board orientation, never king/queen position.
- Ambiguous orientation requires explicit configuration.
- A player only moves when the validated FEN says it is their turn.
- In-progress FENs are preserved, never reset to the start position.

## Execution behavior

A move is delivered only after: legal validation, position ID/FEN match, loopback
origin/tab/process match, fresh calibration, guard pass, clear emergency latch,
and a single-flight idempotency reservation. Post-move FEN/history is verified.
Uncertain clicks are re-observed, never blindly repeated.

## Database tools

```powershell
chess-ai database status
chess-ai database verify
chess-ai database backup --output D:\backups\chess-ai.db
```

Backups are integrity-checked. There is intentionally no automatic restore
command that could overwrite live data.

## Diagnostics and benchmarks

```powershell
chess-ai diagnostics
chess-ai logs --lines 100
chess-ai benchmark --cycles 100 --no-live
chess-ai benchmark --cycles 10 --execute --live
```

Live benchmark uses the local fixture and real Chrome/Stockfish. Do not run live
mouse benchmarks while using the desktop; they can move the physical cursor.

## Safety

`chess-ai stop` engages the persisted emergency latch. `session emergency-stop`
stops the active session and releases mouse buttons. The latch is never cleared
automatically.
