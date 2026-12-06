# Windows Mouse Automation

Phase 4 uses the Windows `SendInput` API. It never writes process memory, never
injects DLLs, and never uses a third-party automation driver.

## Backend

`chess_ai.execution.windows_input.SendInputBackend`:

- requests Per-Monitor V2 DPI awareness before input;
- reads the virtual desktop bounds from `GetSystemMetrics`;
- converts screen points to absolute `0..65535` virtual-desktop coordinates;
- rejects points outside the virtual desktop before sending;
- sends `MOUSEEVENTF_MOVE | ABSOLUTE | VIRTUALDESK | MOVE_NOCOALESCE`;
- tracks buttons it pressed in a set protected by a lock;
- only sends a button-up for a button it recorded as pressed;
- `release_all()` releases only tracked buttons and clears the set.

The "only release tracked buttons" rule is important. Sending unconditional
extra button-ups after a click made Chrome ignore the next real click during
Phase 4 validation. The current implementation sends no stray up events.

## Click reliability

Two timing controls are required on real Windows/Chrome:

- `click_move_delay_ms` (default 60 ms): delay after moving the cursor before
  pressing, so the target window processes the move.
- `click_hold_ms` (default 60 ms): hold between button-down and button-up.

Both are bounded by config validation. `click_settle_ms` controls the delay
between a source click and a destination click, and before post-move
observation.

## Strategies

`ExecutionSettings.click_strategy`:

- `click`: move to source, click, move to destination, click (and optional
  promotion widget click);
- `drag`: move to source, press, move to destination, release.

Every path wraps button-down in `try/finally` and releases all tracked buttons
in the executor's `finally`. Cursor position is read back after moves/clicks
with a +/-2 px tolerance; a mismatch is reported as `verified=False`, never
silently treated as success.

## Real test

`tests/integration/test_phase4_real_perception_execution.py`:

1. launches headful managed Chrome on the local fixture,
2. raises the Chrome window with Win32 `SetForegroundWindow`/`AttachThreadInput`,
3. captures the real screen with MSS,
4. detects and recognizes the board,
5. creates and revalidates calibration,
6. executes one authorized `e2e4` click through real `SendInput`,
7. re-observes the DOM and verifies the FEN,
8. releases all buttons and restores the original cursor.

If no interactive desktop is available, the test is reported `BLOCKED` via
pytest skip, not replaced by a mock PASS.

## Safety boundaries

- Default mode is `disabled`.
- Real input requires `mouse_execution_mode=enabled`.
- The controller itself refuses input when mode is not enabled.
- Execution is limited to configured loopback origins.
- No keyboard automation is implemented.
