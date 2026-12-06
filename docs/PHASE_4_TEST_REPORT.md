# Phase 4 Test Report — Perception & Guarded Mouse Execution

Status: **COMPLETE**

Phase 5 has **not** been started. Every result below comes from commands run on
the actual local Windows machine in this session.

## 1. Objective and Phase 4-only scope

Phase 4 adds local screenshot perception, calibration, piece recognition,
coordinate mapping, guarded Windows `SendInput`, local-fixture move execution,
post-move verification, safety controls, tests, docs, and this report. It does not
compose an autonomous loop, select moves with Stockfish, or execute on a remote
site. Phase 5 remains untouched.

## 2. Preserved Phase 1–3 contracts

The full suite ran from the same tree with prior tests unchanged except where a
test encoded "Phase 4 is not implemented". Those phase-boundary assertions were
updated to the Phase 4 truth. All 188 prior tests still pass as part of the 338
total; no browser, chess, engine, storage, safety, or CLI regression remains.

## 3. Architecture and dependency boundaries

`tests/unit/test_architecture.py` parses imports. Perception is isolated from
engine/execution/CLI. Execution may consume validated `BoardObservation`/FEN and
calibration but cannot import the engine or choose a chess strategy. No circular
dependencies were found.

Evidence:

```text
uv run ruff check src tests      -> All checks passed!
uv run mypy                       -> Success: no issues found in 88 source files
```

## 4. Local screen capture

`ScreenCapture` uses MSS and requests Per-Monitor V2 DPI awareness. It validates
capture regions against the virtual desktop, supports negative monitor origins,
records DPI/monitor metadata, and distinguishes visible-region capture from
occlusion-independent capture.

Tests: `tests/unit/test_screen_capture.py`,
`tests/performance/test_perception_performance.py`.

## 5. Monitor, DPI, and multi-monitor correctness

The current machine reports one primary monitor:

```text
\\.\DISPLAY1   0,0 1920x1080   DPI 120x120   scale 1.250
```

Secondary-monitor offset mapping, out-of-monitor rejection, viewport origin,
device-scale scaling, and DPI-change staleness are covered by unit tests.

## 6. Board detection

`BoardDetector` color-mask + contour + 8x8 checkerboard validation detects
standard, bordered, shifted, scaled, white-oriented, and black-oriented synthetic
boards. Blank screens, wrong themes, and full-bleed false positives are rejected.
The 401x401/400x400 bbox regression is covered by variant trimming.

Tests: `tests/unit/test_board_detector.py`.

## 7. Calibration and freshness

Calibration is persisted atomically, writes a grid overlay, and validates
monitor, screenshot resolution, viewport width/height, device scale, active
state, board presence, and bbox drift. Image-local vs physical-screen origins are
separated so a secondary monitor cannot be clicked at local coordinates.

Tests: `tests/unit/test_calibration.py`,
`tests/unit/test_coordinate_mapping.py`.

## 8. Piece recognition

All 12 standard pieces classify correctly on synthetic standard and green
themes, in white and black orientation. Empty squares stay empty. Occlusion and
noise are reported as low confidence or unknown; strict thresholds produce
`?`/`UNKNOWN`. Any unknown or low-confidence square makes the board
`LOW_CONFIDENCE`.

Tests: `tests/unit/test_piece_recognition.py`.

## 9. Real screenshot recognition evidence

The real integration test captured a 1920x1080 monitor, detected the fixture
board at a ~498 px square board, and recognized all 32 starting pieces with no
unknown or low-confidence squares.

Observed:

```text
detection True bbox=(48, 191, 498, 498) confidence=1.0 valid=True
visual VALID confidence~0.905 pieces=32 unknown=[] low=[]
```

## 10. DOM-first and vision fallback

`PerceptionManager` reconciles DOM position and visual position. Agreement with
a complete DOM observation yields `COMPLETE`; mismatch yields
`POSITION_DESYNC`; vision-only observations remain `INCOMPLETE` with explicit
`vision_only_metadata_incomplete`, `castling_rights_unknown`,
`en_passant_unknown`, `side_to_move_unknown`, clock, and repetition warnings.
No synthetic FEN metadata is fabricated.

Tests: `tests/unit/test_perception_manager.py`.

## 11. Coordinate mapping and DPI

Square centers round-trip through `screen_to_square` for white and black
orientation. Monitor origin offsets, viewport chrome/border, CSS-to-device
scaling, and out-of-monitor rejection are tested.

Tests: `tests/unit/test_coordinate_mapping.py`,
`tests/unit/test_board_geometry.py`.

## 12. Windows SendInput backend

The backend sends absolute virtual-desktop mouse moves with `MOVE_NOCOALESCE`,
tracks pressed buttons, and only releases buttons it actually pressed. During
real validation, unconditional extra button-ups made Chrome ignore the second
real click; releasing only tracked buttons fixed it. Click move-delay and
click-hold timings are bounded in configuration.

Tests: `tests/unit/test_mouse_controller.py` plus the real integration test.

## 13. Click and drag execution

The executor supports click-to-select/click-to-destination and drag. Every
button-down path uses `try/finally`; the executor releases all tracked buttons in
its finalizer. Cursor read-back (+/-2 px) can mark an operation unverified.

Tests: fake-backend unit tests and real click execution.

## 14. Explicit authorization

