# Browser Observer

Phase 2 provides read-only, real-time DOM observation through JavaScript
`MutationObserver`, driven by Playwright CDP.

## 1. Commands

```powershell
uv run chess-ai browser observe
uv run chess-ai browser observe --seconds 30
uv run chess-ai browser observe --tab <target-id>
uv run chess-ai browser observe --stats
uv run chess-ai browser observe --stop
```

- `observe` runs until `Ctrl+C`.
- `--seconds N` stops after N seconds.
- `--stats` reads persisted statistics from another process.
- `--stop` writes a cooperative stop request; the running observer polls it.

The live terminal shows connection/ownership/endpoint, page identity, recent
events, received/emitted/duplicate/dropped/error counts, queue depth, and canvas
warnings.

## 2. Events

| Event | Meaning |
| --- | --- |
| `DOM_CHANGE` | Structural mutation that does not map to a more specific event. |
| `ELEMENT_ADDED` | Element node added to an observed root. |
| `ELEMENT_REMOVED` | Element node removed from an observed root. |
| `ATTRIBUTE_CHANGED` | Attribute mutation, including class/style/data/ARIA. |
| `TEXT_CHANGED` | Character-data or text-node mutation. |
| `PAGE_NAVIGATED` | Playwright frame navigation event. |
| `PAGE_CLOSED` | Selected page closed; observer stops. |
| `OBSERVER_ERROR` | Page crash or observation failure. |

Each event contains a bounded summary:

```text
event_id, timestamp, tab_id, event_type,
element_tag, element_id, element_class, selector,
changed_attribute, old_value, new_value,
short_text_summary, event_source
```

Full HTML is never stored per mutation.

## 3. MutationObserver design

`MutationMonitor` injects a JavaScript observer into:

- the main document;
- accessible same-origin iframes;
- open shadow roots (best effort);
- new frames added after start.

The JS side:

- uses one `MutationObserver` per observed root;
- batches with `setTimeout(batch_interval_ms)`;
- limits pending events and per-batch size;
- discards script/style/template noise;
- sends compact summaries through a Playwright-exposed function.

The Python side (`DOMObserver`):

- uses a bounded `asyncio.Queue`;
- drops the oldest batch when full and increments `dropped`;
- de-duplicates identical summaries within a configurable window;
- throttles emission to `max_events_per_second`;
- reconstructs immutable `MutationEvent` objects;
- records per-type and queue statistics;
- stops the consumer and JavaScript observer on shutdown.

## 4. Chessboard-relevant data

The fixture and observer support the attributes Phase 3 will need:

```html
<div data-square="e2" aria-label="e2">
  <span data-piece="wQ" data-square="e2" aria-label="wQ on e2">♕</span>
</div>
```

Mutations to `data-piece`, `data-square`, `aria-label`, class, or text produce
events, which can be used later to detect move changes. Phase 2 does **not**
interpret these as legal chess moves.

## 5. Canvas

Canvas elements are detected with geometry and marked:

```text
VISUAL_INSPECTION_REQUIRED
```

DOM inspection cannot read canvas pixels. Canvas interpretation belongs to the
computer-vision phase.

## 6. Frames and shadow DOM

- Same-origin iframe observation is tested.
- Cross-origin iframe access is best-effort and bounded by browser/Playwright
  access rules.
- Open shadow roots are traversed and observed.
- Closed shadow roots are explicitly not observable.
- New frames/roots are attached where access permits.

## 7. Performance safeguards

Defaults:

```text
batch interval       150 ms
max events / batch   50
queue size           500
dedupe window        500 ms
max text length      160
max events / second  500
```

Measured on the local fixture (single headless Chrome, one page + iframe):

- mutation latency median: ~67 ms
- p95: ~67 ms
- burst throughput: ~1,165 events/s
- dropped events: 0
- Python observer CPU: ~2.1% of one core
- Python heap peak: ~142 KB

Values vary between runs; these are from the final Phase 2 measurement.

See `docs/PHASE_2_TEST_REPORT.md` for conditions and caveats.

## 8. Shutdown

`DOMObserver.stop()`:

1. removes Playwright page listeners;
2. disposes JavaScript observers in all accessible frames;
3. cancels the consumer task;
4. drains/clears queue accounting;
5. records final statistics.

Closing the observed tab emits `PAGE_CLOSED` and stops the observer. It does not
stop Chrome.
