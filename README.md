# NEXUS CHESS AI

**Local Chess Intelligence & Browser Observation System** for Windows 11.

NEXUS CHESS AI 1.1.4 is the Phase 6 hardening release plus a local browser
training board (`chess-ai trainer`).
It composes the Phase 1-5 stack into a bounded autonomous game session:
event-driven observation, stable-position confirmation, reconciliation, persistent
Stockfish selection, legal validation, guarded `SendInput`, post-move verification,
recovery, SQLite session history, diagnostics, benchmarks, and safe stop.
Execution remains limited to explicitly authorized loopback fixtures/sandboxes;
remote targets are observe-only. It does not play autonomously on competitive
human matches.

> **Current status: Phase 6 complete - 1.1.4 RELEASE CANDIDATE.**
> The portable Windows CLI and per-user installer script work. The executable is
> unsigned; a clean Windows VM and 30-minute soak were not available. See
> [`docs/PHASE_6_TEST_REPORT.md`](docs/PHASE_6_TEST_REPORT.md) and
> [`docs/FINAL_PROJECT_REPORT.md`](docs/FINAL_PROJECT_REPORT.md).

## Safety and intended use

- Browser observation is read-only.
- Remote targets default to `OBSERVE_ONLY`; execution is limited to
  `AUTHORIZED_SANDBOX_EXECUTION` on loopback fixtures.
- Mouse execution stays **disabled by default** and requires explicit config,
  loopback origin, fresh calibration, a complete verified FEN, a legal move, the
  execution guard, and no active emergency latch.
- `SESSION PAUSE` holds the loop; `SESSION STOP` ends it. Emergency stop releases
  tracked buttons and latches until reset.
- Engine assistance must only be used on local boards, test environments, or
  platforms/modes that explicitly allow it. Never use it to gain an unfair
  advantage against a human in a competitive game.
- CDP remains loopback-only and uses a dedicated Chrome profile.
- No passwords, cookies, storage, authorization headers, or network traffic are
  read.
- No cloud AI API, web dashboard, or desktop GUI.

## Requirements

- Windows 11
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- `python-chess` (core dependency)
- Google Chrome 136+ for browser integration (tested with 157.0.8103.81)
- Playwright via the `browser` group for Chrome/CDP work
- Local Stockfish binary (tested with official Stockfish 19)
- MSS + OpenCV + NumPy + Pillow via the `perception` group

## Install

Portable release (recommended for end users):

```powershell
# Extract release/NEXUS-CHESS-AI/portable/NEXUS-CHESS-AI-1.0.0.zip
.\chess-ai.exe --version
.\chess-ai.exe doctor
```

Per-user install script:

```powershell
powershell -ExecutionPolicy Bypass -File .\installer\install.ps1 -AddToPath
```

Source install:

```powershell
uv sync --python 3.12 --group browser --group perception
```

`python-chess` is installed by the default sync. Playwright itself is enough;
no Playwright Chromium download is required because NEXUS connects to the
installed Chrome via CDP.

Place Stockfish at:

```text
engines/stockfish/stockfish.exe
```

or configure:

```powershell
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "C:\tools\stockfish\stockfish.exe"
```

Phase 3 selected build and verified SHA-256 details are recorded in
[`engines/stockfish/README.md`](engines/stockfish/README.md). Stockfish is GPLv3;
the binary is not committed.

## Quick start

```powershell
uv run chess-ai engine locate
uv run chess-ai engine status
uv run chess-ai engine test
uv run chess-ai board validate --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
uv run chess-ai analyze --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1" --time 2 --multipv 3
```

Browser-to-chess flow:

```powershell
uv run chess-ai browser launch
# Navigate Chrome to an authorized/local fixture or supported adapter page.
uv run chess-ai board observe
uv run chess-ai board status
uv run chess-ai board fen
uv run chess-ai board reconcile
uv run chess-ai browser stop
```

