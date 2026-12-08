# Changelog

## 1.1.4 — 2026-12-08

Trainer on Ubuntu/Linux.

### Added

- Standalone `python -m chess_ai.trainer` entry point that avoids the
  Windows-only CLI/perception imports, so the trainer runs on Linux.
- `scripts/trainer-linux.sh` launcher for Ubuntu, with automatic Stockfish
  discovery and a minimal dependency set.
- Cross-platform Stockfish validation: Windows PE, Linux ELF, and macOS Mach-O
  binaries are accepted; Linux `stockfish` in `PATH` is discovered.

### Changed

- Version to 1.1.4. The Windows portable build and commands are unchanged.

## 1.1.3 — 2026-12-08

Trainer access from a phone on the same Wi-Fi.

### Added

- `chess-ai trainer --lan`: explicitly binds the trainer to the local network
  and prints token-protected URLs for phones/tablets.
- Stable per-user access token in `<data_dir>/trainer-token.txt`; `--lan-token`
  can override it. Opening the printed `?token=...` URL stores an HttpOnly cookie.
- Unauthenticated UI/API requests in LAN mode are rejected with `401`.

### Changed

- Version to 1.1.3. Loopback-only remains the default when `--lan` is omitted.

## 1.1.2 — 2026-12-07

Trainer board orientation fix.

### Fixed

- The board is now the player's normal bottom view rotated 180 degrees, instead
  of a vertical mirror. The player's own left/right perspective is preserved, so
  the king/queen and white/black sides no longer look swapped.
- Coordinate labels follow that orientation: White reads files h-a, Black reads
  a-h.

### Changed

- Version to 1.1.2.

## 1.1.1 — 2026-12-07

Trainer UI/UX fixes.

### Fixed

- Board squares no longer deform when pieces occupy a row; the 8x8 grid now
  keeps a strict 1:1 aspect ratio.
- Player move is rendered and animated immediately; the bot reply now runs in a
  separate request instead of appearing after a delay with the player move.
- Layout is fullscreen with no page scroll; the side panel scrolls internally.
- Added file/rank coordinate labels (a-h, 1-8) around all four board edges.
- Added separate history sections for player and bot moves.
- Bot origin square is highlighted green; player origin yellow; last target blue.

### Changed

- Version to 1.1.1.
- Trainer API split into `/api/move` (player move only) and `/api/bot`
  (bot reply).

## 1.1.0 — 2026-12-07

Local browser training board.

### Added

- `chess-ai trainer` command: loopback-only HTTP server serving a browser chess
  board against maximum-strength local Stockfish 19.
- Player always rendered at the top; bot always at the bottom (inverted from the
  usual digital board).
- White/black selection, click-to-move, promotion dropdown, undo, resign,
  new game, engine retry, move history, and engine evaluation/depth display.
- Strict CSP/security headers; no remote chess-site access or mouse automation.
- Unit tests with a fake bot plus real-Stockfish integration tests.

### Changed

- Version to 1.1.0; trainer assets added to the PyInstaller build.


## 1.0.0 — 2026-12-06 (Phase 6)

Reliability, performance, security, packaging, and release hardening.

### Added

- Phase 6 benchmark system (`performance/`):
  - 100-cycle component and live local-fixture benchmark runner;
  - system metadata (CPU/RAM/monitors/Chrome/Stockfish/lock hash);
  - summary statistics: min/mean/median/p90/p95/p99/max/stddev;
  - JSON and CSV evidence output.
- `chess-ai benchmark`, `chess-ai diagnostics`, `chess-ai logs`.
- `chess-ai config validate`.
- `chess-ai database status`, `database verify`, `database backup`.
- Per-thread MSS reuse and capture-resource close.
- SQLite connection lifecycle fix (connections now close deterministically).
- 3-session/100-cycle headless long-run test.
- Browser reconnect/navigation, observer event flood, engine restart, repeated
  emergency-stop stress tests.
- Portable PyInstaller build and per-user PowerShell installer/uninstaller.
- Build manifest, SHA-256 checksums, release notes, install/user/CLI/troubleshooting
  documentation.
- Security review and dependency/license audit.
- Phase 6 initial audit, test report, final project report.

### Changed

- Version/metadata to 1.0.0 / phase 6.
- Session event persistence no longer rewrites the full session record for every
  event; explicit checkpoints remain.
- Post-move verification polls the board within a bounded timeout instead of
  declaring a slow local update a failure immediately.
- Pre-execution board capture retries activation/detection safely.
- Mouse move verification retries idempotent moves before refusing to click.
- Window activation sleep only occurs when Chrome was not already foreground.
- Doctor now includes Windows, perception dependencies, emergency latch, browser
  and Stockfish checks.
- `print_json` emits raw UTF-8 JSON (no Rich wrapping/truncation).

### Fixed

- SQLite connections were not explicitly closed on Windows, causing file locks
  and preventing atomic backup replacement.
- Release metadata still said 0.4.0/Phase 5.
- PyInstaller entry point did not call `main()` under `__main__`.
- Diagnostics/JSON output could be corrupted by Rich console wrapping.
- Benchmark pre-execution validation now reports exact stale reasons.

### Known limitations

- Unsigned executable.
- No clean Windows VM or signed installer validation.
- No 30-minute continuous soak.
- Template PNG font-redistribution caveat.
- Dev-only pytest advisory (PYSEC-2026-1845) not upgraded due pytest-asyncio
  compatibility.
- Real execution attempts during active human desktop use can be interrupted;
  they fail safely without duplicate clicks.

## 0.5.0 — Phase 5

Autonomous chess orchestration and game loop.

## 0.4.0 — Phase 4

Perception and guarded Windows mouse execution.

## 0.3.0 — Phase 3

Chess intelligence and Stockfish analysis.

## 0.2.0 — Phase 2

Chrome/CDP browser observer.

## 0.1.0 — Phase 1

Foundation and CLI.
