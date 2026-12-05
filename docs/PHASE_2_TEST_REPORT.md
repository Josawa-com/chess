# Phase 2 Test Report — Chrome Integration & Browser Observer

**Date:** 2026-12-06
**Platform:** Windows 11, CPython 3.12.16, uv 0.13.12
**Chrome:** `157.0.8103.81`
**Playwright:** `1.65.3`
**Project root:** `C:\Users\bahar\OneDrive\Documents\rezka\aicatur`
**Status:** Phase 2 complete. Phase 3 not started.

Every result below was produced by running the code on this machine. Real Chrome
tests used headless mode, a temporary dedicated profile, and a local HTTP fixture
bound to `127.0.0.1`; no external website was used.

## 1. Pre-implementation audit

| Check | Result |
| --- | --- |
| Phase 1 tests before changes | **64 passed** |
| Ruff before changes | Passed |
| mypy before changes | Passed (29 source files) |
| Chrome discovery | `C:\Program Files\Google\Chrome\Application\chrome.exe` |
| Chrome version | `157.0.8103.81` |
| Playwright before Phase 2 | Not installed |
| Playwright installed for tests | `1.65.3` via `uv sync --group browser` |

The Phase 1 browser status stub was replaced, not copied from the reference
repository. No reference code is imported.

## 2. Final quality gate

| Check | Command | Result |
| --- | --- | --- |
| Ruff | `uv run ruff check src tests` | **All checks passed** |
| mypy | `uv run mypy` | **Success: no issues found in 41 source files** |
| Full suite | `uv run pytest -q` | **130 passed** |
| Real browser suite | `uv run pytest tests/integration/test_browser_cdp.py tests/integration/test_cli_browser.py -q` | **7 passed** |
| Performance | `uv run pytest tests/performance/test_browser_performance.py -q -s` | **1 passed** |

Pass/fail/skip/blocked:

| Status | Count |
| --- | --- |
| Passed | 130 |
| Failed | 0 |
| Skipped | 0 |
| Blocked | 0 |

Chrome and Playwright were available, so no browser test was skipped. Tests
explicitly skip with a reason when Chrome or Playwright is unavailable.

## 3. Test inventory

### Unit tests — 101

| File | Tests | Area |
| --- | ---: | --- |
| `test_architecture.py` | 6 | no cycles, core/browser/engine/execution boundaries |
| `test_browser_privacy.py` | 13 | redaction, CDP URL validation, tab IDs |
| `test_browser_process.py` | 10 | discovery, launch args, ownership-safe stop |
| `test_browser_registry.py` | 4 | persistence, update, malformed state |
| `test_cdp_manager.py` | 3 | real `/json/version` probe and rejection |
| `test_config.py` | 10 | defaults, profile isolation, env overrides |
| `test_contracts.py` | 5 | fake adapters satisfy all protocols |
| `test_dom_observer.py` | 5 | dedupe, queue limit, throttle, stats |
| `test_emergency_stop.py` | 5 | latch lifecycle and fail-closed parsing |
| `test_event_bus.py` | 5 | publish, wildcard, isolation, history |
| `test_execution_guard.py` | 5 | disabled/dry-run/phase/emergency stop |
| `test_observer_models.py` | 6 | event serialization, stats, stop state |
| `test_page_inspector.py` | 5 | metadata/structure normalization, privacy |
| `test_phase_boundaries.py` | 6 | no false browser/engine/mouse success |
| `test_state_machine.py` | 4 | transitions and invalid states |
| `test_storage_logging.py` | 2 | SQLite and JSON logging |
| `test_tab_manager.py` | 7 | stable IDs, selection, stale tabs |

### Integration tests — 28

| File | Tests | Area |
| --- | ---: | --- |
| `test_application.py` | 5 | lifecycle, health, startup failure |
| `test_browser_cdp.py` | 4 | real Chrome launch/CDP/tabs/inspect/observer/stop/attach |
| `test_cli.py` | 16 | Phase 1 CLI regressions + Phase 2 safe errors |
| `test_cli_browser.py` | 3 | real CLI launch/status/inspect/observe/stop |