`board observe` currently supports the local Phase 3 fixture via
`LocalFixtureChessAdapter`. A generic selector is deliberately not assumed to
work on every chess website.

Phase 4 local vision/execution flow:

```powershell
# Terminal 1: local execution fixture (never a public chess site).
uv run python tests/fixtures/chess_execution/server.py --port 8765

# Terminal 2: dedicated headful Chrome is required for real screenshots.
uv run chess-ai perception snapshot
uv run chess-ai perception detect --overlay snapshots\grid.png
uv run chess-ai perception board
uv run chess-ai perception calibrate --orientation white
uv run chess-ai perception validate

# Execution stays disabled unless explicitly enabled for a local fixture.
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "enabled"
uv run chess-ai execution status
uv run chess-ai execution test --target local-fixture --uci e2e4
uv run chess-ai execution verify
uv run chess-ai execution stop
uv run chess-ai execution reset
```

Phase 5 autonomous session flow:

```powershell
# Terminal 1: local fixture.
uv run python tests/fixtures/chess_execution/server.py --port 8765

# Explicit sandbox execution and a dedicated headful Chrome profile.
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "enabled"
uv run chess-ai start --color white --target local-fixture --mode execute `
  --url http://127.0.0.1:8765/index.html --max-cycles 10

# From another terminal:
uv run chess-ai session status
uv run chess-ai session pause
uv run chess-ai session resume
uv run chess-ai session stop
uv run chess-ai session emergency-stop
uv run chess-ai session report
```

### Local training board (1.1.4)

```powershell
chess-ai trainer
chess-ai trainer --color black --time 3
# Accessible from a phone on the same Wi-Fi (token protected):
chess-ai trainer --lan --no-open --port 8766
```

On Ubuntu/Linux, run the source entry point instead of the Windows exe:

```bash
sudo apt install stockfish
./scripts/trainer-linux.sh --no-open --port 8766 --lan
```

Opens a local browser board where **you are always at the top and the bot is at
the bottom**. The bot is local Stockfish 19 at maximum strength. This is a local
practice board; it never connects to chess.com or another competitive site.
The optional `--lan` mode prints a token-protected URL for a phone on the same
Wi-Fi; loopback remains the default.
See [docs/TRAINER.md](docs/TRAINER.md).

### Release quick path (1.0.0)

```powershell
# 1. Install/extract portable
.\chess-ai.exe --version

# 2. Configure (optional)
$env:CHESS_AI_DATA_DIR = "$env:LOCALAPPDATA\NexusChessAI"

# 3. Doctor
.\chess-ai.exe doctor

# 4. Launch dedicated Chrome
.\chess-ai.exe browser launch

# 5. Inspect browser
.\chess-ai.exe browser tabs
.\chess-ai.exe browser inspect --tab <tab-id>

# 6. Analyze a local chess position
.\chess-ai.exe analyze --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

# 7. Authorized sandbox test (local fixture only)
.\chess-ai.exe start --color white --target local-fixture --mode execute `
  --url http://127.0.0.1:8765/index.html --max-cycles 2

# 8. Stop
.\chess-ai.exe session stop
.\chess-ai.exe stop
```

`--mode observe` never analyzes or executes. `--mode analyze` runs Stockfish and
records decisions without clicking. Only `--mode execute` with a loopback target
and an enabled execution configuration may deliver input. The CLI has no
`--force`/policy-bypass option.

## CLI

