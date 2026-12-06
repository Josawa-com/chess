# Phase 5 Test Report — Autonomous Chess Orchestration & Game Loop

Status: **COMPLETE**

Phase 6 has **not** been started. Every result below comes from commands and real
tests run on the local Windows machine in this session.

## 1. Actual Phase 5 architecture

`game/` composes the existing stack through dependency injection:

```text
ChromeConnector / LocalFixtureChessAdapter   (Phase 2/3)
  -> GameOrchestrator
  -> GameMonitor (DOM event + stable fingerprint confirmation)
  -> PositionChangeDetector / TurnManager
  -> FenManager + observation_reconciler + game_status
  -> AnalysisManager (persistent Stockfish)
  -> GameStateMachine -> ExecutionAuthorizer -> MoveExecutor
  -> ExecutionVerifier -> SessionManager / SQLite / checkpoint
```

The executor never creates a second browser, engine, perception stack, or mouse
backend. `bootstrap.create_game_orchestrator()` constructs the real dependencies.

## 2. New and modified files

New package files include `game/orchestrator.py`, `game_loop.py`,
`game_context.py`, `game_models.py`, `game_events.py`, `game_monitor.py`,
`opponent_monitor.py`, `position_change_detector.py`, `turn_manager.py`,
`turn_observer.py`, `color_detector.py`, `player_color.py`,
`state_machine.py`, `session_manager.py`, `session_registry.py`,
`session_control.py`, `checkpoint_manager.py`, `recovery_manager.py`,
`interference_detector.py`, `idempotency.py`.

Modified: `config.py` (GameSettings), `storage/database.py` (session/event/move
tables), `bootstrap.py`, `version.py` (0.5.0 / phase 5), `errors.py`,
`cli/commands.py`, `cli/output.py`, `browser/page_inspector.py`,
`chess/browser_position_adapter.py`, the execution fixture, `.env.example`, and
project docs.

## 3. State machine

All 19 required phases are implemented in an explicit transition map. Tests
validate the full success path, illegal shortcuts (IDLE → EXECUTING), analysis
before execution, stop, failure → error → stop, and no execution after stop.
There is no wildcard transition.

## 4. Player color management

`color_detector.py` uses only verified board orientation, calibration
orientation, and page orientation hints. It does not infer color from king/queen
placement. Explicit `--color` and user confirmation resolve ambiguity. Conflicting
orientation evidence raises `PlayerColorAmbiguousError` rather than guessing.

## 5. Opponent move detection

`GameMonitor` is event-driven via the Phase 2 DOM observer, then confirms two or
more consistent fingerprints separated by the configured interval. There is a
bounded low-frequency fallback, not a high-frequency screenshot poll.
`PositionChangeDetector` classifies:

- no change,
- transient/unstable,
- legal opponent move (history replay + FEN match),
- illegal history,
- manual/user interaction,
- game over.

## 6. Position reconciliation

Every cycle parses the current FEN with `FenManager`, reconciles observed piece
placement/side/FEN through `observation_reconciler`, and stores the reconciliation
result. Incomplete/desynced observations never reach analysis and trigger pause/
bounded recovery. Every observation carries a position ID/fingerprint.

## 7. Stockfish integration

`AnalysisManager` and its persistent `EngineManager` are reused; no new engine was
created. Decisions record session ID, position ID, FEN, side, start/finish times,
engine name, time limit, MultiPV, evaluation, depth, and SAN/UCI. After analysis,
the board is re-observed; a changed position raises `StaleAnalysisError` and the
result is discarded. Engine failure raises `AnalysisFailedError`; no manual move
is substituted.

## 8. Execution authorization

Execution requires sandbox mode, loopback origin, matching target/tab/process,
fresh calibration, complete analysis-ready FEN, legal move, guard pass, and no
emergency latch. `MoveExecutor` revalidates authorization and calibration.
Remote/competitive-human targets are not executable. There is no policy-bypass
flag. Unit tests prove analysis-only and remote origins cannot execute.

## 9. Duplicate prevention and concurrency

- `SessionRegistry` allows one active session per target (lock file + live PID).
- `asyncio.Lock` serializes analysis and execution.
- Position IDs and idempotency keys (`session:position:move`) are reserved in a
  single-flight registry.
