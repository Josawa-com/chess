# NEXUS CHESS AI

**Local Chess Intelligence & Browser Observation System** for Windows 11.

NEXUS CHESS AI is a local-only terminal application. It observes a chessboard in
an authorized browser, validates the position with `python-chess`, analyzes it
with a persistent local Stockfish UCI process, and reports actual engine output.
It does **not** execute mouse actions or play autonomously.

> **Current status: Phase 3 — Chess Intelligence & Stockfish Engine.**
> Phase 1 and Phase 2 remain green. Phase 4 has not started.

## Safety and intended use

- Browser observation is read-only.
- Mouse/keyboard automation and move execution remain disabled.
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

## Install

```powershell
uv sync --python 3.12 --group browser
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
  core/      config, lifecycle, events, logging
  safety/    emergency stop, execution guard
  storage/   SQLite
  cli/       Typer/Rich commands and terminal output
tests/
  unit/ integration/ performance/
  fixtures/browser_observer/ fixtures/chess_intelligence/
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
engine tests use a verified local Stockfish binary and are skipped with a reason
when unavailable.

See [Phase 3 test report](docs/PHASE_3_TEST_REPORT.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Stockfish integration](docs/STOCKFISH_INTEGRATION.md)
- [Chess position model](docs/CHESS_POSITION_MODEL.md)
- [Analysis engine](docs/ANALYSIS_ENGINE.md)
- [FEN and PGN](docs/FEN_AND_PGN.md)
- [Chrome integration](docs/CHROME_INTEGRATION.md)
- [Browser observer](docs/BROWSER_OBSERVER.md)
- [Browser security](docs/BROWSER_SECURITY.md)
- [Six-phase roadmap](docs/PROJECT_ROADMAP.md)
- [Phase 3 test report](docs/PHASE_3_TEST_REPORT.md)

## Roadmap

| Phase | Name | Status |
| --- | --- | --- |
| 1 | Foundation & CLI | Complete |
| 2 | Chrome Integration & Browser Observer | Complete |
| 3 | Chess Intelligence & Stockfish | **Complete** |
| 4 | Perception & Mouse Execution | Not started |
| 5 | Autonomous Chess Loop | Not started |
| 6 | Optimization & Release | Not started |

The long-term performance target remains **p95 under 5 seconds** from
opponent-move detection to verified move in Phase 6. Phase 3 only measures local
chess/engine analysis.
