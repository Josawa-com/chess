# NEXUS CHESS AI — Six-Phase Roadmap

**Current status:** Phases 1-6 complete. Release status: **RELEASE CANDIDATE 1.0.0**.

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

## Phase 2 — Chrome Integration & Browser Observer (complete)

**Goal:** Connect to a dedicated Chrome instance over CDP and observe DOM changes
without implementing chess logic.

Delivered:

- Chrome discovery across common Windows locations and App Paths;
- detached managed Chrome with a dedicated profile and loopback-only CDP;
- persistent ownership registry with PID creation-time and executable checks;
- Playwright `connect_over_cdp()` with health probe, reconnect, and crash state;
- stable CDP target IDs and tab selection;
- bounded page metadata/DOM/UI inspection;
- real MutationObserver events with batching, dedupe, throttling, bounded queue,
  statistics, navigation/close events, iframe and open-shadow best effort;
- live Rich monitor plus `--seconds`, `--stats`, and `--stop`;
- local-only fixtures, real Chrome integration tests, regressions, and measured
  performance tests.

Exit gate met on Chrome 157.0.8103.81: CDP attach, tabs, page/DOM inspection,
mutation events, observer shutdown, managed cleanup, and attached non-termination
were executed. Details: `docs/PHASE_2_TEST_REPORT.md`.

## Phase 3 — Chess Intelligence & Stockfish (complete)

**Goal:** Convert an observed board into a validated chess position and analyze
it locally.

Delivered:

- python-chess-backed FEN, SAN, UCI, PGN, move history, game status, castling,
  en passant, promotion, repetition, clocks, and legal move validation;
- persistent Stockfish UCI manager with start/ready/analyze/stop/restart,
  cancellation, timeout, crash detection, and verified executable discovery;
- real UCI option discovery and validated Threads/Hash/MultiPV/ShowWDL/Skill;
- analysis results with White and side-to-move evaluation, mate scores, PV SAN,
  MultiPV 1–3, nodes/NPS, depth/seldepth, and warnings;
- threat annotations derived only from board state, engine score, and PV;
- browser-to-chess BoardObservation adapter with explicit completeness and
  confidence, history replay, reconciliation, and synthetic position-only mode;
- local chess fixture for normal move, capture, check, checkmate, castling,
  en passant, promotion, stalemate, draw, desync, and incomplete metadata;
- CLI for engine locate/status/test/configure, board status/fen/validate/observe/
  reconcile, and real FEN/PGN analysis.

Exit gate met with real Stockfish 19 on Windows 11: UCI handshake, options,
start position, mate, check, MultiPV, timeout recovery, engine reuse, and
shutdown. Details: `docs/PHASE_3_TEST_REPORT.md`.

## Phase 4 — Perception & Guarded Mouse Execution (complete)

**Goal:** Recognize the board from screenshots and deliver a move only after
permission and guard checks.

Delivered:

- MSS capture with monitor/DPI/negative-coordinate support;
- OpenCV color-mask board detector with 8x8 checkerboard validation;
- persisted calibration with explicit staleness reasons and overlays;
- local-template piece recognition for all 12 pieces plus empty/unknown;
- square/viewport/DPI/screen coordinate mapping;
- click and drag executors using Windows `SendInput`;
- explicit authorization (origin, tab, target, PID, TTL), rate limiting, audit;
- before/after FEN verification and explicit uncertain/failed statuses;
- emergency stop, tracked-button release, and real cursor restoration;
- loopback-only local fixture; remote origins remain observe-only.

Exit gate met: real MSS capture, real OpenCV recognition, and one real authorized
`e2e4` `SendInput` move were verified on the local fixture. Mock tests separately
prove that disabled/stopped execution cannot reach a real backend.

## Phase 5 — Autonomous Chess Orchestration & Game Loop (complete)

**Goal:** Compose observation, position validation, analysis, execution, and
verification into a bounded loop.

Delivered:

- explicit 19-state game state machine with a validated transition map;
- player-color resolution from configuration/orientation, never king/queen;
- event-driven opponent detection and two-observation stability confirmation;
- FEN reconciliation and stale-analysis cancellation;
- persistent Stockfish analysis with legal validation and position IDs;
- loopback-only execution authorization and post-move verification;
- session/analysis/execution locks, idempotency keys, and pending action registry;
- pause/resume/stop/emergency-stop and bounded recovery;
- SQLite session, event, and move persistence plus checkpoints;
- real white, black, in-progress, checkmate, CLI, 50-cycle, and performance tests.

Exit gate met: real authorized local-fixture sessions executed and verified
engine moves for white and black flows, persisted history, and stopped safely.
Human-competitive play remains prohibited.

## Phase 6 — Optimization & Release

**Goal:** Measure, harden, and package the system for reliable local use.

Planned work:

- benchmark p95 latency from opponent-move detection to verified system move;
- profile CDP observation, image processing, engine time, and execution;
- resilience tests for disconnects, stale tabs, engine crashes, and shutdown;
- security review of profile handling, logs, permissions, and latches;
- packaging and installation instructions for Windows 11;
- release checklist, limitations, and reproducible test evidence.

**Measured:** completed-cycle p95 **1.85 s** on the local fixture (84/100 real
attempts completed under human desktop interference; 10/10 in a controlled
follow-up). 3-session/100-cycle headless long-run completed. The portable CLI,
installer script, manifest, and checksums exist. Release remains a candidate
because code signing, clean-VM validation, a 30-minute soak, and template-font
licensing are unresolved.

## Global constraints

- Local-only; no cloud AI dependency.
- No main Chrome profile by default.
- No credentials, cookies, or passwords in configuration or logs.
- Execution disabled by default.
- All mutating actions pass `ExecutionGuard`.
- Engine assistance only in explicitly permitted environments.
- Every phase must leave the previous phase’s tests passing.