| Command | Real behaviour |
| --- | --- |
| `chess-ai info` | Identity, phase, component states. |
| `chess-ai doctor` | Lifecycle, SQLite, safety, Chrome/CDP, engine readiness. |
| `chess-ai config show` | Validated settings with secrets redacted. |
| `chess-ai browser ...` | Phase 2 Chrome lifecycle, tabs, inspection, observation. |
| `chess-ai engine status` | Discovery/process state; does not start the engine. |
| `chess-ai engine locate` | Finds, hashes, and PE-validates Stockfish. |
| `chess-ai engine test` | Real UCI handshake, identification, options. |
| `chess-ai engine configure` | Validates Threads/Hash/MultiPV against the engine. |
| `chess-ai board validate --fen` | Validates all FEN fields and legality. |
| `chess-ai board observe` | Reads one browser board via a chess page adapter. |
| `chess-ai board status` | Shows persisted observation and confidence. |
| `chess-ai board fen` | Prints the validated FEN and completeness warning. |
| `chess-ai board reconcile` | Detects desync against stored position. |
| `chess-ai analyze --fen` | Real local Stockfish analysis. |
| `chess-ai analyze --pgn <file>` | Parses/analyzes a PGN file. |
| `chess-ai analyze --file <file>` | Auto-detects FEN or PGN. |
| `chess-ai analyze ... --time/--depth/--nodes/--multipv` | Search limits and 1–3 PV lines. |
| `chess-ai perception status/snapshot/detect/board` | Real MSS capture, OpenCV board detection, piece recognition. |
| `chess-ai perception calibrate/validate` | Persist/verify board calibration with an 8x8 overlay. |
| `chess-ai mouse status/diagnostics` | Mode, guard, cursor, DPI, monitors, managed Chrome window. |
| `chess-ai execution status` | Mode, origin allowlist, calibration, rate limit. |
| `chess-ai execution test --target local-fixture --uci e2e4` | One authorized real `SendInput` move, then verify. |
| `chess-ai execution verify` | Re-observe and compare with the last expected FEN. |
| `chess-ai execution stop/reset` | Emergency latch + guaranteed button release / safe reset. |
| `chess-ai start --color ... --target ... --mode ...` | Start a bounded Phase 5 session on an authorized target. |
| `chess-ai session status/position/history/logs/report` | Persisted session state, FEN, moves, events, and report. |
| `chess-ai session observe/analyze` | Observe the current board or analyze the latest persisted FEN. |
| `chess-ai session pause/resume/stop/emergency-stop` | Cross-process session control and safe emergency stop. |
| `chess-ai trainer` | Local browser practice board vs maximum-strength Stockfish. |
| `chess-ai stop` | Persisted emergency-stop latch. |

Analysis output includes engine identity, FEN, side to move, check state, legal
move count, material balance, White/side-to-move evaluation, best move SAN/UCI, depth,
seldepth, nodes, NPS, elapsed time, principal variation, alternative MultiPV
lines, and threat annotations.

## Configuration

Configuration comes from defaults plus environment variables and optional local
`.env`. Nested variables use `__`.

```powershell
$env:CHESS_AI_ENGINE__THREADS = "2"
$env:CHESS_AI_ENGINE__HASH_MB = "128"
$env:CHESS_AI_ENGINE__MULTIPV = "1"
$env:CHESS_AI_ENGINE__ANALYSIS_TIME_LIMIT_SECONDS = "2.0"
$env:CHESS_AI_ENGINE__EXPECTED_SHA256 = "<optional executable sha256>"
```

Defaults are conservative: 2 threads, 128 MB hash, MultiPV 1, execution disabled.
Unknown fields are rejected. See [`.env.example`](.env.example).

## Project structure

```text
src/chess_ai/
  chess/
    board_state.py, fen_manager.py, position_processor.py
    move_validator.py, game_history.py, game_status.py, notation.py
    board_observation.py, browser_position_adapter.py
    observation_reconciler.py, position_confidence.py, board_store.py
  engine/
    engine_locator.py, engine_manager.py, engine_models.py
    engine_options.py, engine_health.py, stockfish_engine.py
    analysis_manager.py, analysis_models.py
    variation_analyzer.py, threat_analyzer.py, evaluation.py
    analysis_formatter.py
  browser/   Phase 2 CDP, tabs, DOM inspection, MutationObserver
  perception/ Phase 4 MSS capture, OpenCV detection, calibration, recognition
  execution/ Phase 4 guarded SendInput, coordinate mapping, executor/verifier
  game/      Phase 5 state machine, game loop, sessions, monitoring, recovery
  core/      config, lifecycle, events, logging
  safety/    emergency stop, execution guard
  storage/   SQLite
  cli/       Typer/Rich commands and terminal output
tests/
  unit/ integration/ performance/
  fixtures/browser_observer/ fixtures/chess_intelligence/
  fixtures/chess_execution/
docs/
```

