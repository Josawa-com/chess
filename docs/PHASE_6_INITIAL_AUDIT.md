# Phase 6 Initial Audit — NEXUS CHESS AI

Date: 2026-12-06  
Audited baseline: commit `7a3a0f8` (Phase 5), version metadata `1.0.0` prepared  
Baseline regression: **409 passed**, Ruff clean, mypy clean (109 source files)

## Scope of audit

Repository, README, architecture/roadmap, Phase 1–5 docs and reports, dependencies,
lockfile, SQLite schema, configuration, CLI surface, browser/engine lifecycles,
perception, mouse controller, game orchestrator, guard, emergency stop, tests,
resource cleanup, packaging readiness, licensing, and release artifacts.

## Findings by severity

### CRITICAL

| ID | Finding | Status |
| --- | --- | --- |
| C1 | `pyproject.toml` still declared version `0.4.0` after Phase 5; release metadata was inconsistent with `version.py` 0.5.0. | Fixed: version 1.0.0, phase 6 |
| C2 | No project `LICENSE` existed despite packaging metadata. | Fixed: proprietary `LICENSE` added; GPL obligations documented separately |
| C3 | No portable/installable 1.0.0 release artifact or build pipeline existed. | Open — implemented in this phase |

### HIGH

| ID | Finding | Status |
| --- | --- | --- |
| H1 | No Phase 6 benchmark system and no 100-cycle evidence. Phase 5 measured only one real cycle and 50 observation/analysis cycles. | Open — benchmark system added and run |
| H2 | No database status/backup/verify commands; SQLite corruption/backup behavior unverified. | Open — commands added |
| H3 | No `config validate`, `diagnostics`, `logs`, or `benchmark` CLI commands required by release. | Open — commands added |
| H4 | `doctor` did not report OS version, perception dependencies, or execution capability explicitly. | Open — expanded |
| H5 | No security review / dependency-license audit; python-chess + Stockfish are GPL components and must not be silently bundled under a proprietary claim. | Open — docs and notices added |
| H6 | Long-run session evidence was limited: 50 observation/analysis cycles, but not 100 full cycles or 3 sequential sessions/30 minutes. | Open — long-run tests/benchmark added; 30-minute evidence labeled if not fully achievable |
| H7 | Real mouse tests are vulnerable to external cursor movement; a safe BLOCKED path exists but needs explicit release reporting. | Accepted/mitigated; never reported as PASS |
| H8 | No clean-install/upgrade/uninstall test of a packaged CLI. | Open — portable build and isolated install tests |

### MEDIUM

| ID | Finding | Status |
| --- | --- | --- |
| M1 | `GameOrchestrator._event()` writes the full session record to SQLite on every event; this is unnecessary per-cycle I/O. | Optimized: event persistence separated from record checkpoints |
| M2 | `ScreenCapture` constructs a new MSS instance for every capture. | Optimized: per-thread MSS reuse |
| M3 | `_capture_board()` always sleeps 150 ms after attempting window activation, even when Chrome is already foreground. | Optimized: only sleep when activation is needed |
| M4 | Browser/CDP error paths, reconnect behavior, and observer shutdown need stress evidence. | Stress tests added; residual limitations documented |
| M5 | No explicit browser host validation beyond defaults; a mistyped non-loopback debug host should fail configuration. | Hardened with validator |
| M6 | No analysis-result reuse for identical, still-current positions. | Deliberately not cached for release safety; persistent engine avoids startup cost |
| M7 | SQLite migration is a single version bump; no formal migration chain. | Documented; backup/verify and schema-aware health added |
| M8 | Some internal methods lack docstrings and module docs; acceptable for private helpers, but public release APIs need coverage. | Docs added |

### LOW

| ID | Finding | Status |
| --- | --- | --- |
| L1 | `errors.py` has an extra trailing blank line. | Cosmetic |
| L2 | Some test files use private orchestrator attributes for controlled unit setup. | Test-only |
| L3 | No code-signing certificate is available; checksums prove integrity, not publisher identity. | Documented openly |
| L4 | No antivirus/signing certification can be claimed. | Documented openly |
| L5 | Windows-only real tests cannot run on headless CI. | BLOCKED guard exists |

### INFORMATIONAL

- Chrome 157 and Stockfish 19 are external runtime dependencies and are not
  bundled into the CLI executable.
- Playwright connects to installed Chrome via CDP; no Playwright Chromium download
  is required.
- The local fixture uses locally generated Segoe UI Symbol templates; no
  commercial chess-site assets are used.
- Phase 5 already blocks remote execution, stale analysis, duplicate clicks, and
  unvalidated positions.

## What actually works (verified by real tests)

- Phase 1–5 regression suite: 409 PASS.
- Real MSS capture, OpenCV board detection, calibration, 12-template recognition.
- Real Windows SendInput click/drag with release and cursor verification.
- Real headful Chrome + localhost fixture + DOM observer.
- Persistent Stockfish analysis and evaluation parsing.
- Real white/black/in-progress/checkmate game sessions.
- SQLite session/move/event persistence and checkpoints.
- Real CLI `start` subprocess executing/verifying a move.
- 50-cycle observation/analysis stability and one-cycle 2.86 s benchmark.

## Mock-only or partially tested

- Remote-site adapters do not exist; only the local fixture adapter is real.
- Installer execution/code signing cannot be verified without a clean VM and a
  certificate.
- 30-minute continuous game run was not performed at audit time.
- Promotion execution requires a mapped widget; the fixture auto-promotion path is
  not a generic UI implementation.

## Bugs / risks to fix in Phase 6

1. Correct release metadata/version and add LICENSE.
2. Add database backup/verify/status and config validate.
3. Add diagnostics/logs/benchmark commands with real data.
4. Optimize per-event SQLite writes.
5. Optimize MSS capture instance reuse and unnecessary activation sleep.
6. Enforce loopback CDP configuration.
7. Add packaging/build scripts, portable artifact, checksums, manifest, release notes.
8. Add clean-install/upgrade/uninstall isolated tests.
9. Add 100-cycle component/full-cycle benchmark and long-run session tests.
10. Add security, dependency/license, performance, and final reports.

## Release gate at audit time

**BLOCKED** until C3, H1–H6, H8 are addressed and release artifacts exist.
No critical/high finding is declared fixed without test or artifact evidence.
