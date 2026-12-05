# Phase 1 Test Report — Foundation & CLI

**Date:** 2026-12-05
**Platform:** Windows 11, CPython 3.12.16, uv 0.13.12
**Project root:** `C:\Users\bahar\OneDrive\Documents\rezka\aicatur`
**Status:** Phase 1 complete. Phase 2 not started.

Every result below was produced by running the command shown. Items that were
not exercised are listed as not run rather than assumed.

## 1. Initial folder and repository status

| Check | Result |
| --- | --- |
| Initial project folder contents | **Empty** (0 items) |
| Initial git context | The folder was inside the user home repository `PORTOFOLIONEW`, not a separate project repository |
| Action taken | Initialized a **new** repository at the project root on branch `main` |
| Reference repository | Cloned only to `%TEMP%\opencode\codextodesktop-audit`; never added to this project |
| Main Chrome profile | Never read, launched, or modified |
| Mouse/keyboard | Never controlled |

The new repository is independent of both the home repository and the reference
repository. It has no submodule and no dependency on either.

## 2. Dependency installation

Command:

```powershell
uv sync --python 3.12
```

Result: **success**. CPython 3.12.16 virtual environment created at `.venv`.

Installed core packages:

```text
nexus-chess-ai 0.1.0 (editable)
pydantic 2.14.4
pydantic-settings 2.16.4
typer 0.29.3
rich 14.3.4
python-dotenv 1.2.4
```

Installed dev packages:

```text
pytest 8.4.2
pytest-asyncio 0.26.0
ruff 0.17.6
mypy 1.20.2
```

Optional Phase 2/3/4 groups (`browser`, `chess`, `perception`) are declared but
intentionally **not installed** in Phase 1.

## 3. Quality checks

| Check | Command | Result |
| --- | --- | --- |
| Ruff lint | `uv run ruff check src tests` | **All checks passed** |
| Type checking | `uv run mypy` | **Success: no issues found in 29 source files** |
| Full test suite | `uv run pytest -q` | **64 passed, 0 failed, 0 skipped** |

## 4. Test breakdown

| Suite | Command | Result |
| --- | --- | --- |
| Unit tests | `uv run pytest tests/unit -q` | **49 passed** |
| Integration tests | `uv run pytest tests/integration -q` | **15 passed** |
| Architecture tests | `uv run pytest tests/unit/test_architecture.py -q` | **6 passed** |
| Full suite | `uv run pytest -q` | **64 passed** |

Architecture tests are part of the 49 unit tests; they are shown separately to
make the boundary proof explicit.

Pass/fail/skip/blocked for the full suite:

| Status | Count |
| --- | --- |
| Passed | 64 |
| Failed | 0 |
| Skipped | 0 |
| Blocked | 0 |

No test is skipped by a marker or environment flag. Tests that would need a real
browser, Stockfish, or Windows input are not written as silently skipped tests;
the Phase 1 boundary tests assert that those operations raise an explicit
"not available" error instead.

### Covered unit areas

- configuration defaults, validation, redaction, environment precedence;
- lifecycle state machine, including invalid transitions;
- async event bus, wildcard subscriptions, handler isolation, bounded history;
- emergency-stop engage/clear, cross-instance visibility, fail-closed parsing;
- execution guard (disabled, dry-run, enabled-but-phase-blocked, emergency stop);
- all nine contracts against fake adapters;
- SQLite schema initialization, event persistence, health check;
- JSON logging format;
- phase-boundary honesty (no fake browser/engine/mouse success);
- executable architecture rules.

### Covered integration areas

- application startup, READY state, SQLite creation, event persistence;
- health report through the real application;
- graceful and idempotent shutdown;
- restart after stop;
- startup failure → ERROR → STOPPED;
- CLI help, version, info, config show, browser status, engine status, doctor,
  stop, and invalid-configuration exit code;
- fakes injected through the composition boundary without touching browser,
  engine, or mouse.

## 5. CLI commands exercised

Run against an isolated `CHESS_AI_DATA_DIR` under the session temp folder:

| Command | Result |
| --- | --- |
| `uv run chess-ai --help` | Lists all implemented commands |
| `uv run chess-ai --version` | `NEXUS CHESS AI 0.1.0 (Phase 1)` |
| `uv run chess-ai info` | Shows identity, phase, paths, `NOT_CONFIGURED` component states |
| `uv run chess-ai doctor` | PASS with 2 expected WARNs (browser/engine not configured) |
| `uv run chess-ai config show` | Shows validated settings |
| `uv run chess-ai config show --json` | Machine-readable settings |
| `uv run chess-ai browser status` | `NOT_CONFIGURED`, explicitly states no browser was launched |
| `uv run chess-ai engine status` | `NOT_CONFIGURED`, explicitly states no engine process was started |
| `uv run chess-ai stop --reason smoke` | Writes a real persisted latch |
| `uv run chess-ai stop --json` | Reports `engaged: true`, `newly_engaged: false`, original reason preserved |
| `uv run python -m chess_ai info` | Exit code 0 |

