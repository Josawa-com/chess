# NEXUS CHESS AI — Six-Phase Roadmap

**Current status:** Phase 1 complete. Phase 2 has **not** started.

Each phase has a hard exit gate. A later phase may not be used to hide a missing
earlier result. Claims must be backed by source, tests, and recorded command
output.

## Phase 1 — Foundation & CLI

**Goal:** Build a clean, independent local project with a real terminal,
configuration, lifecycle, logging, storage, safety, and interface contracts.

Deliverables:

- new project created from an empty folder, separate from the reference repo;
- `uv` project with Python 3.12+ and dependency groups;
- Pydantic Settings with `.env`/environment support and safe defaults;
- Typer/Rich CLI: `info`, `doctor`, `config show`, `browser status`,
  `engine status`, `stop`;
- INITIALIZING / READY / ERROR / STOPPING / STOPPED lifecycle;
- async event bus and structured logging;
- SQLite initialization and event evidence;
- persisted emergency-stop latch and execution guard;
- nine subsystem contracts with fake adapters;
- unit, integration, and AST architecture tests;
- documentation, audit, roadmap, and test report.

Exit gate: all Phase 1 tests and quality checks pass; CLI states limitations
honestly; no browser, engine, or mouse action occurs.

## Phase 2 — Chrome Integration & Browser Observer

**Goal:** Connect to a dedicated Chrome instance over CDP and observe DOM changes
without implementing chess logic.

Planned work:

- launch Chrome with a dedicated user-data directory and loopback-only
  `--remote-debugging-port`;
- implement a real `BrowserConnector` using CDP (or Playwright `connect_over_cdp`
  only if the CDP attachment is explicitly tested);
- enumerate, select, and close tabs;
- implement `BrowserObserver` and `PageInspector`;
- read URL, title, DOM text, and interactive elements;
- add opt-in DOM mutation observation with bounded event queues;
- optional page screenshot path;
- preserve untrusted-content labels and URL policy;
- integration tests against a local HTTP fixture and a real dedicated Chrome.

Exit gate: a documented, reproducible CDP connection test against a dedicated
Chrome profile; no main-profile use; no chess or mouse code.

## Phase 3 — Chess Intelligence & Stockfish

**Goal:** Convert an observed board into a validated chess position and analyze
it locally.

Planned work:

- define board observation and FEN pipeline;
- use `python-chess` to validate positions and legal moves;
- detect board orientation and last-move changes;
- implement Stockfish UCI handshake, lifecycle, time/depth limits, and shutdown;
- parse best move, evaluation, mate score, depth, and PV;
- persist analysis snapshots with bounded retention;
- tests with fixed FEN fixtures and a test double for the engine.

Exit gate: deterministic FEN validation and Stockfish analysis tests; no mouse
execution.

## Phase 4 — Perception & Mouse Execution

**Goal:** Recognize the board from screenshots and deliver a move only after
permission and guard checks.

Planned work:

- MSS/OpenCV screenshot capture for the authorized board region;
- board detector and piece-recognition pipeline;
- coordinate mapper from board squares to physical pixels;
- drag/click executor using Windows `SendInput`;
- before/after board verification and effect-not-verified reporting;
- emergency-stop, human-interference, and foreground-window checks;
- no execution on unsupported or competitive human games.

Exit gate: dry-run and local-test-board execution tests; guard tests prove that
disabled or stopped execution cannot reach the mouse.

## Phase 5 — Autonomous Chess Loop

**Goal:** Compose observation, position validation, analysis, execution, and
verification into a bounded loop.

Planned work:

- opponent-move detection;
- state transition and turn ownership rules;
- analysis budget and cancellation;
- move selection policy with explicit legal-move validation;
- execution verification and recovery on mismatch;
- local-only session logs and termination conditions;
- opt-in platform allowlist; no stealth or anti-detection behavior.

Exit gate: end-to-end run on an authorized local test board with reproducible
evidence and a hard stop path. Human-competitive play remains prohibited.

## Phase 6 — Optimization & Release

**Goal:** Measure, harden, and package the system for reliable local use.

Planned work:

- benchmark p95 latency from opponent-move detection to verified system move;
- profile CDP observation, image processing, engine time, and execution;
- resilience tests for disconnects, stale tabs, engine crashes, and shutdown;
- security review of profile handling, logs, permissions, and latches;
- packaging and installation instructions for Windows 11;
- release checklist, limitations, and reproducible test evidence.

**Target:** p95 **< 5 seconds** on the documented reference machine and test
scenario. This target is not a current claim. It must be measured in Phase 6.

## Global constraints

- Local-only; no cloud AI dependency.
- No main Chrome profile by default.
- No credentials, cookies, or passwords in configuration or logs.
- Execution disabled by default.
- All mutating actions pass `ExecutionGuard`.
- Engine assistance only in explicitly permitted environments.
- Every phase must leave the previous phase’s tests passing.
