# Reference Repository Audit

**Reference:** `https://github.com/Josawa-com/codextodesktop.git`
**Audited commit:** `73ee5d8f3af415b7392f326c45be777e0db54263478bff4586d19e051d6742f7`
**Audit date:** 2026-12-05
**Method:** shallow clone into a temporary directory outside the new project,
followed by source, test, documentation, configuration, and git metadata review.
**New project root:** `C:\Users\bahar\OneDrive\Documents\rezka\aicatur`

The reference repository was **not** cloned into the new project, added as a
submodule, installed as a dependency, or modified.

> **Post-audit status:** Phase 2 subsequently implemented independent CDP,
> tab, page-inspection, and MutationObserver support. See
> `docs/PHASE_2_TEST_REPORT.md`. This audit remains the historical basis for that
> work and does not claim the reference project had working CDP attach.

## 1. License and reuse decision

- No `LICENSE` file exists at the repository root.
- `pyproject.toml:7` declares `license = { text = "Proprietary" }`.
- Therefore no source code was copied or adapted. Only architecture-level ideas
  were studied, and all new code was written independently.

This audit is a technical assessment, not legal advice. Reusing proprietary code
without explicit permission would be inappropriate.

## 2. What was inspected

| Area | Files |
| --- | --- |
| Project identity/dependencies | `README.md`, `pyproject.toml`, `nexus.example.toml` |
| Architecture | `docs/ARCHITECTURE.md`, `docs/PHASE_1_REPORT.md` |
| Browser engine | `src/nexus/adapters/playwright_browser.py`, `src/nexus/engines/browser/engine.py`, `docs/BROWSER_ENGINE.md` |
| Browser contracts | `src/nexus/adapters/base.py`, `src/nexus/adapters/fakes.py` |
| Browser tests | `tests/integration/test_browser_playwright.py`, `tests/unit/test_phase2_browser.py` |
| Desktop engine | `src/nexus/engines/desktop/engine.py`, `docs/DESKTOP_ENGINE.md` |
| Windows input | `src/nexus/adapters/win32_desktop.py` |
| Safety/guard | `src/nexus/runtime/safety.py`, `docs/SECURITY_MODEL.md`, `docs/PERMISSION_MODEL.md` |
| CLI/lifecycle/events | `src/nexus/cli/main.py`, `src/nexus/core/core.py`, `src/nexus/events/bus.py` |
| Architecture tests | `tests/unit/test_architecture.py` |

The audit was static/source-based. The old project’s live browser and desktop
tests were not executed in this session, and no user Chrome profile or input was
touched.

## 3. Browser capability verification

This is the critical section. Availability was checked against source and tests,
not documentation claims alone.

| Capability | Verdict | Evidence |
| --- | --- | --- |
| Managed Chromium via Playwright | **Available** | `src/nexus/adapters/playwright_browser.py:82` launches `chromium.launch`; `tests/integration/test_browser_playwright.py` exercises a local HTTP page. |
| Attach to an already-running Chrome | **Not available** | `docs/BROWSER_ENGINE.md:3-4` says attaching to the user's Chrome over CDP is out of scope; no `connect_over_cdp` or remote-debugging path exists in source. |
| Chrome DevTools Protocol connection | **Not available/unproven** | The only CDP mention is the explicit exclusion at `src/nexus/adapters/playwright_browser.py:4`. No socket, CDP endpoint, browser WebSocket, or remote-debugging-port implementation was found. |
| Choose a tab | **Available only for Playwright-managed pages** | `browser_manage_tabs` at `src/nexus/engines/browser/engine.py:482`; page IDs are internal IDs. No external-browser tab discovery. |
| Read DOM/page text | **Available** | `PlaywrightBrowser.snapshot` at `src/nexus/adapters/playwright_browser.py:217` evaluates a fixed element script and page text. |
| Monitor DOM mutations continuously | **Not available** | No `MutationObserver`, event subscription, or DOM watch loop exists. Observation is on-demand snapshot only. |
| Interact with page elements | **Available** | `browser_click`/fill/type/select/check at `src/nexus/engines/browser/engine.py:359` onward, with refs and locators. |
| Page screenshot | **Not available** | `docs/BROWSER_ENGINE.md:97` explicitly says there is no screenshot of the page yet. |

### Conclusion about the old CDP claim

The old NEXUS documentation describes a Playwright-managed browser, not a
CDP-attached existing Chrome. A claim that "Chrome connection already works via
CDP" would be **unsupported**. The old project is useful as a browser-engine
reference, but Phase 2 of NEXUS CHESS AI must implement and test CDP attachment
independently.

## 4. Other verified capabilities

