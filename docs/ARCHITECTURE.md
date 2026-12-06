# NEXUS CHESS AI — Architecture

Status: **Phase 4 — Perception & Guarded Mouse Execution**.

Phases 1–3 remain intact. Phase 4 adds local MSS/OpenCV perception, calibration,
template recognition, coordinate mapping, and guarded Windows `SendInput` for an
explicitly authorized loopback fixture. Phase 5 (autonomous loop) has not
started.

## 1. Purpose and scope

NEXUS CHESS AI is a local Windows 11 terminal application that:

1. observes a chessboard in an authorized browser tab;
2. reconstructs and validates the chess position;
3. analyzes it with a persistent local Stockfish UCI process;
4. reports actual engine evaluation and variations;
5. can execute one verified move on an explicitly authorized local fixture.

Phase 4 adds screenshot capture, board detection, calibration, piece recognition,
DOM/vision reconciliation, coordinate mapping, guarded mouse execution, and
post-move verification. It does **not** choose moves in the execution layer,
execute on remote origins, or run an autonomous loop.

## 2. Layer model

```text
L3  INTERFACE      cli/commands.py, Rich output
L2  COMPOSITION    bootstrap.py
L1  CORE           lifecycle, config, events, logging, safety, storage
                    |
        +-----------+-----------+----------------+-----------+
        |                       |                |           |
     browser/                chess/           engine/     perception/
     CDP/tabs/DOM       python-chess domain   UCI        MSS + OpenCV
        |                       |                |           |
        +-----------+-----------+----------------+-----------+
                    contracts.py
                              |
                         execution/
                    guarded SendInput, mapping
```

Rules:

- `core` does not import browser/chess/engine/CLI/bootstrap.
- `browser` does not import chess rules or engine.
- `chess` does not import engine, browser, execution, or CLI.
- `engine` does not import browser or execution.
- `perception` does not import engine, execution, or CLI.
- `execution` never determines chess strategy. It may consume a validated
  `BoardObservation`/FEN and a calibration, but not engine analysis.
- All browser and engine work is async-first; capture/input calls run in worker
  threads where appropriate.

Architecture tests parse imports and fail on forbidden dependencies or cycles.

## 3. Browser layer (Phase 2)

Phase 2 remains unchanged:

- dedicated Chrome process and profile;
- loopback-only CDP;
- ownership registry with PID/creation-time checks;
- Playwright `connect_over_cdp()`;
- stable CDP target IDs;
- bounded page/DOM inspection;
- real MutationObserver batching, dedupe, throttling, queue limits, and stats;
- iframe and open-shadow best effort.

Phase 3 consumes `PageSnapshot` from this layer. It does not create another
browser observer or modify the page.

## 4. Chess position model

`chess/` is a python-chess-backed domain:

```text
fen_manager.py       six-field FEN parse/validate/normalize
board_state.py       board + initial FEN + SAN/UCI history
position_processor.py high-level position operations
move_validator.py    SAN/UCI legality and conversion
game_history.py      PGN parsing, serialization, replay
game_status.py       check/checkmate/stalemate/draw/repetition
notation.py          human-readable notation
```

Python-chess is the source of truth for legal moves, castling, en passant,
promotion, checks, mate, stalemate, repetition, clocks, and outcomes. NEXUS does
not reimplement chess rules.

FEN handling preserves all six fields. A FEN is valid only if python-chess accepts
it as a legal position (not merely eight board rows).

## 5. Browser-to-chess adaptation

```text
PageSnapshot (Phase 2)
  -> ChessPageAdapter (platform-specific)
  -> BoardObservation
  -> reconciliation / confidence
  -> validated BoardState
```

`LocalFixtureChessAdapter` is intentionally platform-specific. A universal CSS
selector is not assumed.

Priority for reconstruction:

1. current FEN exposed by the source;
2. initial FEN + replayable move history;
3. validated SAN/UCI history with known initial position;
4. DOM piece placement only.

Piece-only observations are marked `INCOMPLETE`; castling rights, en passant,
halfmove clock, fullmove number, and repetition history are explicitly unknown.
A synthetic FEN is allowed only for exploratory analysis with warnings and
`analysis_ready=false`.