### Performance tests — 1

`test_browser_performance.py` measures launch, CDP connection, tab enumeration,
page inspection, mutation latency, burst throughput, Python CPU, and Python heap.

## 4. Real Chrome launch result

Executed via:

```powershell
uv run chess-ai browser launch
```

Observed:

```text
Result          LAUNCHED
Ownership       MANAGED
Endpoint        http://127.0.0.1:<port>
Chrome version  Chrome/157.0.8103.81
Profile         <temporary dedicated profile>
Tabs            1
```

- Dedicated profile directory was created.
- Chrome 136+ non-default-profile requirement was satisfied.
- Remote debugging bound to `127.0.0.1`.
- No `--remote-allow-origins=*`, `--disable-web-security`, or `--no-sandbox`.
- Managed PID was persisted before CDP readiness wait.
- `browser stop` terminated only the verified PID/process tree.
- After stop: endpoint unreachable, registry cleared, process identity gone.
- No orphan Chrome process matching the test profiles remained (checked with WMI).

## 5. CDP connection result

- Probe: `GET http://127.0.0.1:<port>/json/version` returned
  `Chrome/157.0.8103.81` and a `ws://` debugger URL.
- Playwright `chromium.connect_over_cdp()` returned a connected browser.
- Browser contexts: 1.
- Initial pages: 1 (`about:blank`).
- `browser.close()` disconnected Playwright while Chrome remained reachable.
- Reconnect and health check worked.
- Tab list used CDP `Target.getTargetInfo().targetId`, not the page index.

Measured connection time: **560.10 ms** (final performance run).

## 6. Tab inspection result

The fixture tab was enumerated as stable target ID, URL, title, loading state, and
selected state. The URL query token was displayed as:

```text
?token=%5Bredacted%5D
```

Selection persisted across separate CLI invocations. A stale tab ID produced
`INVALID_TAB` rather than silently falling back.

## 7. Page inspection result

Fixture: `tests/fixtures/browser_observer/index.html`

Observed metadata:

```text
Title:             NEXUS Local Chess Test
Ready state:       complete
Viewport:          762x484
Document:          747x2435
Elements:          119
Iframes:           1
Canvas:            1
SVG:               1
Buttons:           5
Links:             2
Headings:          6
Interactive:       76
Bounded elements:  86 returned (truncated to configured limit)
```

Canvas status:

```text
VISUAL_INSPECTION_REQUIRED
```

Privacy checks:

- Password field value `super-secret-password` was absent.
- `localStorage` token `secret-local-storage-token` was absent.
- Cookie-like `secret-cookie-value` was absent.
- Sensitive data attributes were redacted.
- No click/fill/type/scroll/submit occurred.

## 8. MutationObserver result

Real event sample from the local fixture:

```text
ELEMENT_ADDED       board square / piece
ATTRIBUTE_CHANGED   data-piece
ATTRIBUTE_CHANGED   aria-label
ATTRIBUTE_CHANGED   class
ELEMENT_REMOVED     span.piece
TEXT_CHANGED        #status
ATTRIBUTE_CHANGED   #shadow-button (open shadow DOM)
TEXT_CHANGED        #shadow-button (open shadow DOM)
ATTRIBUTE_CHANGED   iframe board cell
TEXT_CHANGED        iframe board cell
PAGE_NAVIGATED      frame navigation
PAGE_CLOSED         selected tab close
```

Verified by integration tests:

- element added;
- element removed;
- attribute changed (`data-piece`, `aria-label`, `class`);
- text changed;
- same-origin iframe mutation;
- open shadow DOM mutation;
- navigation event;
- tab-close event and automatic observer stop;
- observer stop idempotence;
- dropped events: 0 in the measured run.

