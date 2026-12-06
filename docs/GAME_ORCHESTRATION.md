# Game Orchestration

Phase 5 composes the existing Phase 1–4 components. It does not create a second
browser observer, engine, perception pipeline, or mouse backend.

## Components

| File | Responsibility |
| --- | --- |
| `game/orchestrator.py` | dependency-injected lifecycle, browser/calibration/color setup, operations, shutdown |
| `game/game_loop.py` | bounded cycle: observe → reconcile → turn → analyze → validate → authorize → execute → verify |
| `game/game_context.py` | mutable session context, locks, pending attempts, metrics |
| `game/game_models.py` | modes, phases, colors, changes, interference, decisions, records |
| `game/state_machine.py` | explicit validated transitions |
| `game/session_manager.py` | SQLite record/move/event persistence, lock, control, checkpoints |
| `game/session_registry.py` | single active session per target via a local lock file |
| `game/session_control.py` | cross-process pause/resume/stop signal file |
| `game/game_monitor.py` | event-driven + stable-confirmation observation |
| `game/opponent_monitor.py` | change detection while waiting for opponent |
| `game/position_change_detector.py` | fingerprints and change classification |
| `game/color_detector.py`, `player_color.py` | orientation-based color evidence and explicit confirmation |
| `game/turn_manager.py`, `turn_observer.py` | whose turn it is |
| `game/idempotency.py` | single-flight pending action registry |
| `game/interference_detector.py`, `recovery_manager.py`, `checkpoint_manager.py` | interference, bounded recovery, durable checkpoints |

## Composition root

`bootstrap.create_game_orchestrator(settings, ...)` injects:

- `ChromeConnector` (Phase 2),
- `LocalFixtureChessAdapter` (Phase 3),
- `PerceptionManager` + `CalibrationManager` (Phase 4),
- `AnalysisManager` (persistent Phase 3 Stockfish),
- `WindowsMouseController` + `MoveExecutor` (Phase 4),
- `ExecutionGuard` + `EmergencyStop`,
- `Database` + `SessionManager`.

Tests may inject fakes. Real sessions use the same real components as the
corresponding Phase 1–4 tests.

## Start sequence

1. acquire the single-session target lock;
2. create the session record;
3. connect or launch the managed browser and select/navigate the fixture;
4. activate the browser window;
5. establish/fresh-check calibration;
6. start the DOM observer;
7. observe the board and resolve player color from verified orientation;
8. persist the initial FEN, position ID, mode, color, and tab;
9. run the bounded game loop.

## Cycle

See [AUTONOMOUS_LOOP.md](AUTONOMOUS_LOOP.md).

## Modes

- `OBSERVE_ONLY`: observe and wait; no analysis, no input.
- `ANALYSIS_ONLY`: analyze and record candidate decisions; no input.
- `AUTHORIZED_SANDBOX_EXECUTION`: analyze, validate, authorize, execute, verify.
  Only loopback/local-fixture targets are accepted by the CLI and orchestrator.

Remote targets are observe-only by construction. There is no policy-bypass flag.

## Terminal output

`chess-ai start` prints actual session/browser/position/event/engine/execution
sections from the persisted record. It never prints illustrative placeholder
values.