| Capability | Verdict | Evidence |
| --- | --- | --- |
| Desktop screenshot/monitors/windows | Available | `src/nexus/engines/desktop/engine.py:55`; `Win32Screen` in `win32_desktop.py`. |
| Windows mouse/keyboard injection | Available | `SendInput` at `win32_desktop.py:157`; click/drag/type implementations at `win32_desktop.py:579`, `:601`, `:636`. |
| Input lease / permission tiers | Available | `desktop_acquire_input` at `src/nexus/engines/desktop/engine.py:258`; policy/lease documents and dispatcher. |
| Emergency stop + human interference | Available | `SafetyMonitor` at `src/nexus/runtime/safety.py:40`, guard at `:157`, engage at `:68`. |
| CLI lifecycle | Available | `src/nexus/cli/main.py` and `src/nexus/core/core.py`. |
| Event bus with wildcard/history | Available | `src/nexus/events/bus.py`. |
| AST-enforced architecture rules | Available | `tests/unit/test_architecture.py`. |
| Fake adapters for tests | Available | `src/nexus/adapters/fakes.py`; browser fake at `:299`. |
| Chess rules/FEN/Stockfish | Not present | No chess or engine module exists in the reference repository. |
| DOM mutation observation | Not present | See table above. |

## 5. Classification

### A. Architecture worth using as inspiration

1. **Layered boundaries with contracts and dependency injection.**
   NEXUS separates core orchestration from engines and adapters, and enforces
   some rules with AST tests (`tests/unit/test_architecture.py`). NEXUS CHESS AI
   adopts this principle independently with its own `contracts.py`, composition
   root, and architecture tests.
2. **Fake-first adapter testing.**
   `src/nexus/adapters/fakes.py` allows browser/desktop tests without a real
   desktop. NEXUS CHESS AI adopts this testing technique.
3. **Explicit lifecycle and event bus.**
   INITIALIZING/READY/ERROR/STOPPED and isolated async subscribers are sound
   patterns. They are reimplemented independently.
4. **Safety is outside the engine.**
   Leases, capability checks, and an emergency latch are separate from browser
   and desktop logic. NEXUS CHESS AI keeps execution behind `ExecutionGuard`.

### B. Implementation techniques that can be rewritten independently

- Playwright-managed Chromium launch and deterministic tab IDs.
- Element-reference snapshots with TTL/staleness checks.
- URL scheme/host validation and untrusted page-content warnings.
- Windows `SendInput` for mouse/keyboard (Phase 4 only in the new project).
- Structured event history and JSON logging.
- Local HTTP fixture sites for browser integration tests.
- Prefix/wildcard event subscription with subscriber isolation.

These are ideas, not copied code. The new project’s implementation uses different
module names, data models, lifecycle semantics, and test fixtures.

### C. Features not relevant to a chess AI

- MCP/STDIO AI-provider server.
- PySide6 desktop GUI and GUI pages.
- Plugin system and plugin manifests.
- Memory engine, FTS5 search, backup/restore.
- Generic file/clipboard/system/process automation.
- Native UI Automation and OCR fallback.
- Workflow/job managers, approvals UI, recovery engine.
- AI provider integrations and packaging installer.

They solve a general desktop-automation product, not a focused chess observation
and analysis system. They are intentionally excluded from the NEXUS CHESS AI
scope.

### D. Features needing independent implementation or more proof

| Feature | Gap / risk | New project plan |
| --- | --- | --- |
| CDP attach to an existing Chrome | Completely absent in reference | Phase 2: dedicated profile, loopback-only endpoint, explicit connection tests |
| Tab selection in external Chrome | Only managed pages supported | Phase 2: enumerate/select pages via CDP |
| Continuous DOM observation | No mutation watch | Phase 2: opt-in `MutationObserver`/polling observer with bounded queue |
| Board detection/FEN | No chess code | Phase 3: `python-chess` validation and board-state processor |
| Stockfish integration | No engine code | Phase 3: local process, UCI handshake, time/depth limits |
| Computer vision | Only desktop screenshots, no chess recognition | Phase 4: OpenCV/MSS board and piece recognition |
| Mouse execution and verification | General desktop input exists; no chess-aware verification | Phase 4: guarded coordinate mapping, move executor, before/after verification |
| Browser screenshots | Explicitly missing | Phase 2/4: capture via CDP or page screenshot after evaluation |
| Performance metrics | Not specified for chess loop | Phase 6: p95 target under 5 seconds with measured evidence |

## 6. Reuse policy applied

For NEXUS CHESS AI:

- no reference source files were copied;
- no reference package is imported;
- no reference repository is a git submodule or dependency;
- no browser/desktop automation code from NEXUS 1.0.1 is active;
- only the general patterns in category A/B informed the new architecture.

The temporary clone remains outside the project root and can be deleted without
affecting the new repository.