- A reserved/successful/uncertain move cannot be reserved again.
- Failed pre-click attempts may be retried; an uncertain click is never re-clicked.
- DOM events are deduped by the Phase 2 observer and stable fingerprint
  confirmation.

## 10. Recovery system

`InterferenceDetector` detects tab/page/zoom/monitor/calibration changes, browser
or engine loss, unexpected positions, and cursor movement during execution.
`RecoveryManager` returns `CONTINUE`, `RESYNC`, `PAUSE`, or `STOP` and is bounded
by `max_recoveries`. A manual board change is classified `USER_INTERACTION`,
pauses the session, and is never treated as a system move. Checkpoints are
written per accepted move.

## 11. Emergency stop result

`chess-ai stop` and `chess-ai session emergency-stop` engage the persisted latch,
write a local stop control signal, stop the loop, release tracked mouse buttons,
and persist/audit the final state. The latch is not cleared automatically.
Phase 4 real emergency button release still passes.

## 12. Local fixture end-to-end result

The real white-flow test:

1. starts the localhost python-chess fixture,
2. launches real headful Chrome,
3. captures/calibrates the real screenshot,
4. observes the fixture DOM,
5. runs real Stockfish,
6. validates the selected move,
7. executes it with real Windows `SendInput`,
8. verifies the resulting FEN/history,
9. simulates a legal opponent reply through the fixture,
10. analyzes/executes/verifies a second move,
11. stops gracefully and verifies SQLite history.

Result: **PASS**.

## 13. White color-flow result

White starts at the initial position, is detected from verified orientation,
analyzes and executes its first move, then waits for black. With a simulated
legal black reply, it observes the change, reconciles, analyzes, executes,
verifies, and updates the session. Result: **PASS**. No move is generated while
it is Black's turn.

## 14. Black color-flow result

The fixture is rendered black-oriented. At the initial position (White to move)
the session waits without generating a move. After a simulated White `e2e4`, the
observer detects the change, reconciles the new position, analyzes, executes, and
verifies Black's real mouse move. Result: **PASS**.

## 15. Game termination result

Unit tests cover checkmate, stalemate, insufficient material, seventy-five-move,
fivefold repetition, claimable threefold/fifty-move differences, platform
resignation/timeout/abandonment, and engine-evaluation-only positions. A real
checkmate fixture session finished as `CHECKMATE` with zero analysis/execution.
Result: **PASS**.

## 16. History persistence result

SQLite `game_sessions`, `game_events`, and `game_moves` are written. The real
white-flow test verifies stored move rows, opponent-move events, and session
records after the run. `session status/position/history/logs/report` read this
data. Result: **PASS**.

## 17. Stability test results

A real 50-cycle observation + Stockfish analysis run on the local fixture:

```json
{"metric":"phase5_50_cycle_stability","cycles":50,"unique_positions":1,
 "observation_mean_ms":784.22,"observation_p95_ms":876.94,
 "analysis_mean_ms":103.24,"analysis_p95_ms":114.42,
 "python_memory_delta_mb":1.28,"python_peak_mb":3.65}
```

No duplicate positions/moves, no concurrent execution, browser remained
responsive, engine remained reusable, and shutdown/cleanup completed. Human
cursor interference can block real mouse attempts; the tests report that as
BLOCKED rather than mock PASS. The final full run had no such skip.

## 18. Performance benchmarks

Measured one real authorized cycle:

```json
{"metric":"phase5_real_cycle","observation_ms":169.51,
 "stable_confirmation_ms":169.51,"reconciliation_ms":0.42,
 "analysis_ms":898.0,"validation_ms":0.31,
 "execution_ms":1791.33,"verification_ms":0.08,
 "total_ms":2859.65,"termination":"MAX_PLIES","executed_moves":["e4"]}
```

Total cycle was **2.86 s**, under the long-term 5 s target on this machine for
this local scenario. This is a Phase 5 measurement, not a Phase 6 production p95
claim.

## 19. Unit tests

