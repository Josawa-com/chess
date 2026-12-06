# Analysis Engine

## 1. API

```python
bundle = await analysis_manager.analyze_fen(
    fen,
    limit=SearchLimit(time_s=2.0, depth=18, nodes=None),
    multipv=3,
)
```

Equivalent board API:

```python
bundle = await analysis_manager.analyze_board(board, limit=..., multipv=...)
```

PGN API:

```python
bundle = await analysis_manager.analyze_pgn(pgn_text, ...)
```

The manager reuses one persistent engine process and serializes analyses.

## 2. Result model

`AnalysisResult` includes:

- FEN and side to move;
- best move UCI and SAN;
- evaluation and evaluation type;
- White-perspective and side-to-move scores;
- mate distance for both perspectives;
- depth and selective depth;
- nodes and NPS;
- elapsed time;
- principal variation in SAN and UCI;
- MultiPV lines;
- material balance;
- check and legal move count;
- engine name/version;
- warnings.

## 3. Score perspective

python-chess returns `PovScore` relative to the side to move. NEXUS converts:

```text
score_cp_white = score.pov(WHITE)
score_cp_stm   = score.pov(board.turn)
```

Display examples:

```text
+0.35 (White) / +0.35 (side to move)
-0.35 (White) / +0.35 (side to move if Black to move)
#+2 (White) / #+2 (side to move)
#-2 (White) / +2 (side to move if Black to move)
```

White and side-to-move perspectives are never silently mixed.

## 4. MultiPV

- CLI accepts 1–3.
- Engine advertises its actual limit; manager validates it.
- python-chess manages the UCI MultiPV option during `analyse`.
- Alternative lines are actual engine lines, not synthetic alternatives.

## 5. Principal variation

The first move and the full PV are replayed on the source board. SAN conversion
stops at the first illegal move and adds a truncation warning. The output includes
both SAN and UCI for the main line.

## 6. Threat analyzer

Threat annotations are conservative:

- current check — confirmed from board;
- checkmate — confirmed;
- forced mate — confirmed from engine mate score;
- immediate checkmate threat — best move is mate;
- tactical continuation — sufficiently long PV with meaningful score;
- material loss — confirmed material deficit;
- possible attack — legal checking moves, marked possible;
- strategic pressure — engine score of at least one pawn.

These are annotations over real board state and engine output. They do not
replace the engine's evaluation.

## 7. Terminal output

Rich displays:

- engine identity, status, Threads/Hash, MultiPV;
- FEN, side, check, legal moves, material;
- evaluation with both perspectives;
- best SAN/UCI;
- depth, seldepth, nodes, NPS, time;
- principal variation;
- alternative MultiPV lines;
- threat annotations and warnings.

## 8. Failure handling

- Invalid FEN -> `InvalidFenError`.
- Missing engine -> `StockfishNotFoundError`/NOT CONFIGURED.
- Engine not ready -> `EngineNotReadyError`.
- Timeout -> stop search and `EngineTimeoutError`.
- Crash -> `EngineCrashError`, state ERROR.
- MultiPV outside 1–3 -> explicit error.

## 9. Performance (Phase 3 local run)

Stockfish 19, 2 Threads, 128 MB Hash:

```text
Startup + handshake        413.2 ms
First analysis (0.5s cap)  191.8 ms
Reused analysis average     17.0 ms
Tactical analysis           69.5 ms
FEN validation average       0.446 ms
PGN parse average            3.74 ms
Engine CPU                   0.453 s
Engine working set         394.6 MB
Engine reused              yes (same PID)
```

These are local measurements, not a guarantee for other hardware or the Phase 6
end-to-end chess-loop target.
