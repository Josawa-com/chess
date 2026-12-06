# Phase 6 Test Report — Optimization, Hardening & Windows Release

Date: 2026-12-06  
Product: NEXUS CHESS AI 1.0.0  
Final status: **RELEASE CANDIDATE**

## 1. Final architecture

The Phase 1–5 architecture is unchanged at its boundaries. Phase 6 adds a
`performance/` benchmark package, database tools, diagnostics, capture/DB/verification
hardening, stress/long-run tests, and a PyInstaller release pipeline. The CLI
remains the only interface.

## 2. Files added/modified

Added: `performance/benchmark_models.py`, `benchmark_runner.py`,
`system_info.py`, `performance_report.py`; `scripts/build_release.py`;
`packaging/windows/install.ps1`, `uninstall.ps1`; Phase 6 tests and docs;
`LICENSE`, `THIRD_PARTY_NOTICES.md`, `CHANGELOG.md`.

Modified: version/metadata, `cli/commands.py`, `cli/output.py`,
`core/config.py`, `storage/database.py`, `execution/move_executor.py`,
`execution/mouse_controller.py`, `execution/windows_input.py`,
`game/orchestrator.py`, `game/game_monitor.py`, `perception/screen_capture.py`,
fixture reset helper, `.gitignore`, `pyproject.toml`, `README`, architecture,
roadmap.

## 3. Initial audit

`docs/PHASE_6_INITIAL_AUDIT.md` lists critical/high/medium/low findings. Critical
release metadata/licence/build issues were fixed; high items were addressed with
benchmarks, database tools, config/diagnostics/logs, packaging, and documentation.
Remaining high/medium risks are documented in the final report.

## 4. Performance optimizations

- per-thread MSS reuse and explicit capture close;
- reduced redundant full-session-record writes per event;
- activation sleep only when the browser was not already foreground;
- bounded post-move observation polling instead of immediate mismatch;
- safe pre-execution capture/detection retries;
- idempotent mouse-move retries before any click.

Measured capture improvement: full-HD MSS 24.94 ms -> 21.73 ms mean (~13%).
Safety/verification steps were not removed.

## 5. 100-cycle benchmark

100 local-fixture cycles were attempted with real Chrome, Stockfish, and Windows
SendInput. All 100 observation/reconciliation/analysis/validation samples passed.
84 execution+verification cycles completed; 16 attempts were interrupted by
desktop focus/cursor interferences (13 unchanged board, 2 board-not-detected,
1 pointer mismatch). No duplicate click was issued.

Completed-cycle latency:

| Metric | ms |
| --- | --- |
| min | 1616.0 |
| mean | 1724.7 |
| median | 1702.4 |
| p90 | 1792.9 |
| **p95** | **1851.5** |
| p99 | 1958.2 |
| max | 2800.0 |

Follow-up controlled 10-cycle run: **10/10** verified, p95 2958.1 ms. Target
p95 < 5 s is met for completed cycles. Full evidence:
`docs/benchmarks/phase6-100-cycle.json` and `.csv`.

## 6. Long-run / 3-session stability

Headless 3-session, 100-cycle observation+Stockfish run:

```json
{"sessions":3,"cycles":100,"observation_mean_ms":660.68,
 "analysis_mean_ms":100.89,"python_memory_delta_mb":7.07,
 "python_peak_mb":10.49,"engine_ready":true}
```

Observer queues were empty, observer errors 0, browser responsive, engine reusable,
memory growth small. A 30-minute continuous soak was not completed.

## 7. Failure/recovery tests

- Chrome reconnect/navigation cycles: PASS.
- Observer event flood (500 mutations): bounded queue, 0 errors, stopped: PASS.
- Engine restart then reuse/health: PASS.
- Repeated emergency-stop engage/clear: PASS.
- Bounded recovery reaches STOP after max retries: PASS.
- Stale analysis, disabled/remote execution, duplicate action, session conflict,
  stale calibration, incomplete position: PASS via existing Phase 5 unit tests.
