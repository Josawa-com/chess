# Autonomous Loop

`game/game_loop.py` runs a bounded cycle. Concrete browser, engine, perception,
and mouse work stays in `GameOrchestrator`.

## Cycle contract

```text
before_cycle:
  stop signal? emergency latch? pause? -> stop/wait/continue
observe_stable:
  DOM event wakeup, then N consistent fingerprints
reconcile:
  FEN, side, history, piece map, completeness
  -> VALID or pause/resync; game over -> finish
turn_manager:
  only the configured player color may analyze/execute
analyze:
  persistent Stockfish AnalysisManager
  -> compare position ID after analysis; stale -> discard/pause
validate:
  root FEN unchanged, position ID matches, UCI legal
mode:
  observe -> wait
  analysis -> record decision, wait
  execute -> authorize -> execute -> verify
verify:
  exact FEN + move history; uncertain -> re-observe, never re-click
accept:
  persist move, checkpoint, updated position; next cycle
```

## Stability

`GameMonitor` waits for a DOM mutation event (event-driven). It then takes two or
more observations separated by `stable_interval_ms`; only consistent fingerprints
are accepted. If the platform produces no event, there is a bounded low-frequency
fallback (`idle_poll_ms`), never a high-frequency screenshot loop.

Animation, incomplete observations, or changing FENs are `UNSTABLE`; they do not
reach analysis.

## Turn ownership

The current FEN side-to-move is authoritative. A white player at the start
observes/analyzes; a black player waits for the opponent's first move. An
in-progress FEN is never reset to the initial position. `TurnManager` returns
`is_player_turn`; non-player turns wait without generating a move.

## Stale analysis

Every decision carries the FEN and position ID that produced it. After Stockfish
returns, the orchestrator re-observes. If the position ID/FEN changed, it raises
`StaleAnalysisError`, records the event, and pauses; the old decision is never
executed.

## Bounds

- `max_cycles` and `max_plies` bound a session.
- `max_recoveries` bounds recovery attempts.
- analysis time, MultiPV, observation timeout, opponent timeout, and polling are
  configured.
- Stop/emergency paths always terminate the loop and release input.
