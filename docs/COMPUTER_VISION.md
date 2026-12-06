# Computer Vision

Phase 4 adds a local, screenshot-based board perception pipeline. It does not
read browser internals to find pixels, does not use a remote vision API, and
does not download templates from chess websites.

## Pipeline

```text
MSS screen/monitor capture
  -> BGR frame + monitor origin + DPI metadata
  -> color-mask board detection (OpenCV)
  -> 8x8 checkerboard grid validation
  -> geometry (screen bbox, square size, orientation)
  -> local template piece recognition (64 squares)
  -> DOM/vision reconciliation
  -> BoardObservation with explicit completeness
```

## Capture

`chess_ai.perception.screen_capture.ScreenCapture` uses MSS for real captures.

- `list_monitors()` enumerates Windows monitors, their physical bounds, DPI, and
  scale. Negative coordinates (monitor left of the primary) are supported.
- `capture_monitor()` captures one monitor at native physical resolution.
- `capture_region()` verifies the region is inside the virtual desktop before
  capture. Zero/negative sizes and off-desktop regions fail explicitly.
- Per-Monitor V2 DPI awareness is requested before capture and mouse input.
- A capture records source (`monitor`, `region`, `window`, ...), monitor id,
  timestamp, and DPI scale.
- `capture_window()` is **visible-region** capture only. It is not occlusion
  independent and is marked `reliable=False`.

## Board detection

`BoardDetector` builds a mask from the configured light/dark board colors with a
color tolerance. A morphological close/open cleans the mask, contours are
extracted, and candidates must be approximately square, large enough, and not
cover more than 90% of the screenshot.

Each candidate is validated as a real 8x8 checkerboard by `SquareDetector`:

- 64 square backgrounds are sampled at four interior points per square.
- The light/dark color classification must match the expected checker pattern
  for at least 85% of squares.
- Horizontal and vertical neighbor contrast must each be at least 75%.
- Squares must be at least 24 px.
- Several 1-2 px variants of the contour bbox are tested; the best confidence
  wins. This compensates for OpenCV `boundingRect` occasionally returning
  401x401 for a synthetic 400x400 board.

Detection returns status `VALID`, `LOW_CONFIDENCE`, or `BOARD_NOT_DETECTED`,
plus bbox, corners, square size, candidate count, and warnings.

## Limitations and honest failure

- The standard theme is configured as `#f0d9b5` / `#b58863`. Other themes are
  supported by changing `PerceptionSettings` colors, but the configured theme
  must match the rendered board.
- A board flush against all screenshot edges is rejected as an unsafe geometry
  candidate to avoid false positives.
- Overlapping windows, partial visibility, browser zoom, and occlusion are not
  silently corrected. A failed detection returns `BOARD_NOT_DETECTED` or low
  confidence.
- Vision alone cannot invent castling rights, en-passant state, move history, or
  side to move. Such observations remain `INCOMPLETE` with warnings.

## CLI

```powershell
chess-ai perception status
chess-ai perception snapshot --output snapshots\screen.png
chess-ai perception detect --orientation white --overlay snapshots\grid.png
chess-ai perception board
chess-ai perception calibrate
chess-ai perception validate
```
