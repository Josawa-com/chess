# Board Calibration

Calibration binds a screenshot-space board rectangle to a monitor, DPI scale,
orientation, and viewport snapshot. Execution refuses to run without a fresh,
matching calibration.

## Stored fields

`Calibration` contains:

- `calibration_id`, creation time, state (`ACTIVE`, `STALE`, `INVALID`)
- screenshot-space `bbox` and four corners
- square width/height
- orientation (`white` or `black`)
- monitor id, monitor left/top, DPI scale
- screenshot width/height
- viewport width/height, device scale factor, screen origin, scroll, CSS board
  bbox
- theme name

The calibration file is JSON written atomically under
`data_dir/perception/calibration.json` (configurable data directory).

## Image-local and screen coordinates

Captured monitor images start at `(0, 0)` for that monitor. A calibration bbox
is stored in that **image-local** coordinate system.

- Recognition uses `Calibration.geometry()` (local pixels).
- Mouse execution uses `Calibration.geometry(screen=True)`, which adds
  `monitor_left` / `monitor_top`.
- This prevents a secondary monitor at `x=1920` from being clicked at
  `x=bbox.left` by accident.

## How calibration is created

`chess-ai perception calibrate`:

1. captures the configured monitor,
2. detects the board (or accepts a manually validated `x,y,w,h` bbox),
3. constructs an 8x8 geometry overlay, and
4. stores the calibration and writes an overlay PNG.

The CLI also stores the browser viewport snapshot when supplied by the caller.
The Phase 4 execution path reads live Playwright viewport metrics and passes
them to validation.

## Validation and staleness

`CalibrationManager.validate()` returns a `CalibrationValidation` with explicit
reasons. Calibration is stale when:

- the stored state is not `ACTIVE`;
- the bbox is zero/negative;
- the monitor id changed;
- the screenshot resolution changed;
- the viewport width/height changed;
- the device scale factor changed by more than 0.01;
- the board was not detected on recapture;
- the detected bbox moved or resized by more than 12 px in summed coordinate
  distance.

A missing detection object means "not checked", not "valid". Execution always
passes a fresh detection and viewer frame, so a stale board is rejected.

## Overlays

`write_overlay()` draws the full 8x8 grid and board outline on the captured
frame. Overlays are diagnostic artifacts; they are not used for recognition.

## CLI

```powershell
chess-ai perception calibrate --orientation white
chess-ai perception validate
```