Closed shadow roots and cross-origin iframe access remain documented limitations.

## 9. Event latency and throughput

Latest performance run:

```json
{
  "cdp_connect_ms": 560.10,
  "launch_ms": 2868.52,
  "mutation_latency_median_ms": 66.60,
  "mutation_latency_p95_ms": 66.90,
  "mutation_throughput_per_s": 1165.04,
  "tab_enumeration_avg_ms": 22.35,
  "page_inspection_avg_ms": 57.36,
  "observer_dropped": 0,
  "observer_duplicates": 0
}
```

Conditions: one headless Chrome, one local fixture page + iframe, observer batch
interval 50 ms during tests, 100 distinct text mutations in a single burst.

These are Phase 2 observation measurements, not the Phase 6 chess-loop p95 target.

## 10. CPU and memory

Latest performance run:

```text
Observer CPU:       0.031 s over 1.5 s = 2.08% of one core
Python heap peak:   141.70 KB
Python heap current:69.40 KB
```

Scope: these numbers cover the Python observer process only. Chrome's full
multi-process tree CPU/RSS is not measured because Phase 2 deliberately does not
add a psutil dependency. This limitation is stated rather than hidden.

## 11. Regression results

All Phase 1 behavior remains green:

- configuration defaults and validation;
- lifecycle startup/shutdown/restart;
- SQLite initialization and event persistence;
- logging;
- emergency stop latch;
- CLI info/doctor/config/engine/stop;
- contracts and architecture rules;
- no GUI and no mouse execution.

Final suite includes all Phase 1 tests and 66 new Phase 2 tests: **130 passed**.

## 12. Issues found and fixed

1. `Page.expose_function` is async; the first implementation did not await it, so
   MutationObserver events were zero. Fixed and guarded with a binding check.
2. MutationObserver installation could silently succeed in zero frames. It now
   raises `ObserverError`.
3. Managed Chrome had no provisional registry during startup; an interrupt could
   hide a running owned process. Registry is now written immediately after spawn.
4. An alive managed process with an unready CDP endpoint could lead to a second
   launch attempt. It now fails with a `browser stop` instruction.
5. `browser stop` treated a reachable unregistered browser as `NONE`; it now
   reports `ATTACHED` and refuses to terminate it.
6. Stale attached state was not cleared when the endpoint disappeared. It is now
   cleared during status checks.
7. Exposing a binding twice needed a verified fallback. The monitor now checks
   `typeof window.__nexusMutationSink === "function"`.
8. CLI test output wrapped table titles, causing brittle substring assertions;
   assertions now check the stable content.
9. Real browser tests initially ran `CliRunner` inside an active event loop,
   causing `asyncio.run()` errors. Lifecycle tests are now synchronous and only
   use async helpers deliberately.
10. The local HTTP test server logged connection-reset noise on tab close; test
    server now suppresses non-actionable resets.

## 13. Known limitations

- Canvas pixels cannot be read through the DOM.
- Closed shadow DOM is not observable.
- Cross-origin iframe observation is best-effort and may be denied.
- Observer stop and statistics are cooperative local files, not a network API.
- Chrome is not automatically stopped when `observe` ends; this is intentional so
  the user can continue inspecting. Use `browser stop`.
- Performance numbers exclude Chrome process-tree CPU/RSS.
- No chess rules, FEN, Stockfish, perception, or mouse execution exist yet.

## 14. How to run

```powershell
cd C:\Users\bahar\OneDrive\Documents\rezka\aicatur
uv sync --python 3.12 --group browser

uv run chess-ai browser launch
uv run chess-ai browser status
uv run chess-ai browser tabs
uv run chess-ai browser inspect
uv run chess-ai browser observe --seconds 30
uv run chess-ai browser observe --stats
uv run chess-ai browser observe --stop
uv run chess-ai browser stop
```

Quality gate:

```powershell
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run pytest tests/performance -q -s
```
