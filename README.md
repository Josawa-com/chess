# NEXUS CHESS AI

**Local Chess Intelligence & Browser Observation System** for Windows 11.

NEXUS CHESS AI is a local-only terminal application. It is being built in six
phases to observe a chessboard in a browser, understand the position, analyze it
with a local Stockfish engine, and execute moves only where automation is
explicitly permitted.

> **Current status: Phase 1 — Foundation & CLI.** The project does **not** connect
> to Chrome, inspect a live DOM, detect chess pieces, run Stockfish, or move the
> mouse yet. The commands report those limitations honestly.

## Safety and intended use

- **Execution is disabled by default.**
- Phase 1 contains no `SendInput` call and no browser launch.
- The browser profile is a dedicated profile; using the main Chrome profile is
  rejected by configuration validation.
- CDP may only bind to loopback (`127.0.0.1`, `localhost`, or `::1`).
- No passwords, cookies, or credentials belong in configuration or logs.
- Engine assistance must only be used on local boards, test environments, or
  platforms/modes that explicitly allow it. Never use it to gain an unfair
  advantage against a human in a competitive game.
- Local-only by design: no cloud AI API, no web dashboard, no desktop GUI.

## Requirements

- Windows 11
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Google Chrome (optional in Phase 1; only detected, never launched)
- Stockfish binary (optional in Phase 1; only detected, never started)

## Install

```powershell
uv sync --python 3.12
```

Heavy future dependencies are isolated in optional groups and are not installed
by default:

```powershell
# Phase 2
uv sync --group browser

# Phase 3
uv sync --group chess

# Phase 4
uv sync --group perception
```

These groups are declared in `[dependency-groups]` and are not installed by the
default `uv sync`.

## Run the CLI

```powershell
uv run chess-ai --help
uv run chess-ai info
uv run chess-ai doctor
uv run chess-ai config show
uv run chess-ai config show --json
uv run chess-ai browser status
uv run chess-ai engine status
uv run chess-ai stop --reason "manual safety stop"
```

### What each command does in Phase 1

| Command | Real behaviour |
| --- | --- |
| `chess-ai --help` | Lists implemented commands. |
| `chess-ai info` | Shows identity, phase, paths, and honest component states. |
| `chess-ai doctor` | Starts the lifecycle, initializes SQLite, checks safety/configuration, and reports PASS/WARN/FAIL. |
| `chess-ai config show` | Prints validated settings with secret-like keys redacted. |
| `chess-ai browser status` | Checks the configured Chrome path and reports `NOT_CONFIGURED` / `NOT_IMPLEMENTED`; never connects. |
| `chess-ai engine status` | Checks the configured Stockfish path and reports `NOT_CONFIGURED` / `NOT_IMPLEMENTED`; never starts a process. |
| `chess-ai stop` | Writes a real persisted emergency-stop latch under the data directory. |

The `stop` latch is intentionally cross-process: a later long-running app reads
the same file. A malformed latch fails closed.

## Configuration

Configuration comes from defaults plus environment variables (and an optional
local `.env`). Nested variables use `__`:

```powershell
$env:CHESS_AI_DATA_DIR = "$env:LOCALAPPDATA\NexusChessAI"
$env:CHESS_AI_BROWSER__CHROME_EXECUTABLE = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$env:CHESS_AI_BROWSER__DEBUG_HOST = "127.0.0.1"
$env:CHESS_AI_BROWSER__DEBUG_PORT = "9222"
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "$PWD\engines\stockfish\stockfish.exe"
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "disabled"
```

See [`.env.example`](.env.example). Important defaults:

- `execution.mouse_execution_mode = disabled`
- `browser.debug_host = 127.0.0.1`
- `browser.user_data_dir = <data_dir>/chrome-profile`
- main Chrome profile paths are rejected
- `safety.emergency_stop_enabled = true`

Runtime state (SQLite, logs, emergency latch) goes to
`%LOCALAPPDATA%\NexusChessAI` by default. Nothing sensitive is stored by Phase 1.

## Project structure

```text
src/chess_ai/
  main.py, __main__.py, version.py, errors.py, contracts.py, bootstrap.py
  cli/            commands.py, terminal_ui.py, output.py
  core/           config.py, orchestrator.py, state_machine.py, event_bus.py, logging.py
  browser/        chrome_connector.py              (Phase 2 status boundary)
  engine/         stockfish_engine.py              (Phase 3 status boundary)
  execution/      mouse_controller.py              (Phase 4 safe placeholder)
  safety/         emergency_stop.py, execution_guard.py, permission_manager.py
  storage/        database.py
tests/
  unit/           config, lifecycle, events, contracts, safety, architecture
  integration/    startup/shutdown, SQLite, CLI
docs/             architecture, audit, roadmap, phase test report
engines/stockfish/  local engine binaries (not committed)
data/               runtime state marker; real data is git-ignored
scripts/check.ps1   quality gate
```

All major subsystem boundaries are defined as `Protocol` contracts in
[`src/chess_ai/contracts.py`](src/chess_ai/contracts.py):

`BrowserConnector`, `BrowserObserver`, `PageInspector`, `BoardObserver`,
`ChessPositionProcessor`, `ChessEngine`, `MouseController`, `MoveExecutor`, and
`ExecutionVerifier`.

Concrete adapters are injected by
[`src/chess_ai/bootstrap.py`](src/chess_ai/bootstrap.py). Core never imports a
browser, engine, perception, chess, or execution implementation.

## Quality checks

```powershell
uv run ruff check src tests
uv run mypy
uv run pytest -q
```

or:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

The architecture tests parse imports and fail on circular dependencies or
forbidden boundaries (core → engine, engine → mouse, browser → chess rules).

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Reference repository audit](docs/REFERENCE_REPOSITORY_AUDIT.md)
- [Six-phase roadmap](docs/PROJECT_ROADMAP.md)
- [Phase 1 test report](docs/PHASE_1_TEST_REPORT.md)

## Roadmap

| Phase | Name | Status |
| --- | --- | --- |
| 1 | Foundation & CLI | **Complete** |
| 2 | Chrome Integration & Browser Observer | Not started |
| 3 | Chess Intelligence & Stockfish | Not started |
| 4 | Perception & Mouse Execution | Not started |
| 5 | Autonomous Chess Loop | Not started |
| 6 | Optimization & Release | Not started |

The long-term performance target is **p95 under 5 seconds** from opponent-move
detection to a verified system move. This is a Phase 6 test target, not a current
claim.