## Verification

```powershell
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run pytest tests/performance -q -s
```

Real browser tests use a local HTTP fixture and headless managed Chrome. Real
Phase 4 execution uses a headful managed Chrome window, real MSS capture, and
real Windows `SendInput`, with cursor restoration and guaranteed button release.
When no interactive desktop is available it is reported as BLOCKED (skip), not
substituted with a mock pass. Real engine tests use a verified local Stockfish
binary and are skipped with a reason when unavailable.

See [Phase 6 test report](docs/PHASE_6_TEST_REPORT.md) and
[final project report](docs/FINAL_PROJECT_REPORT.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Game orchestration](docs/GAME_ORCHESTRATION.md)
- [State machine](docs/STATE_MACHINE.md)
- [Autonomous loop](docs/AUTONOMOUS_LOOP.md)
- [Session management](docs/SESSION_MANAGEMENT.md)
- [Recovery and failure handling](docs/RECOVERY_AND_FAILURE_HANDLING.md)
- [Execution authorization](docs/EXECUTION_AUTHORIZATION.md)
- [Stockfish integration](docs/STOCKFISH_INTEGRATION.md)
- [Chess position model](docs/CHESS_POSITION_MODEL.md)
- [Analysis engine](docs/ANALYSIS_ENGINE.md)
- [FEN and PGN](docs/FEN_AND_PGN.md)
- [Chrome integration](docs/CHROME_INTEGRATION.md)
- [Browser observer](docs/BROWSER_OBSERVER.md)
- [Browser security](docs/BROWSER_SECURITY.md)
- [Computer vision](docs/COMPUTER_VISION.md)
- [Board calibration](docs/BOARD_CALIBRATION.md)
- [Piece recognition](docs/PIECE_RECOGNITION.md)
- [Coordinate mapping](docs/COORDINATE_MAPPING.md)
- [Windows mouse automation](docs/WINDOWS_MOUSE_AUTOMATION.md)
- [Execution safety](docs/EXECUTION_SAFETY.md)
- [Six-phase roadmap](docs/PROJECT_ROADMAP.md)
- [Phase 6 test report](docs/PHASE_6_TEST_REPORT.md)
- [Final project report](docs/FINAL_PROJECT_REPORT.md)
- [Installation](docs/INSTALLATION.md)
- [User guide](docs/USER_GUIDE.md)
- [CLI reference](docs/CLI_REFERENCE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Performance report](docs/PERFORMANCE_REPORT.md)
- [Security review](docs/SECURITY_REVIEW.md)
- [Dependency/license audit](docs/DEPENDENCY_LICENSE_AUDIT.md)
- [Training board](docs/TRAINER.md)
- [Release checklist](docs/RELEASE_CHECKLIST.md)
- [Changelog](CHANGELOG.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

## Roadmap

| Phase | Name | Status |
| --- | --- | --- |
| 1 | Foundation & CLI | Complete |
| 2 | Chrome Integration & Browser Observer | Complete |
| 3 | Chess Intelligence & Stockfish | Complete |
| 4 | Perception & Guarded Mouse Execution | Complete |
| 5 | Autonomous Chess Orchestration & Game Loop | Complete |
| 6 | Optimization, Hardening & Windows Release | **Release candidate** |

The measured completed-cycle p95 is **1.85 s** on the tested local fixture
(84/100 execution attempts completed under human desktop interference; 10/10 in
a controlled follow-up). See [PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md).
The release is classified **RELEASE CANDIDATE**, not an unqualified production
release.
