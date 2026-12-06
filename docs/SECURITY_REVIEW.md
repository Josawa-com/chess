# Security Review — NEXUS CHESS AI 1.0.0

Date: 2026-12-06  
Scope: Phase 1–6 source, runtime configuration, browser/engine/execution
boundaries, packaging, dependencies, and local data.

## Browser security

| Control | Implementation | Result |
| --- | --- | --- |
| CDP loopback bind | `BrowserSettings.debug_host` is a `Literal` restricted to `127.0.0.1`, `localhost`, `::1`; endpoint generated locally | PASS |
| Dedicated profile | `_reject_main_chrome_profile` blocks default Chrome profile paths | PASS |
| Ownership | managed/attached ownership tracked; attached Chrome is never terminated by `browser stop` | PASS |
| Credentials/cookies | no browser storage, cookie, token, authorization-header, or password access | PASS |
| URL/origin validation | execution requires loopback origin and allowlist; remote is observe-only | PASS |
| Tab identity | CDP tab id validated; stale ids rejected; execution rechecks tab | PASS |
| Privacy output | diagnostics/logs omit secrets; `safe_dump` redacts secret-like keys | PASS |

## Engine security

- Stockfish path discovery + PE validation + optional SHA-256 pin remains from
  Phase 3.
- `shell=False`; argument lists only.
- Threads/hash/time/FEN/PGN bounded by configuration.
- Analysis process is persistent and explicitly closed on session shutdown.
- Engine timeout/crash paths are explicit; no manual substitute move.

## Execution security

Execution is restricted to:

- local fixture / user-owned sandbox,
- explicit `AUTHORIZED_SANDBOX_EXECUTION`,
- loopback origin and configured allowlist,
- enabled mouse mode, fresh calibration, complete verified FEN, legal move,
- ExecutionGuard and clear emergency latch.

No `--force`, policy bypass, stealth, CAPTCHA bypass, anti-cheat bypass, remote
execution, or account-restriction bypass exists. Remote/competitive human targets
cannot be executed by the CLI or orchestrator.

## Input safety

- mouse buttons are tracked and released on every failure/shutdown path;
- uncertain clicks are never automatically repeated;
- post-move verification may poll the board but does not re-click;
- emergency stop releases buttons and latches until explicit reset.

## Dependency audit

`uvx pip-audit -r <exported requirements>` found:

- `pytest 8.4.2` — `PYSEC-2026-1845` (fix 9.0.3).
  - `pytest` is a **development-only** dependency and is not included in the
    portable runtime.
  - Upgrading to pytest 9 was not performed in this release because the current
    `pytest-asyncio 0.26` line targets pytest 8; a major test-tool upgrade needs
    a separate regression cycle.
  - Production dependencies reported no known vulnerabilities in the audit.

`uv.lock` is committed. No dependency was updated major-version in this phase.

## Dependency/license risks

- `python-chess` and `Stockfish` are GPL-3.0-or-later. Stockfish is not bundled;
  python-chess is included in the executable. GPL obligations must be evaluated
  by any distributor. See `DEPENDENCY_LICENSE_AUDIT.md`.
- Chess piece template PNGs are rasterized from the Windows Segoe UI Symbol
  font. Their public/commercial redistribution rights are not separately
  asserted. This is documented as a release limitation.
- PyInstaller is GPL-2.0-or-later with a bootloader exception.

## Packaging/signing

- The 1.0.0 executable is **unsigned**. No code-signing certificate is available.
- SHA-256 checksums verify integrity, not publisher identity.
- No antivirus certification is claimed.
- The portable executable was run from an isolated directory, and a per-user
  PowerShell install/uninstall was tested locally. A clean Windows VM test was
  not available.

## Residual risks

| Risk | Severity | Mitigation/status |
| --- | --- | --- |
| Human cursor interference during real mouse tests/benchmarks | MEDIUM | safe no-click/verification paths; BLOCKED reporting; 84/100 benchmark attempts completed under interference |
| Unsigned executable | MEDIUM | documented; checksum only |
| GPL/template asset distribution | MEDIUM | documented; Stockfish not bundled; template caveat |
| Dev-only pytest advisory | LOW | not shipped; documented |
| No clean VM installer validation | MEDIUM | isolated temp install tested; RC status |
| 30-minute continuous soak not completed | MEDIUM | 100-cycle/3-session + 84 real execution cycles; RC status |

## Conclusion

No critical execution or credential exposure was found. The release is suitable
as a **RELEASE CANDIDATE**, not an unqualified production RELEASED status, due to
unsigned packaging, missing clean-VM installer validation, template licensing
ambiguity, and incomplete 30-minute soak evidence.
