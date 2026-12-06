# CLI Reference — NEXUS CHESS AI 1.0.0

All commands below are connected to real implementations. There are no fake
success-only commands. Run `chess-ai <command> --help` for exact options.

## Identity and health

| Command | Real behavior |
| --- | --- |
| `chess-ai --version` | Print version/phase. |
| `chess-ai info` | Application identity, component states, execution mode. |
| `chess-ai doctor` | Python/Windows, perception dependencies, Chrome, Stockfish, SQLite, safety, browser/engine readiness. |
| `chess-ai diagnostics` | Privacy-safe JSON bundle: version, OS, data/log paths, DB health, monitors, Chrome/Stockfish, execution/game mode, latch. |
| `chess-ai logs --lines N` | Tail the structured application log. |

## Configuration

| Command | Real behavior |
| --- | --- |
| `chess-ai config show` | Resolved config with secret-like keys redacted. |
| `chess-ai config validate` | Validate environment/config and report data/database paths. |

## Database

| Command | Real behavior |
| --- | --- |
| `chess-ai database status [--json]` | Schema version, integrity, size, row counts. |
| `chess-ai database verify` | SQLite integrity/schema check; non-zero on failure. |
| `chess-ai database backup --output PATH` | Integrity-checked SQLite backup. No restore command. |

## Browser

| Command | Real behavior |
| --- | --- |
| `chess-ai browser launch` | Launch dedicated managed Chrome. |
| `chess-ai browser status` | Managed/attached ownership and CDP state. |
| `chess-ai browser tabs` | Enumerate tabs with stable CDP ids. |
| `chess-ai browser stop` | Stop only managed Chrome. |
| `chess-ai browser inspect --tab ID` | Bounded page/DOM snapshot. |
| `chess-ai browser observe --tab ID` | Real observer stats/events. |

## Chess and engine

| Command | Real behavior |
| --- | --- |
| `chess-ai board validate --fen FEN` | Validate all FEN fields/legality. |
| `chess-ai board observe/status/fen/reconcile` | Browser board observation and reconciliation. |
| `chess-ai engine status/locate/test/configure` | Discovery, PE/hash validation, real UCI handshake/options. |
| `chess-ai analyze --fen/--pgn/--file` | Real local Stockfish analysis. |

## Perception

| Command | Real behavior |
| --- | --- |
| `chess-ai perception status` | Monitors, theme, thresholds, calibration. |
| `chess-ai perception snapshot` | Real MSS screenshot. |
| `chess-ai perception detect` | OpenCV board detection + optional grid overlay. |
| `chess-ai perception board` | Detection + 64-square template recognition. |
| `chess-ai perception calibrate` | Persist board/monitor/DPI/viewport calibration. |
| `chess-ai perception validate` | Recapture and prove calibration freshness. |

## Execution (local fixture only)

| Command | Real behavior |
| --- | --- |
| `chess-ai execution status` | Mode, guard, allowlist, calibration, rate limit. |
| `chess-ai execution test --uci e2e4` | One authorized real SendInput move + verification. |
| `chess-ai execution verify` | Re-observe and compare with last expected FEN. |
| `chess-ai execution stop/reset` | Emergency latch + button release / safe reset. |
| `chess-ai mouse status/diagnostics` | DPI, cursor, monitors, managed Chrome window mapping. |

## Sessions

| Command | Real behavior |
| --- | --- |
| `chess-ai start --color ... --target ... --mode ... --url ...` | Start bounded game session (observe/analyze/execute). |
| `chess-ai session status` | Latest persisted session record. |
| `chess-ai session position` | Latest FEN, side, position ID, ply. |
| `chess-ai session history` | Persisted move rows. |
| `chess-ai session logs` | Persisted session events. |
| `chess-ai session report` | Record + moves + events. |
| `chess-ai session observe` | Observe current board through adapter. |
| `chess-ai session analyze` | Stockfish analysis of latest persisted FEN. |
| `chess-ai session pause/resume/stop` | Cross-process control file; no global hook. |
| `chess-ai session emergency-stop` | Latch + stop + release tracked buttons. |

## Performance

| Command | Real behavior |
| --- | --- |
| `chess-ai benchmark --cycles N --no-live` | Synthetic component benchmark; saves JSON/CSV. |
| `chess-ai benchmark --cycles N --execute --live` | Local fixture + Chrome + Stockfish + real authorized mouse pipeline. |

## Exit codes

- `0`: success.
- `1`: operation/health/verification failure.
- `2`: invalid configuration, denied execution, or blocked target.
- `130`: user interrupt, gracefully stopped.
