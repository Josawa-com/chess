# Final Project Report - NEXUS CHESS AI 1.1.0

> **1.1.0 addendum:** adds the local browser training board (`chess-ai trainer`),
> player at top/bot at bottom, maximum-strength Stockfish. The 1.0.0 release-candidate
> findings below remain applicable; trainer details are in `docs/TRAINER.md`.


Date: 2026-12-06  
Final release status: **RELEASE CANDIDATE**  
Phase status: **Phase 6 complete; no Phase 7 started**

## 1. Project summary

NEXUS CHESS AI is a local Windows 11 terminal-only chess intelligence and
browser-observation application. It observes an authorized browser board,
validates positions with `python-chess`, analyzes with persistent local Stockfish,
recognizes the board from real screenshots, executes verified moves only on
explicitly authorized local fixtures/sandboxes, and runs bounded autonomous
sessions with safety, recovery, diagnostics, and history.

## 2. Final architecture

```text
CLI (Typer/Rich)
  -> bootstrap/composition
  -> Phase 1 core (config, lifecycle, events, logging, safety, storage)
  -> Phase 2 browser (CDP, tabs, DOM inspection, MutationObserver)
  -> Phase 3 chess + Stockfish (FEN/PGN/rules/analysis)
  -> Phase 4 perception + execution (MSS/OpenCV/calibration/SendInput)
  -> Phase 5 game loop (state machine, sessions, monitoring, recovery)
  -> Phase 6 performance/database/diagnostics/packaging
```

Dependency boundaries remain explicit; execution never chooses chess strategy;
remote targets remain observe-only.

## 3. Repository structure

```text
src/chess_ai/   browser, chess, engine, perception, execution,
                game, safety, storage, core, cli
performance/    benchmark models/runner/system info/reporting
tests/          unit, integration, performance, local fixtures
scripts/        template generation, release build
packaging/      per-user Windows install/uninstall scripts
docs/           architecture, phase reports, security/license/performance
release/        portable/installer/manifests/checksums/release-notes
```

## 4. Technologies

Python 3.12, pydantic/pydantic-settings, python-chess, Stockfish 19, Rich, Typer,
Playwright/CDP, MSS, OpenCV, NumPy, Pillow, SQLite, PyInstaller, pytest,
pytest-asyncio, Ruff, mypy.

## 5–10. Six-phase implementation

1. **Foundation/CLI:** config, lifecycle, SQLite event log, safety latch.
2. **Browser:** managed Chrome/CDP, tab registry, bounded DOM inspection,
   MutationObserver batching/dedupe/throttle.
3. **Chess/Stockfish:** FEN/PGN, legal rules, persistent UCI engine, analysis,
   threats, local fixture adapter.
4. **Perception/execution:** MSS capture, board/feature detection, calibration,
   template recognition, coordinate mapping, guarded SendInput, verification.
5. **Game loop:** validated 19-state machine, color/turn management, stable
   opponent detection, stale-analysis rejection, idempotency, recovery,
   pause/stop, persistence.
6. **Release:** 100-cycle benchmarks, database tools, diagnostics, stress/long-run
   tests, security/license review, portable build, installer script, checksums,
   release documentation.

## 6. What really works

- Real headful Chrome + local fixture observation and real MSS/OpenCV perception.
- Real template recognition of the standard fixture board.
- Persistent Stockfish local analysis.
- Real white/black/in-progress/checkmate sessions and SQLite history.
- Real Windows SendInput moves with cursor/button release and FEN verification.
- Pause/resume/stop/emergency-stop and bounded recovery.
- 100-cycle observation/analysis stability; 3-session/100-cycle headless long run.
- Portable CLI executable, per-user install/uninstall, database backup/verify.
- 404 non-disruptive tests passing; earlier full suite 409 passing.

## 7. Limitations

- Remote sites are observe-only; only the local fixture adapter is implemented.
- Real mouse execution can be interrupted by human desktop/cursor use; failures
  are fail-safe/no-duplicate, not silently retried.
- 100 real execution attempts completed 84/100 under active desktop interference;
  a controlled 10-cycle follow-up completed 10/10.
- 30-minute continuous soak not completed.
- Executable unsigned; no clean Windows VM validation.
- Code signing/antivirus certification absent.
- Template PNG font/licensing caveat.
- Dev-only pytest advisory not upgraded due pytest-asyncio compatibility.
- Claimable draws are distinguished from automatic game over; no universal
  platform-status adapter.

## 8. Security audit

See `docs/SECURITY_REVIEW.md`. No critical credential or execution exposure found.
Loopback CDP, dedicated profile, target/origin/tab/calibration/FEN gates, guard,
emergency release, no bypass. Residual risks documented.

## 9. Dependency/license audit

See `docs/DEPENDENCY_LICENSE_AUDIT.md`. Production dependency audit clean at audit
time. `pytest 8.4.2` dev advisory documented. python-chess/Stockfish GPL
obligations documented; Stockfish not bundled. PyInstaller bootloader exception.
Template font caveat.

## 10. Unit test results

Phase 1–6 unit tests pass in the non-disruptive suite, including new database,
CLI, state machine, game loop, security, perception, execution, and recovery tests.

## 11. Integration test results

Local fixture + Chrome + Stockfish + real mouse tests passed earlier in the phase;
headless long-run/stress tests pass. Final non-disruptive integration run: PASS.

## 12. Regression results

