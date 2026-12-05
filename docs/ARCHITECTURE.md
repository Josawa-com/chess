# NEXUS CHESS AI — Architecture

Status: **Phase 2 — Chrome Integration & Browser Observer**.

This document describes what exists now. Chess reasoning, Stockfish, computer
vision, and mouse execution are still later phases.

## 1. System purpose

NEXUS CHESS AI is a local Windows 11 terminal application for:

1. observing a chessboard in an authorized Chrome tab;
2. translating the observation into a valid chess position;
3. analyzing that position with a local Stockfish process;
4. delivering and verifying a move only where automation is allowed;
5. recording enough evidence to diagnose failures.

The long-term performance target is p95 below 5 seconds from opponent-move
detection to a verified system move. That is a Phase 6 target, not a current claim.

## 2. Scope implemented

Phase 1 foundation remains intact:

- validated Pydantic settings;
- SQLite lifecycle/event storage;
- explicit application state machine;
- async event bus and structured logging;
- persisted emergency stop and execution guard;
- nine subsystem contracts and fake adapters;
- Typer/Rich CLI.

Phase 2 adds:

- Chrome discovery across common Windows locations;
- a dedicated managed Chrome process with loopback-only CDP;
- persistent ownership state and safe PID/process-creation verification;
- Playwright `connect_over_cdp()` attachment;
- stable CDP target IDs for tabs;
- tab enumeration, selection, and stale-tab handling;
- bounded page/DOM/UI inspection;
- real-time MutationObserver events with batching, dedupe, throttling, bounded
  queues, statistics, page navigation/close events, iframe and open-shadow
  best-effort support;
- live Rich browser monitor;
- cross-process observer stop/statistics control.

Deliberately not implemented:

- clicks, fills, form submission, typing, scrolling, or page mutation;
- FEN generation, board/piece recognition, chess rules;
- Stockfish process control or analysis;
- Windows mouse input, move execution, or verification;
- autonomous gameplay, GUI, web dashboard, MCP, or cloud AI.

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
    ADAPTERS       browser/*  engine/*  execution/*
```

`bootstrap.py` is the only composition root that names concrete adapters. Core
depends on contracts and cross-cutting services, never on browser, chess, engine,
perception, execution, CLI, or bootstrap code.

## 4. Browser subsystem

```text
CLI
  -> ChromeConnector
       -> BrowserProcessManager -> ChromeLocator -> WindowsProcessInspector
       -> BrowserRegistry (data/browser-state.json)
       -> CDPManager -> Playwright connect_over_cdp
       -> TabManager -> CDP target IDs
       -> PageInspector
       -> DOMObserver -> MutationMonitor -> JavaScript MutationObserver
       -> ObserverControl (data/observer-state.json)
```

### 4.1 Chrome discovery

`ChromeLocator` checks the configured path, Program Files, Program Files (x86),
Local AppData, Windows `App Paths`, and `PATH`. A configured-but-missing path is
an error rather than silently falling through.

### 4.2 Managed Chrome

The launched command is minimal:

```text
chrome.exe
  --remote-debugging-port=<configured>
  --remote-debugging-address=127.0.0.1
  --user-data-dir=<dedicated profile>
  --no-first-run
  --no-default-browser-check
  [--headless=new]
  about:blank
```

The process is detached so separate CLI invocations can inspect it. Ownership is
written to the registry before waiting for CDP, ensuring an interrupted launch
can still be cleaned up by PID. Unsafe arguments such as
`--remote-allow-origins=*`, `--disable-web-security`, and `--no-sandbox` are
rejected.

### 4.3 Ownership

`BrowserOwnership` is `MANAGED`, `ATTACHED`, or `NONE`.

- `browser stop` requires `MANAGED`, a matching PID creation time, and a matching
  executable path. It terminates only that process tree.
- `ATTACHED` browsers are disconnected but never terminated.
- No code kills processes by the name `chrome.exe`.
- A stale managed registry is cleared only after process identity is checked.

### 4.4 CDP and tabs

`CDPManager` probes `http://127.0.0.1:<port>/json/version`, validates the returned
`ws://` debugger URL, and uses Playwright `chromium.connect_over_cdp()`.

Tab identity comes from CDP `Target.getTargetInfo().targetId`, not list index.
Selection is persisted by target ID and revalidated before use. Selecting a tab
does not call `bring_to_front` or navigate it.

`browser.close()` on a CDP-connected Playwright Browser disconnects the client;
it does not terminate Chrome.

### 4.5 Page inspection

`PageInspector` executes one bounded, read-only JavaScript function and returns:

- metadata: URL/title/viewport/document size/ready state/counts;
- structure: elements, interactive elements, frames, canvases, SVGs, buttons,
  links, headings, images, inputs, tables, dialogs, landmarks;
- bounded element summaries: tag, selector, id, classes, safe data/ARIA
  attributes, role, accessible name, bounds, visibility, short text;
- canvas geometry and `VISUAL_INSPECTION_REQUIRED`;
- truncation and untrusted-content warnings.

No HTML source, password fields, input values, cookies, storage, headers, or
network traffic are read. URLs are redacted before display.

## 5. Real-time DOM observer

`MutationMonitor` exposes a function through Playwright and installs a
MutationObserver in every accessible frame. It observes childList, attributes,
and characterData, including open shadow roots. The JavaScript side batches
mutations on a timer and caps pending events.

`DOMObserver` adds a bounded asyncio queue, duplicate suppression, per-second
throttling, event normalization, statistics, and Playwright page events.

Event types:

```text
DOM_CHANGE
ELEMENT_ADDED
ELEMENT_REMOVED
ATTRIBUTE_CHANGED
TEXT_CHANGED
PAGE_NAVIGATED
PAGE_CLOSED
OBSERVER_ERROR
```

Every event is a summary, never full HTML. Values are length-bounded and
sensitive attribute names are redacted.

## 6. Lifecycle

```text
STOPPED -> INITIALIZING -> READY -> STOPPING -> STOPPED
                  |          |          |
                  v          v          v
                 ERROR <----+---------> ERROR
```

Application startup initializes logging, directories, SQLite, and events. It
does **not** launch Chrome. Browser lifecycle is commanded explicitly through
the CLI.

Application shutdown disconnects browser/engine contracts. It does not terminate
managed Chrome, so a subsequent CLI command can inspect it; `browser stop` is the
explicit termination path.

## 7. Execution safety

Every future mutating action must pass `ExecutionGuard`. In Phase 2 all mouse
actions remain blocked by configuration and phase boundary. The placeholder
`WindowsMouseController` still contains no Win32 input call.

## 8. Configuration

Pydantic Settings precedence:

```text
defaults < .env < environment variables
```

Nested environment variables use `CHESS_AI_<SECTION>__<FIELD>`. Defaults include:

- execution disabled;
- CDP host loopback only;
- dedicated profile at `%LOCALAPPDATA%\NexusChess\ChromeProfile`;
- headful Chrome;
- bounded observer batch/queue/dedupe/text limits;
- unknown fields rejected.

## 9. Events, storage, logging

- SQLite stores application lifecycle events under `<data_dir>/chess-ai.db`.
- Browser registry lives at `<data_dir>/browser-state.json`.
- Observer control/statistics live at `<data_dir>/observer-state.json`.
- Structured JSON logs go to `<data_dir>/logs/chess-ai.log`.
- Browser page content is not written to logs.

## 10. Dependency rules enforced by tests

`tests/unit/test_architecture.py` parses imports and checks:

1. no circular module imports;
2. `core` does not import browser/engine/perception/chess/execution/CLI/bootstrap;
3. `engine` does not import execution or browser code;
4. `browser` does not import chess rules or engine code;
5. `execution` does not import chess strategy or engine code;
6. `contracts.py` depends on no other application subsystem.

## 11. Known limits

- Canvas contents are visual-only; DOM inspection cannot read pixels.
- Closed shadow roots are not observable.
- Cross-origin iframe observation is best-effort and depends on browser/Playwright
  access boundaries.
- Cross-process stop/statistics are cooperative files, not a network control
  channel.
- Headless Chrome is supported for testing; default user operation is headful.
- Performance numbers in the Phase 2 report measure the Python observer process,
  not Chrome's full process-tree CPU.

## 12. Phase boundaries

| Phase | Architecture change |
| --- | --- |
| 1 | Foundation, CLI, safety, storage, contracts |
| 2 | CDP, tabs, page inspection, MutationObserver |
| 3 | Board-to-FEN and Stockfish, still no mouse |
| 4 | Perception and guarded mouse execution |
| 5 | Bounded autonomous loop |
| 6 | Optimization, release, p95 proof |