If exposed FEN, counted pieces, side to move, or history replay disagree, the
result is `POSITION_DESYNC` with a non-zero confidence failure. No automatic move
selection or execution is allowed from a desynchronized position.

## 6. Engine manager

`engine/` uses one persistent UCI process per manager.

Lifecycle:

```text
STOPPED -> STARTING -> READY -> ANALYZING -> READY
                         |          |
                         v          v
                       ERROR <------+
```

Responsibilities:

- verified Stockfish discovery;
- async `popen_uci`;
- UCI handshake and identification;
- option discovery and validated configuration;
- one analysis at a time via lock;
- time/depth/nodes limits and MultiPV;
- timeout, cancellation, crash detection;
- restart and graceful shutdown.

Options are never assumed. The manager reads the engine's advertised options and
raises if Threads/Hash/MultiPV are outside bounds. MultiPV is managed by
python-chess at analysis time rather than configured as a static option.

## 7. Analysis

```text
EngineManager.analyse()
  -> raw python-chess info
  -> AnalysisManager parser
  -> AnalysisResult + MultiPVLine[]
  -> ThreatAnalyzer
  -> Rich terminal output
```

`AnalysisResult` records both White-perspective and side-to-move scores. Scores
are never mixed silently. Principal variations are replayed on the source board
and converted to SAN; illegal/truncated continuations are warned.

Threat annotations are conservative. They may confirm current check, checkmate,
forced mate, material loss, or a tactical PV; "possible attack" is explicitly
marked possible. They do not replace Stockfish's search.

## 8. CLI and persistence

Chess CLI commands use the Phase 2 browser connector for `board observe` and
`board reconcile`. The last observation is stored in
`<data_dir>/board-state.json`.

Engine analysis commands start a short-lived CLI process with a persistent
engine within that command. The engine is reused across multiple analyses in one
`AnalysisManager`; it is not recreated per analysis.

## 9. Phase 4 perception and execution

```text
MSS frame + monitor origin
  -> BoardDetector (color mask + 8x8 grid validation)
  -> Calibration (bbox, monitor, DPI, viewport)
  -> PieceRecognizer (local templates, 64 squares)
  -> VisualReconciler (DOM vs vision)
  -> BoardObservation (COMPLETE / INCOMPLETE / POSITION_DESYNC)
  -> ExecutionAuthorizer (mode, origin, tab, PID, calibration, FEN, rate)
  -> MoveExecutor (click or drag via SendInput)
  -> ExecutionVerifier (re-observe exact FEN)
```

Execution is loopback-only and disabled by default. A rejection never sends
input. Post-move verification is mandatory for `SUCCESS`. See
[EXECUTION_SAFETY.md](EXECUTION_SAFETY.md).

## 10. Security

- Stockfish path is PE-validated; optional SHA-256 pin is enforced.
- `shell=False`; executable arguments are a list.
- No engine command originates from web content.
- FEN/PGN lengths and history moves are bounded.
- Malformed PGN/FEN and illegal positions fail closed.
- Engine timeout and crash paths are explicit.
- Mouse execution is disabled by default, loopback-only, explicitly authorized,
  calibration-bound, and rate-limited.
- Mouse buttons are released on failure paths; only tracked buttons are released.
- No credential access, remote execution, or autonomous loop exists.
- Page/screenshot data remains untrusted input.

## 11. Known limits

- Stockfish process is persistent only inside a manager/CLI command, not a
  cross-command daemon.
- Position-only FEN metadata is synthetic and not execution-safe.
- Browser adapter currently targets the local fixture; other sites need
  dedicated adapters.
- Computer vision is screenshot-based and theme-specific; occlusion/partial
  boards are rejected rather than guessed.
- Vision alone cannot supply castling rights, en-passant, clocks, or history.
- CPU/RSS for process trees is measured only in performance tests using Windows
  APIs, not in production telemetry.
- Phase 6 owns the p95 < 5 s end-to-end target.

## 12. Phase boundaries

| Phase | Status |
| --- | --- |
| 1 Foundation & CLI | Complete |
| 2 Chrome/CDP observer | Complete |
| 3 Chess intelligence + Stockfish | Complete |
| 4 Perception + guarded mouse execution | Complete |
| 5 Autonomous loop | Not started |
| 6 Optimization/release | Not started |