Observed runtime artifacts in the isolated data directory:

```text
chess-ai.db            (SQLite, schema + event log)
EMERGENCY_STOP         (persisted latch after `stop`)
logs\chess-ai.log      (structured JSON lines)
```

## 6. Issues found and fixed during Phase 1

| # | Issue | Fix | Guard |
| --- | --- | --- | --- |
| 1 | `uv sync` failed because `README.md` did not exist yet | Created README before building | Successful sync |
| 2 | Ruff flagged long lines, unsorted imports, unused import, `getattr` constant, typing import placement | Reformatted, reordered imports, removed unused import, used `Event` type | `ruff check` clean |
| 3 | mypy: `_fail` lacked `NoReturn`; `safe_dump` returned `Any` | Added `NoReturn`; added explicit `cast` | `mypy` clean |
| 4 | `info` showed lifecycle `initializing` for a fresh application | Initialize the state machine at `STOPPED` | CLI smoke test |
| 5 | `test_info_is_honest` expected uppercase `NOT_CONFIGURED` in the info table | Render component states uppercased | Integration test |
| 6 | `stop --json` reported the new reason after an existing latch | `engage()` now refuses to overwrite an engaged latch | Unit test preserves first reason |
| 7 | Emergency-stop log warning leaked to CLI stderr via Python's last-resort handler | Added `NullHandler` to the package logger until logging is configured | Clean CLI smoke output |
| 8 | `pyproject.toml` declared optional extras but README claimed groups | Moved staged dependencies to `[dependency-groups]`; README updated | `uv lock` + `uv sync` |
| 9 | `.gitignore` ignored `data/` including the tracked `.gitkeep` | Changed to `data/*` with `.gitkeep` exception | Git status |

No unresolved Phase 1 errors remain in the checked scope.

## 7. Acceptance criteria

| # | Criterion | Status |
| --- | --- | --- |
| 1 | Project created from an empty folder | **Pass** — folder had 0 items |
| 2 | New repository separate from the old NEXUS repo | **Pass** — new `main` repository, no remote, no submodule |
| 3 | GitHub audit performed or access issue reported | **Pass** — audit document with commit hash and file/line references |
| 4 | Audit cites technical locations | **Pass** — `docs/REFERENCE_REPOSITORY_AUDIT.md` |
| 5 | Dependencies install with uv | **Pass** |
| 6 | CLI runs | **Pass** |
| 7 | Configuration validated | **Pass** |
| 8 | Application lifecycle works | **Pass** |
| 9 | Logging available | **Pass** |
| 10 | Main component interfaces available | **Pass** — nine contracts + fakes |
| 11 | Architecture tests pass | **Pass** — 6 tests |
| 12 | Unit and integration tests pass | **Pass** — 64 total |
| 13 | No GUI | **Pass** — no GUI module or dependency |
| 14 | No unimplemented feature claimed complete | **Pass** — explicit `NOT_CONFIGURED` / `NOT_IMPLEMENTED` |

## 8. Not implemented (intentionally)

- Chrome launch, CDP attach, tab selection, DOM inspection, DOM mutation watch;
- browser screenshots;
- board detection, piece recognition, FEN generation;
- Stockfish process control or analysis;
- Windows `SendInput`, mouse movement, move execution, execution verification;
- autonomous chess loop;
- GUI, web dashboard, MCP server, cloud AI integration;
- performance benchmarks (p95 target is Phase 6).

The reference repository’s CDP capability was specifically checked and found
**absent**; this project did not assume otherwise and did not claim CDP support.

## 9. How to run

```powershell
cd C:\Users\bahar\OneDrive\Documents\rezka\aicatur
uv sync --python 3.12
uv run chess-ai --help
uv run chess-ai doctor
```

Quality gate:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

## 10. Remaining risks and notes

- Browser and engine checks are path checks only; they do not prove a working
  CDP handshake or UCI session. That proof belongs to Phase 2 and Phase 3.
- The emergency-stop latch is a local file. It protects cooperating processes; it
  is not an OS-level kill switch.
- Tests run on CPython 3.12.16 only. Other Python versions are allowed by
  `requires-python` but were not executed here.
- The project is not yet published to GitHub; no remote is configured.