```text
Pre-interference full suite: 409 passed
Final non-disruptive suite:   404 passed, 20 deselected (live desktop/mouse)
```

No skipped/blocked test was counted as PASS.

## 13. Stability results

3 sessions, 100 cycles, observation mean 660.68 ms, analysis mean 100.89 ms,
Python memory delta 7.07 MB, engine ready at end. 50-cycle Phase 5 real
observation/analysis and 100-cycle Phase 6 headless evidence exist.

## 14. Performance benchmark

100-cycle completed real-cycle p95 **1.85 s** (median 1.70 s), below the 5 s target.
84/100 execution attempts completed during human desktop interference; 10/10 in a
controlled follow-up (p95 2.96 s). Execution remained the largest cost. See
`docs/PERFORMANCE_REPORT.md`.

## 15. Clean install results

Isolated temp install from portable package and per-user script: PASS. First
database initialization, doctor, DB status, benchmark component, uninstall
preserving data, reinstall reusing data all passed.

## 16. Upgrade results

Reinstall over preserved data directory reused the same SQLite database with
integrity=ok/schema 2. No data deletion by default uninstall.

## 17. Packaging results

Portable one-file PyInstaller executable built and run; portable zip, installer
scripts, build manifest, release notes, checksums generated. Stockfish/Chrome not
bundled.

## 18. Build artifact locations

```text
release/NEXUS-CHESS-AI/
  portable/NEXUS-CHESS-AI-1.0.0/
  portable/NEXUS-CHESS-AI-1.0.0.zip
  installer/install.ps1, uninstall.ps1, chess-ai.exe
  manifests/build-manifest.json, benchmark JSON/CSV
  checksums/SHA256SUMS.txt
  release-notes/
```

## 19. SHA-256 checksums

See `release/NEXUS-CHESS-AI/checksums/SHA256SUMS.txt`. Executable SHA-256:
`1abaf865c19f599275392ac86e47b3d4ad9109725882843026dd0507f18e0da5` (updated after the final skip-build assembly). Checksums
verify integrity, not publisher identity.

## 20. Browser compatibility

Tested with Google Chrome 157.0.8103.81 via installed Chrome/CDP; no Playwright
Chromium download required. Other Chrome versions are not claimed.

## 21. Stockfish version

Tested with local Stockfish 19, SHA-256 prefix `45bc8e496914`. Not bundled.

## 22. Windows compatibility

Windows 11 (10.0.26300), Python 3.12.16 build. No Windows 10 claim.

## 23. Known limitations

Unsigned binary; no clean VM; no 30-minute soak; template/font licensing caveat;
dev-only pytest advisory; real execution reliability under active human desktop
use; fixture-specific adapter; no remote execution.

## 24. Installation instructions

See `docs/INSTALLATION.md`: extract portable zip, run `chess-ai --version` and
`doctor`, configure Stockfish path/Chrome, optional per-user install script,
backup database, uninstall preserving data.

## 25. CLI usage

See `docs/CLI_REFERENCE.md` and `docs/USER_GUIDE.md`. Commands include doctor,
config validate/show, browser lifecycle/inspect/observe, engine status/test,
analyze, board/perception/execution, session start/status/history/stop,
diagnostics, logs, database tools, and benchmark.

## 26. Troubleshooting

See `docs/TROUBLESHOOTING.md`: Chrome/port/profile, Stockfish, engine timeout,
execution disabled, calibration stale, pointer mismatch, benchmark BLOCKED,
SQLite lock/corruption, Unicode output, uninstall data preservation, unsigned
SmartScreen warning.

## 27. Acceptance criteria status

| # | Criterion | Status |
| --- | --- | --- |
| 1 | Phase 1–5 audited | PASS |
| 2 | No critical unresolved defect | PASS |
| 3 | High issues handled/justified | PASS with documented residual risks |
| 4 | Regression tests | PASS (404 non-disruptive; 409 earlier full) |
| 5 | CLI works | PASS |
| 6 | Browser integration | PASS |
| 7 | DOM observer | PASS |
| 8 | Local Stockfish | PASS |
| 9 | Chess position handling | PASS |
| 10 | Board perception tested | PASS |
| 11 | Mouse controller tested | PASS earlier real run; final live interrupted |
| 12 | Execution verification | PASS |
| 13 | Game orchestration | PASS |
| 14 | Emergency stop | PASS |
| 15 | Recovery | PASS |
| 16 | Long-run stability | PASS 100 cycles/3 sessions; 30-min soak not done |
| 17 | Performance benchmark | PASS |
| 18 | Security review | PASS |
| 19 | License audit | PASS with caveats |
| 20 | Portable build | PASS |
| 21 | Installer | PASS (per-user script; unsigned) |
| 22 | Clean install/upgrade | PASS isolated; no clean VM |
| 23 | Release checksums | PASS |
| 24 | Documentation | PASS |
| 25 | No fake claims | PASS |
| 26 | Known limitations documented | PASS |

## 28. Final release status

**RELEASE CANDIDATE — 1.0.0.**

The application is functionally complete across all six phases, builds and runs
as a portable Windows CLI, and has real local-fixture/browser/Stockfish/mouse
evidence. It is not declared an unqualified RELEASED product because the binary
is unsigned, no clean Windows VM was available, the 30-minute soak was not
completed, real execution attempts were partially interrupted by human desktop
use, and chess-template font redistribution rights remain unresolved.