Phase 5 unit coverage includes lifecycle/state transitions, color resolution,
turns, fingerprints/change classification, stable observation, event wakeup,
duplicate prevention, recovery, interference, session lock/control/persistence,
checkpoints, game-loop branches, stale analysis, engine failure, execution policy,
and termination classification.

## 20. Integration tests

Real integration coverage includes:

- white flow with two verified plies and persistence,
- black wait → opponent move → verified engine move,
- already-in-progress FEN (not reset),
- real checkmate termination without analysis/execution,
- real CLI `start` subprocess executing one authorized move,
- 50-cycle stability,
- performance cycle,
- Phase 4 real perception/SendInput regressions.

## 21. Regression tests

```text
uv run pytest -q
409 passed in 271.74s (0:04:31)
```

All Phase 1–4 tests still pass. Phase-boundary assertions were updated only where
they encoded "Phase 4/5 is not implemented".

## 22. Security tests

- remote execute rejected in CLI and orchestrator,
- analysis-only cannot execute,
- disabled mouse mode cannot start execute,
- stale analysis discarded,
- duplicate/idempotent moves blocked,
- emergency latch blocks execution,
- no credentials/cookies/page storage access,
- local-only control files; no global keyboard hook; no policy bypass.

## 23. Total results

| Result | Count |
| --- | --- |
| PASS | **409** |
| FAIL | **0** |
| SKIPPED / BLOCKED | **0** in the final full run |

The real desktop, Chrome, Stockfish, and SendInput tests were available and ran.
The tests contain BLOCKED guards for missing desktop/Chrome/Stockfish or external
cursor interference; none were triggered in the final run.

## 24. Ruff and type checking

```text
uv run ruff check src tests  -> All checks passed!
uv run mypy                  -> Success: no issues found in 109 source files
```

## 25. Known limitations

- Execution is gated to loopback/local-fixture; a remote competitive-human site
  is not supported for execution.
- The adapter remains fixture-specific; other sites need dedicated adapters.
- Claimable draws (threefold/fifty-move) are distinguished from automatic
  finishes and are not treated as automatic game over without platform status.
- Promotion execution requires a mapped promotion widget; the fixture's
  auto-promotion path is not a generic platform UI.
- Real mouse tests can be disturbed by physical cursor movement; they report
  BLOCKED instead of falsely passing.
- Stockfish start/analysis overhead dominates a short first cycle.
- Phase 6 owns broader performance optimization, packaging, and release.

## 26. How to run

```powershell
uv sync --python 3.12 --group browser --group perception
uv run ruff check src tests
uv run mypy
uv run pytest -q

# Real local session
uv run python tests/fixtures/chess_execution/server.py --port 8765
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "enabled"
uv run chess-ai start --color white --target local-fixture --mode execute `
  --url http://127.0.0.1:8765/index.html --max-cycles 10

uv run chess-ai session status
uv run chess-ai session report
```

## 27. Acceptance criteria status

| # | Criterion | Status |
| --- | --- | --- |
| 1 | Game orchestrator works | PASS |
| 2 | State machine validated | PASS |
| 3 | Player color determined | PASS |
| 4 | Turn manager works | PASS |
| 5 | Observer detects board changes | PASS |
| 6 | Position stabilization works | PASS |
| 7 | Position reconciliation works | PASS |
| 8 | Persistent Stockfish used | PASS |
| 9 | Candidate move validated | PASS |
| 10 | Stale analysis blocked | PASS |
| 11 | ExecutionGuard works | PASS |
| 12 | Authorized local fixture move executes | PASS |
| 13 | ExecutionVerifier confirms result | PASS |
| 14 | Duplicate execution prevented | PASS |
| 15 | Human interference handled | PASS |
| 16 | Recovery works | PASS |
| 17 | Game over detected | PASS |
| 18 | Game history stored | PASS |
| 19 | Emergency stop works | PASS |
| 20 | No play after game over | PASS |
| 21 | Phase 1–4 regressions pass | PASS |
| 22 | Stability evidence | PASS |
| 23 | Actual performance results | PASS |
| 24 | Documentation complete | PASS |
| 25 | No unsupported claims | PASS |

Phase 5 stops here. Phase 6 has not been started.
