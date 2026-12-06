# Phase 3 Test Report — Chess Intelligence & Stockfish Engine

**Date:** 2026-12-06
**Platform:** Windows 11, CPython 3.12.16, uv 0.13.12
**Chrome:** 157.0.8103.81
**Playwright:** 1.65.3
**Stockfish:** Stockfish 19 (official GitHub release)
**python-chess:** 1.11.2 (`python-chess 1.999`)
**Project root:** `C:\Users\bahar\OneDrive\Documents\rezka\aicatur`
**Status:** Phase 3 complete. Phase 4 not started.

Every claim was produced by running the code. Real Stockfish and real Chrome
tests were executed; they were not simulated with fakes in the final run.

## 1. Pre-implementation audit

| Check | Result |
| --- | --- |
| Phase 1+2 regression before changes | **130 passed** |
| Ruff before changes | Passed |
| mypy before changes | Passed (41 source files) |
| Stockfish installed | Not initially |
| python-chess installed | Not initially |
| Chrome Phase 2 CDP | Working |

Phase 2 browser observation was confirmed functional before Phase 3. No fake
BrowserObserver was accepted as evidence.

## 2. Stockfish installation and integrity

Official source:

```text
https://github.com/official-stockfish/Stockfish/releases/tag/sf_19
asset: stockfish-windows-x86-64-universal.zip
published: 2026-09-05
```

Verification:

```text
zip SHA-256:
3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7

GitHub release asset digest: matched
executable: engines/stockfish/stockfish.exe
executable SHA-256:
45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0
```

The binary was not executed until the zip digest matched. Stockfish is GPLv3 and
the binary is git-ignored. Details: `engines/stockfish/README.md`.

## 3. Final quality gate

| Check | Command | Result |
| --- | --- | --- |
| Ruff | `uv run ruff check src tests` | **All checks passed** |
| mypy | `uv run mypy` | **Success: no issues found in 65 source files** |
| Full suite | `uv run pytest -q` | **188 passed** |
| Real Stockfish | `uv run pytest tests/integration/test_stockfish_real.py -q` | **3 passed** |
| Browser→chess | `uv run pytest tests/integration/test_browser_chess.py -q` | **2 passed** |
| Engine performance | `uv run pytest tests/performance/test_engine_performance.py -s` | **1 passed** |

Counts:

| Status | Count |
| --- | --- |
| Passed | 188 |
| Failed | 0 |
| Skipped | 0 |
| Blocked | 0 |

No test skipped because both Chrome and Stockfish were available.

Test grouping:

- Unit: **146**
- Integration: **40**
- Performance: **2**

Phase 3 added 58 tests to the 130 Phase 1/2 regressions.

## 4. Unit test coverage

### Chess logic — 16

- standard starting position;
- six-field FEN round trip;
- castling rights / en passant / clocks;
- invalid FEN;
- illegal position;
- synthetic position-only FEN;
- SAN and UCI legality;
- castling;
- en passant;
- promotion;
- check / checkmate / stalemate;
- insufficient material;
- threefold repetition;
- PGN parse/serialize;
- malformed/illegal PGN;
- move replay and position processor.

### Engine/analysis — 10

- fake UCI lifecycle;
- option discovery/application;
- readiness;
- timeout;
- crash;
- restart;
- MultiPV parsing;
- score perspective;
- mate scores;
- threat annotations.

### Browser→chess adaptation — 7

- complete current-FEN observation;
- history reconstruction;
- position-only incomplete metadata;
- desync detection;
- invalid FEN handling;
- missing root;
- reconciliation.

Plus Phase 1/2 unit tests: config, architecture, browser, safety, storage,
events, CLI support, etc. Phase 3 also adds 7 engine-discovery and 4 UCI-option unit tests.

## 5. Integration test coverage

### Real Stockfish — 3