Execution requires `mouse_execution_mode=enabled`, a central guard pass, a
loopback origin in the allowlist, matching live origin and tab, matching target
id, non-expired authorization (default 60 s TTL), matching browser PID, matching
calibration id, a non-stale calibration, a complete/analysis-ready FEN, and FEN
equality with the analyzed position. Remote origins are observe-only.

Tests: `tests/unit/test_authorization.py`.

## 15. Legal move and promotion validation

`python-chess` validates the UCI move against the supplied FEN. Source and
destination must match the UCI; expected FEN must equal the legal result; a
promotion requires a mapped promotion widget inside the monitor.

Tests: `tests/unit/test_move_executor.py`.

## 16. Post-move verification

`ExecutionVerifier` compares exact FEN and piece maps. Success requires
`verified=True`. Incomplete/desynchronized observations are `UNCERTAIN`; a wrong
board is `POSITION_CHANGED`; timeout and delivery failure are explicit. The real
test re-observed `e4` in move history after the move.

Tests: `tests/unit/test_execution_verifier.py`,
`tests/integration/test_phase4_real_perception_execution.py`.

## 17. Local execution fixture

`tests/fixtures/chess_execution/server.py` is a localhost-bound python-chess
server. It validates moves server-side, serves local template PNGs, exposes DOM
FEN/history/orientation metadata, and supports promotion. No public chess site is
used.

Tests: `tests/unit/test_fixture_server.py`.

## 18. Safety controls

Default execution is `disabled`. `dry_run` never authorizes real input. The
controller itself refuses input unless mode is enabled. Emergency stop releases
buttons and latches until reset; reset refuses to clear if a button remains
pressed. Loopback-only execution is enforced before any coordinate is mapped.

Tests: `tests/unit/test_execution_guard.py`,
`tests/integration/test_phase4_real_perception_execution.py` (real emergency
button release), CLI `execution stop`/`reset`.

## 19. Rate limiting and audit

Allowed attempts are capped per minute (default 30); denied requests do not
consume budget. Every result/rejection is appended as JSONL with timestamp,
target, authorization id, move, status, delivered/verified flags. The real test
produced `execution-audit.jsonl`.

Tests: `tests/unit/test_authorization.py`, real integration test.

## 20. Unit and integration test results

```text
uv run pytest -q
338 passed in 132.80s (0:02:12)
```

Phase 4 also adds nine fast CLI-surface tests. New Phase 4 unit coverage includes capture validation, geometry, board detection,
calibration, recognition, perception orchestration, coordinate mapping, mouse
controller, authorization, executor, verifier, result store, and the fixture
server.

## 21. Real desktop / real mouse result

Command:

```powershell
uv run pytest -q tests/integration/test_phase4_real_perception_execution.py -v
```

Result: **3 passed** (a full class-level real `e2e4`, a real emergency
button release, and the CLI `perception calibrate` -> `perception validate` ->
`execution test --uci e2e4` path).

Evidence from the full authorized move:

```text
before: rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1
after : rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1
RESULT SUCCESS delivered=True verified=True
reobserve move_history=['e4']
verification SUCCESS verified=True
pressed_buttons=[]
```

The test raised the managed Chrome window with Win32 APIs, used real MSS pixels,
real OpenCV detection/recognition, real `SendInput`, re-observed the DOM, then
released buttons and restored the original cursor. No mock substituted for the
real result. If the desktop were unavailable, the test would report BLOCKED
(skip), not PASS.

## 22. Performance measurements

`uv run pytest -q tests/performance/test_perception_performance.py -s`:

```json
{"metric":"real_monitor_capture","resolution":[1920,1080],"samples":5,"mean_ms":45.63,"max_ms":107.09}
{"metric":"board_detection","resolution":[1920,1080],"runs":8,"mean_ms":117.34,"max_ms":123.18}
{"metric":"piece_recognition_64_squares","runs":8,"mean_ms":6.55,"max_ms":7.71}
```

These are local measurements, not a Phase 6 end-to-end p95 claim.

## 23. CLI verification

The Phase 4 CLI was run against a temporary data directory:

```text
chess-ai perception status     -> monitors, theme, thresholds, calibration state
chess-ai mouse status          -> DISABLED/guard/available/pressed_buttons
chess-ai execution status      -> mode/guard/allowlist/click strategy/calibration/rate
chess-ai execution stop        -> emergency engaged, buttons released
chess-ai execution reset       -> buttons safe, latch cleared
```

Commands added: `perception status|snapshot|detect|board|calibrate|validate`,
`mouse status|diagnostics`, `execution status|test|verify|stop|reset`.

## 24. Honest limitations

- Screenshot vision is theme-specific and scene-dependent; occlusion, partial
  boards, or wrong themes fail instead of guessing.
- Vision alone cannot supply castling rights, en-passant, clocks, or move
  history.
- The browser adapter still targets the local fixture; generic sites require
  dedicated adapters.
- The real test needs an interactive Windows desktop; it is not a headless CI
  substitute.
- No autonomous loop, move selection policy, or competitive/human play exists.
- Phase 6 owns the p95 < 5 s end-to-end performance target.

## 25. Reproducibility, phase boundary, and conclusions

Reproduce:

```powershell
uv sync --python 3.12 --group browser --group perception
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run pytest tests/performance -q -s
uv run pytest tests/integration/test_phase4_real_perception_execution.py -v
```

Phase 4 is complete: local capture and recognition are real, calibration is
explicitly stale-aware, execution is loopback-only and off by default, every move
is legally validated and post-verified, buttons are released, results are
audited, tests and docs are present, and Phase 5 was not started.
