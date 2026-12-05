# NEXUS CHESS AI — Architecture

Status: **Phase 1 — Foundation & CLI**. This document describes only what exists
now and marks later-phase boundaries explicitly. Nothing here claims that Chrome,
Stockfish, computer vision, or mouse execution is already integrated.

## 1. System purpose

NEXUS CHESS AI is a local Windows 11 terminal application for:

1. observing a chessboard shown in an authorized browser environment;
2. translating the observation into a valid chess position;
3. analyzing that position with a local Stockfish process;
4. delivering and verifying a move only where automation is allowed;
5. recording enough evidence to diagnose failures.

The long-term performance target is p95 below 5 seconds from opponent-move
detection to verified system move. That is a Phase 6 measurement target, not a
Phase 1 result.

## 2. Phase 1 scope

Implemented:

- validated Pydantic settings with environment overrides;
- a real SQLite database with schema/version and an event log;
- an explicit lifecycle state machine;
- an async event bus with subscriber isolation;
- structured file logging;
- a persisted, fail-closed emergency-stop latch;
- a central execution guard and capability scopes;
- typed contracts for all major subsystems;
- honest Chrome/CDP and Stockfish status boundaries;
- a Typer/Rich CLI with real commands;
- unit, integration, and executable architecture tests.

Deliberately **not** implemented:

- Chrome launch or CDP attach;
- tab selection, DOM reads, DOM mutation observation;
- FEN parsing, board detection, piece recognition;
- Stockfish process control or analysis;
- Windows `SendInput`, mouse movement, move execution, or verification;
- any GUI, web dashboard, MCP server, cloud API, or autonomous game loop.

## 3. Layer model

```text
L3  INTERFACE      cli/commands.py
                    |
L2  COMPOSITION    bootstrap.py
                    |
L1  CORE           orchestrator, state machine, event bus, config, logging
    CROSS-CUTTING  safety, storage
                    |
L0  CONTRACTS      contracts.py  (Protocols + immutable data types)
                    ^
                    |
    ADAPTERS       browser/chrome_connector.py
                   engine/stockfish_engine.py
                   execution/mouse_controller.py
```

`bootstrap.py` is the only composition root allowed to name concrete adapters.
`core/` depends on contracts and cross-cutting services, never on browser, chess,
engine, perception, execution, CLI, or bootstrap code.

## 4. Interfaces

All interfaces live in `src/chess_ai/contracts.py` and are runtime-checkable
`Protocol`s where useful:

| Contract | Responsibility | Current implementation |
| --- | --- | --- |
| `BrowserConnector` | connection, status, tabs | honest Phase 2 status stub |
| `BrowserObserver` | page observation | test fake only |
| `PageInspector` | DOM/page metadata | test fake only |
| `BoardObserver` | raw board observation | test fake only |
| `ChessPositionProcessor` | observation → validated FEN | test fake only |
| `ChessEngine` | local analysis | honest Phase 3 status stub |
| `MouseController` | pointer delivery | safe Phase 4 placeholder |
| `MoveExecutor` | approved move → actions | test fake only |
| `ExecutionVerifier` | before/after board verification | test fake only |

The fake adapters in `tests/fakes.py` prove that every contract can be exercised
without a browser, Stockfish, or real input. Startup tests inject fakes through
`PlatformComponents`.

## 5. Lifecycle

States:

```text
STOPPED -> INITIALIZING -> READY -> STOPPING -> STOPPED
                  |          |          |
                  v          v          v
                 ERROR <----+---------> ERROR
```

- `Application.start()` configures logging, creates runtime directories,
  initializes SQLite, subscribes the event recorder, and publishes `app.ready`.
- Startup failure transitions to `ERROR`, closes the database, publishes
  `app.error`, and raises a safe application error.
- `Application.stop()` publishes shutdown events, calls browser/engine shutdown
  contracts, unsubscribes persistence, closes SQLite, and enters `STOPPED`.
- `stop()` is idempotent.
- Browser and engine are never started during application startup in Phase 1.

## 6. Execution safety

Every future mutating action must pass `ExecutionGuard`.

```text
emergency latch?      -> deny emergency_stop_active
mode = disabled?      -> deny execution_disabled
mode = dry_run?       -> allow planning only, no OS input
permission missing?   -> deny permission_denied
Phase < 4?            -> deny not_implemented
otherwise             -> allow
```

The Phase 1 placeholder `WindowsMouseController` contains no Win32 call at all.
This makes "execution disabled" a structural property, not just a CLI message.

Emergency stop is a JSON latch under the data directory. It is shared between
the short-lived CLI and future long-running processes. A malformed latch is read
as engaged (fail closed). The latch never stores credentials.

## 7. Configuration

`Settings` is a Pydantic Settings model. Precedence is:

```text
defaults  <  .env  <  environment variables
```

Nested environment variables use `CHESS_AI_<SECTION>__<FIELD>`, for example:

```text
CHESS_AI_BROWSER__DEBUG_PORT=9222
CHESS_AI_ENGINE__THREADS=2
CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE=disabled
```

Safety validation enforces:

- execution defaults to `disabled`;
- CDP host is loopback only;
- the Chrome user-data directory is dedicated, not the main profile;
- unknown config fields are rejected;
- no secret material is part of the schema or `config show` output.

## 8. Storage

Phase 1 uses SQLite through the standard library. Short-lived connections are
opened per operation behind an async wrapper.

```text
schema_meta(key, value)
event_log(id, occurred_at, event, payload_json)
```

`event_log` stores lifecycle and health evidence. Game-history and analysis
tables belong to later phases and are intentionally not created yet.

## 9. Events and logging

- `EventBus` publishes synchronously in-order to subscribers.
- Wildcards use `fnmatch`.
- A failing subscriber is logged and isolated; it cannot fail the publisher.
- History is bounded in memory.
- The application subscribes a persistence handler after SQLite initialization.
- JSON logs go to `<data_dir>/logs/chess-ai.log` by default; console logging is
  opt-in to keep CLI output readable.

## 10. Dependency rules enforced by tests

`tests/unit/test_architecture.py` parses the AST and checks:

1. no circular module imports;
2. `core` does not import browser/engine/perception/chess/execution/CLI/bootstrap;
3. `engine` does not import execution or browser code (no mouse control);
4. `browser` does not import chess rules or engine code;
5. `execution` does not import chess strategy or engine code;
6. `contracts.py` depends on no other application subsystem.

## 11. Phase boundaries

| Phase | Architecture change |
| --- | --- |
| 2 | Implement `ChromeConnector` over CDP; add page observer/inspector; no chess rules |
| 3 | Implement board position processor and Stockfish engine; no mouse |
| 4 | Implement perception + guarded mouse executor + verifier |
| 5 | Compose observation/analysis/execution into a bounded autonomous loop |
| 6 | Benchmark, harden, package, and document release metrics |

No later-phase module should be able to bypass `ExecutionGuard` or the contract
boundaries described above.