- Human interference: pauses safely; uncertain clicks are not repeated: PASS.

## 8. Security tests

- CDP loopback Literal validation and dedicated-profile rejection.
- Remote/analysis-only execution denial.
- Guard/emergency/calibration/FEN/tab/process checks.
- No credential/cookie/token access.
- Audit-listed dev-only pytest advisory; production dependency audit clean.
- No policy bypass or anti-detection mechanism.

See `docs/SECURITY_REVIEW.md`.

## 9. Dependency/license audit

`uvx pip-audit` found only `pytest 8.4.2 / PYSEC-2026-1845` (dev-only, fix 9.0.3).
Production deps no known advisories at audit time. python-chess and Stockfish are
GPL; Stockfish not bundled. PyInstaller GPL+bootloader exception. Template font
redistribution caveat documented. See `docs/DEPENDENCY_LICENSE_AUDIT.md`.

## 10. Database hardening

- Connections now close deterministically (`contextlib.closing`), fixing Windows
  file-lock/atomic-backup failures.
- `database status/verify/backup` implemented.
- Integrity check and schema version 2 verified.
- Backup reproduces an integrity-ok database.
- No automatic destructive restore command.
- Unit tests: `tests/unit/test_database_tools.py` PASS.

## 11. Configuration/CLI

Added and tested `config validate`, `database status/verify/backup`,
`diagnostics`, `logs`, `benchmark`. All required release commands exist and run
against real implementations. JSON output is raw UTF-8 and not Rich-wrapped.

## 12. Packaging

- PyInstaller one-file console executable built.
- Portable zip, per-user `install.ps1`/`uninstall.ps1`, build manifest, release
  notes, checksums generated.
- Executable SHA-256 and artifact checksums are in
  `release/NEXUS-CHESS-AI/checksums/SHA256SUMS.txt`.
- Stockfish/Chrome are external, not bundled.
- Executable is unsigned.

## 13. Clean install/upgrade test

Isolated temp-directory test:

1. portable copied outside repo -> `--version`, `database status`, `benchmark`
   component -> PASS;
2. per-user installer -> installed executable runs -> PASS;
3. database initialized -> `integrity=ok`, schema 2;
4. uninstall -> app files removed, data/database preserved;
5. reinstall -> existing database reused -> PASS.

A clean Windows VM was not available; this is a release-candidate limitation.

## 14. Regression tests

- Pre-interference full suite: **409 passed**.
- Final non-disruptive suite (live desktop/mouse deselected to avoid disturbing
  the human user): **404 passed, 20 deselected**.
- Phase 6 additions are included in the 404.
- No skipped/blocked test was counted as passed.

## 15. Real desktop tests

Phase 4/5 white, black, in-progress, checkmate, CLI-start, and real SendInput
tests passed earlier in this phase before the user resumed using the desktop.
The final benchmark was interrupted by real desktop use; failures were reported
honestly, not converted to PASS. The release status reflects this.

## 16. Final acceptance summary

| Area | Status |
| --- | --- |
| Phase 1–5 implementation audit | PASS |
| Regression tests | PASS (non-disruptive 404; earlier full 409) |
| CLI/browser/observer/Stockfish/chess | PASS |
| Board perception/mouse/verification | PASS in earlier real tests |
| Game orchestration/emergency/recovery | PASS |
| 100-cycle observation/analysis | PASS |
| 100 real execution attempts | 84 completed; 16 desktop-interference interruptions |
| 10-cycle controlled follow-up | 10/10 PASS |
| p95 completed cycle <5 s | PASS (1.85 s) |
| Long-run 3 sessions/100 cycles | PASS (headless) |
| 30-minute soak | NOT COMPLETED |
| Security/license review | PASS with documented caveats |
| Portable build | PASS |
| Installer script | PASS (per-user PowerShell) |
| Clean install/upgrade/uninstall | PASS in isolated temp |
| Code signing | NOT AVAILABLE |
| Final status | **RELEASE CANDIDATE** |
