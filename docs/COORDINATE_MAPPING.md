# Coordinate Mapping

Two coordinate spaces exist in Phase 4:

1. screenshot/image pixels used by perception, and
2. physical desktop pixels used by `SendInput`.

There is also a browser CSS viewport space used for diagnostics and optional
viewport-aware validation.

## Square to screen

`BoardGeometry` maps a square name to a rectangle:

- White orientation: a-file on the left, rank 8 at the top.
- Black orientation: rotated 180 degrees (a-file on the right, rank 1 at the
  top).
- `square_rect()` returns `(left, top, width, height)` and validates square
  names.
- `square_center()` is the integer center; `center_with_inset()` supports an
  offset for a piece center or a piece glyph's visual center.
- `screen_to_square()` performs the inverse mapping and returns `None` outside
  the board.

`ScreenCoordinateMapper` uses `Calibration.geometry(screen=True)` so the
monitor's physical origin is added. Examples:

```text
calibration bbox = (40, 30, 400, 400), monitor origin = (1920, 120)
white a1 center -> (1985, 525)
white h8 center -> (2335, 175)
```

Coordinates outside the selected monitor are rejected with
`mapped_point_outside_monitor` before any input is sent.

## Browser viewport to screen

`ViewportMetrics` stores Playwright-reported screen origin, outer/inner size,
device scale factor, scroll offsets, and the CSS board bbox.

- `border_px = (outer_width - inner_width) / 2`
- `top_chrome = outer_height - inner_height - border`
- `viewport_origin = screen origin + border/top chrome`
- `viewport_to_screen(css_x, css_y)` adds the origin and multiplies by the
  device scale factor.

`ViewportMapper.board_screen_bbox()` converts the CSS board rect into a physical
screen rect. `from_window_metrics()` fills a zero browser origin from validated
Win32 window metrics.

Viewport metrics are used for calibration freshness checks. Execution uses the
screenshot-detected physical bbox as the authoritative calibration, because it
has been visually checked against real pixels.

## DPI

- Capture requests Per-Monitor V2 DPI awareness.
- MSS returns physical pixels at the monitor's native resolution.
- SendInput absolute coordinates are physical virtual-desktop pixels.
- Browser CSS coordinates are scaled by `devicePixelRatio`.
- A DPI/device-scale change invalidates calibration.

## Multi-monitor

- Monitor bounds may have negative left/top coordinates.
- Capture regions are validated against the full virtual desktop.
- Calibration stores the monitor id and origin, and execution rejects a
  different monitor or a point outside it.
- Tests cover secondary-monitor offsets and out-of-monitor rejection.

## Staleness

Mapping is only valid while the calibration is active and matches the current
monitor, screenshot resolution, viewport, DPI scale, and detected board bbox.
Otherwise the validation list explains why and execution is rejected.
