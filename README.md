# NEXUS CHESS AI

**Local Chess Intelligence & Browser Observation System** for Windows 11.

NEXUS CHESS AI is a local-only terminal application. It is being built in six
phases to observe a chessboard in a browser, understand the position, analyze it
with a local Stockfish engine, and execute moves only where automation is
explicitly permitted.

> **Current status: Phase 2 — Chrome Integration & Browser Observer.**
> Managed Chrome, Playwright CDP attachment, tab enumeration, bounded page/DOM
> inspection, and real-time MutationObserver events are implemented and tested.
> Chess reasoning, Stockfish, computer vision, and mouse input are **not**
> implemented yet.

## Safety and intended use

- Read-only browser observation. Phase 2 never clicks, fills, submits, types, or
  executes JavaScript that modifies the user's page.
- Execution of chess moves remains disabled.
- A dedicated Chrome profile is mandatory:
  `%LOCALAPPDATA%\NexusChess\ChromeProfile`.
- CDP binds to loopback only (`127.0.0.1`).
- Managed Chrome is stopped only when NEXUS CHESS AI owns that exact PID.
- Attached external Chrome is disconnected, never terminated.
- Passwords, cookies, storage, authorization headers, form values, and network
  traffic are not read or stored.
- Engine assistance must only be used on local boards, test environments, or
  platforms/modes that explicitly allow it. Never use it to gain an unfair
  advantage against a human in a competitive game.
- No cloud AI API, web dashboard, or desktop GUI.

## Requirements

- Windows 11
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Google Chrome 136+ recommended (Chrome 157 tested)
- Playwright (installed through the `browser` dependency group)
- Stockfish binary (optional; Phase 3)

## Install

Base project:

```powershell
uv sync --python 3.12
```

Phase 2 browser integration:

```powershell
uv sync --group browser
```

No Playwright Chromium download is required: NEXUS connects to the installed
Google Chrome executable over CDP. Optional later groups:

```powershell
uv sync --group chess
uv sync --group perception
```

## Quick start

```powershell
uv run chess-ai browser launch
uv run chess-ai browser status
uv run chess-ai browser tabs
uv run chess-ai browser inspect
uv run chess-ai browser observe --seconds 30
uv run chess-ai browser stop
```

`browser observe` prints a live Rich monitor with page identity, bounded mutation
events, queue/drop counters, and `VISUAL_INSPECTION_REQUIRED` for canvas boards.
Press `Ctrl+C` to stop observing. Chrome is left running; use `browser stop` to
terminate the managed instance.

## CLI

| Command | Real behaviour |
| --- | --- |
| `chess-ai info` | Identity, phase, paths, component states. |
| `chess-ai doctor` | Real lifecycle, SQLite, safety, Chrome/CDP readiness. |
| `chess-ai config show [--json]` | Validated settings with secret-like keys redacted. |
| `chess-ai browser launch` | Launch dedicated Chrome, verify CDP, list tabs. |
| `chess-ai browser status [--json]` | Ownership, PID, endpoint, reachability, profile, selected tab. |
| `chess-ai browser disconnect` | Close Playwright/CDP; never kill Chrome. |
| `chess-ai browser stop` | Terminate only the owned Chrome process tree. |
| `chess-ai browser tabs [--json]` | Stable CDP target IDs, URL, title, loading/selected state. |
| `chess-ai browser select --tab <id>` | Persist a stable observation target without focusing it. |
| `chess-ai browser inspect [--tab <id>]` | Metadata, structure, UI elements, canvas/visual warning. |
| `chess-ai browser observe [--seconds N]` | Live MutationObserver output. |
| `chess-ai browser observe --stats` | Last-known observer statistics from a separate process. |
| `chess-ai browser observe --stop` | Request a running observer to stop. |
| `chess-ai engine status` | Honest Stockfish configuration state; no engine launch. |
| `chess-ai stop` | Emergency-stop latch. |

If Chrome or the new browser group is missing, the CLI returns an actionable
error rather than simulated success.

## Chrome discovery

Chrome is found from:

1. `CHESS_AI_BROWSER__CHROME_EXECUTABLE`
2. `%ProgramFiles%\Google\Chrome\Application\chrome.exe`
3. `%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe`
4. `%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe`
5. Windows `App Paths\chrome.exe` registry entries
6. `chrome.exe` on `PATH`

## Configuration

Configuration comes from defaults plus environment variables (and an optional
local `.env`). Nested variables use `__`:

```powershell
$env:CHESS_AI_DATA_DIR = "$env:LOCALAPPDATA\NexusChessAI"
$env:CHESS_AI_BROWSER__CHROME_EXECUTABLE = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$env:CHESS_AI_BROWSER__DEBUG_HOST = "127.0.0.1"
$env:CHESS_AI_BROWSER__DEBUG_PORT = "9222"
$env:CHESS_AI_BROWSER__USER_DATA_DIR = "$env:LOCALAPPDATA\NexusChess\ChromeProfile"
$env:CHESS_AI_BROWSER__HEADLESS = "false"
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "$PWD\engines\stockfish\stockfish.exe"
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "disabled"
```

Important defaults:

- execution disabled;
- CDP host loopback only;
- dedicated Chrome profile, never the main Chrome profile;
- headful Chrome (set `HEADLESS=true` for automation);
- read-only, bounded observation settings.

See [`.env.example`](.env.example).

## Project structure

```text
src/chess_ai/
  contracts.py, bootstrap.py, errors.py, version.py
  cli/            commands.py, output.py, terminal_ui.py
  core/           config.py, orchestrator.py, state_machine.py, event_bus.py, logging.py
  browser/
    chrome_connector.py, cdp_manager.py, browser_process.py, browser_registry.py
    tab_manager.py, page_inspector.py, privacy.py, browser_models.py
    dom_observer.py, mutation_monitor.py, observer_models.py, observer_control.py
    observer_output.py
  engine/         stockfish_engine.py              (Phase 3 boundary)
  execution/      mouse_controller.py              (Phase 4 safe placeholder)
  safety/         emergency_stop.py, execution_guard.py, permission_manager.py
  storage/        database.py
tests/
  unit/ integration/ performance/
  fixtures/browser_observer/
docs/
engines/stockfish/
scripts/check.ps1
```

## Verification

```powershell
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run pytest tests/performance -q -s
```

The real browser tests use a local HTTP fixture bound to `127.0.0.1`, a dedicated
temporary Chrome profile, and headless Chrome. They are skipped when Chrome or
Playwright is unavailable, with the reason recorded by pytest.

See [Phase 2 test report](docs/PHASE_2_TEST_REPORT.md) for actual evidence.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Chrome integration](docs/CHROME_INTEGRATION.md)
- [Browser observer](docs/BROWSER_OBSERVER.md)
- [Browser security](docs/BROWSER_SECURITY.md)
- [Reference repository audit](docs/REFERENCE_REPOSITORY_AUDIT.md)
- [Six-phase roadmap](docs/PROJECT_ROADMAP.md)
- [Phase 2 test report](docs/PHASE_2_TEST_REPORT.md)

## Roadmap

| Phase | Name | Status |
| --- | --- | --- |
| 1 | Foundation & CLI | **Complete** |
| 2 | Chrome Integration & Browser Observer | **Complete** |
| 3 | Chess Intelligence & Stockfish | Not started |
| 4 | Perception & Mouse Execution | Not started |
| 5 | Autonomous Chess Loop | Not started |
| 6 | Optimization & Release | Not started |

The long-term performance target is **p95 under 5 seconds** from opponent-move
detection to a verified system move. This remains a Phase 6 test target, not a
current claim.