1. launch persistent engine;
2. UCI handshake and identification;
3. read actual options;
4. apply Threads=2 / Hash=128 / ShowWDL;
5. analyze start position;
6. mate-in-one (Rd8#);
7. mate-in-two tactical position;
8. check position;
9. MultiPV 3;
10. timeout cancellation and recovery;
11. same PID reused across analyses;
12. graceful shutdown with no orphan.

### Real browser → chess — 2

Using local HTTP only:

1. launch managed headless Chrome;
2. connect via Phase 2 CDP;
3. inspect through Phase 2 PageInspector;
4. adapt to BoardObservation;
5. verify current FEN;
6. verify normal move / capture / check / checkmate / castling / en passant /
   promotion / stalemate / draw;
7. compare against python-chess;
8. detect deliberate desync;
9. handle position-only incomplete metadata.

### CLI chess - 7

- `board validate` valid and invalid;
- `engine locate`;
- `engine test` with real UCI;
- `analyze` real engine CLI;
- `board observe` → `board status` → `board fen` → `board reconcile` with Chrome.
- no-observation error paths;
- `analyze --pgn` and `analyze --file`;
- `engine configure`.

## 6. Real engine evidence

Engine found:

```text
Path:   ...\engines\stockfish\stockfish.exe
Source: engines/stockfish
Name:   Stockfish 19
Author: the Stockfish developers (see AUTHORS file)
Options: 19
```

Advertised options included:

```text
Threads         spin default 1  min 1   max 1024
Hash            spin default 16 min 1   max 33554432
MultiPV         spin default 1  min 1   max 256
UCI_ShowWDL     check default false
Skill Level     spin default 20 min 0   max 20
```

Applied configuration:

```text
Threads: 2
Hash: 128 MB
MultiPV: analysis-time 1–3
ShowWDL: true
```

## 7. Actual analysis output

Command:

```powershell
uv run chess-ai analyze --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1" --time 0.5 --multipv 3
```

Observed:

```text
Engine: Stockfish 19
Status: READY
Threads / Hash: 2 / 128 MB
MultiPV: 3

Side to move: WHITE
Check: NO
Legal moves: 20
Material: +0.00

Evaluation: +0.35 (White) / +0.35 (side to move)
Best move: e4
UCI: e2e4
Depth: 17
Seldepth: 32
Nodes: 844,923
NPS: 1,689,846
Time: 0.562 s

PV:
e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O c3 d6 d4 Bg4 d5 Na5 Bc2 c6 h3 Bh5 g4

Alternative lines:
1. e4  +0.35
2. d4  +0.29
3. Nf3 +0.26
```

These numbers came from the real engine and are not fixed demo data. Values vary
by run and machine.

## 8. MultiPV

Real MultiPV 3 produced three actual engine lines. Unit/fake tests verify parsing,
and real integration verifies the option is passed through python-chess.

## 9. Browser-to-chess results

Fixture scenarios all passed:

| Scenario | Result |
| --- | --- |
| start | COMPLETE, FEN verified |
| normal move | COMPLETE |
| capture | COMPLETE |
| check | COMPLETE, `check=True` |
| checkmate | COMPLETE, `checkmate=True` |
| castling | COMPLETE, castling rights preserved |
| en passant | COMPLETE |
| promotion | COMPLETE, promoted queen |
| stalemate | COMPLETE |
| insufficient-material draw | COMPLETE |
| deliberate desync | `POSITION_DESYNC`, analysis_ready=false |
| position only | `INCOMPLETE`, synthetic metadata warnings |

The fixture is served locally; no public chess website was used.

## 10. Reconciliation

- Current FEN is preferred over piece-only inference.
- Initial FEN + SAN history is replayed legally.
- Piece map, side to move, and FEN are compared.
- Mismatch produces `POSITION_DESYNC`, confidence 0, and no verified analysis
  claim.
- `board reconcile` exits non-zero on desync.

## 11. Engine performance

Final measured run:

```json
{
  "engine_name": "Stockfish 19",
  "threads": 2,
  "hash_mb": 128,
  "startup_and_handshake_ms": 413.23,
  "first_analysis_total_ms": 191.79,
  "reused_analysis_avg_ms": 16.99,
  "tactical_analysis_total_ms": 69.50,
  "fen_validation_avg_ms": 0.4456,
  "pgn_parse_avg_ms": 3.7396,
  "engine_cpu_seconds": 0.453,
  "engine_rss_mb": 394.6,
  "python_heap_peak_kb": 2058.7,
  "engine_reused": true,
  "multipv": 3,
  "first_best_move": "e4",
  "first_eval": "+0.23",
  "tactical_best_move": "Qg6"
}
```

Conditions: Windows 11, local positions, 2 Threads, 128 MB Hash. Reused analysis
is faster partly because of Stockfish hash reuse. These measurements do not prove
the Phase 6 p95 end-to-end target.

## 12. Regression

All Phase 1 and Phase 2 tests remain green:

- 64 Phase 1 tests;
- 66 Phase 2 tests;
- Chrome/CDP launch, tabs, DOM observer, observer stop, cleanup;
- browser security/privacy;
- emergency stop and execution guard;
- no circular dependency;
- no GUI and no mouse execution.

Final total: **188 passed**.

## 13. Issues found and fixed

1. Stockfish was absent; downloaded official SF19, verified GitHub SHA-256,
   extracted only after digest match.
2. python-chess was optional; moved into core dependencies for Phase 3.
3. `chess.engine.popen_uci` returns `(transport, UciProtocol)`, not `(engine,
   transport)`; manager corrected.
4. python-chess manages MultiPV internally and rejects `configure(MultiPV)`;
   manager passes it to `analyse()` instead.
5. Stockfish emits benign `info string Using N threads`; library warning
   suppressed while real errors still raise.
6. `PageInspector` did not expose piece/data-square attributes and truncated
   chess metadata; query and bounded chess metadata extraction extended.
7. PGN parser accepted arbitrary text as an empty default game; now rejects
   PGNs with neither meaningful headers nor moves.
8. Engine timeout/crash tests needed fake transport and PID reuse; added.
9. CLI tests needed engine/board commands and real fixtures.
10. Phase 1/2 tests updated for Phase 3 version/state expectations.

## 14. Known limitations

- Stockfish is persistent within an `EngineManager`, not a daemon shared across
  separate CLI invocations.
- Only the local fixture has a concrete `ChessPageAdapter`; other sites require
  dedicated adapters.
- Position-only FEN omits castling, en passant, clocks, and repetition history.
- Canvas perception and mouse execution are Phase 4.
- Engine RSS includes the 128 MB hash plus NNUE and process overhead.
- No p95 end-to-end gameplay benchmark exists yet.
- GPL Stockfish redistribution requires license compliance.

## 15. How to run

```powershell
cd C:\Users\bahar\OneDrive\Documents\rezka\aicatur
uv sync --python 3.12 --group browser

uv run chess-ai engine locate
uv run chess-ai engine status
uv run chess-ai engine test
uv run chess-ai engine configure

uv run chess-ai board validate --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
uv run chess-ai analyze --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1" --time 2 --multipv 3
uv run chess-ai analyze --pgn game.pgn
uv run chess-ai analyze --file position.fen

# Browser-to-chess requires Chrome and an adapter-compatible local fixture.
uv run chess-ai browser launch
uv run chess-ai board observe
uv run chess-ai board status
uv run chess-ai board fen
uv run chess-ai board reconcile
uv run chess-ai browser stop
```

Quality gate:

```powershell
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run pytest tests/performance -q -s
```
