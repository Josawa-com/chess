# Release Checklist - NEXUS CHESS AI 1.1.2

## Source/build

- [x] Version is `1.1.2` in `pyproject.toml` and `src/chess_ai/version.py`
- [x] `PHASE = 6`
- [x] `uv.lock` committed
- [x] Ruff clean
- [x] mypy clean (`src` + `performance`)
- [x] Unit/integration regression without live desktop: 404 passed, 20 deselected
- [x] Full pre-interference run: 409 passed
- [x] Local trainer command/UI and real-Stockfish tests pass
- [x] Portable PyInstaller build succeeded
- [x] Release manifest generated
- [x] SHA-256 checksums generated

## Runtime validation

- [x] Portable exe runs `--version`, `--help`, `doctor`, `database status`,
      `benchmark --no-live`
- [x] Per-user install script copies executable/docs
- [x] Installed executable opens the same data directory/database
- [x] Uninstall removes app files and preserves data by default
- [x] Reinstall preserves and reuses database
- [x] `database verify` reports `integrity=ok`, schema version 2
- [x] Stockfish 19 external binary detected
- [x] Chrome 157 external installation detected
- [x] Real local-fixture white/black/in-progress/checkmate sessions passed earlier
- [x] Real SendInput execution and verification passed
- [x] 100-cycle observation/reconciliation/analysis benchmark recorded
- [x] 3-session/100-cycle headless long-run passed
- [x] 84/100 real execution attempts completed under human desktop interference;
      10/10 completed after focus/detection hardening
- [x] p95 completed-cycle latency 1.85 s (<5 s target)
- [x] No duplicate execution or stale execution observed

## Security/license

- [x] CDP loopback enforced
- [x] Dedicated Chrome profile enforced
- [x] No credentials/cookies/tokens stored
- [x] Execution limited to loopback/local sandbox
- [x] No policy/fair-play/captcha/anti-cheat bypass
- [x] Emergency stop/button release tested
- [x] Dependency audit run; pytest dev advisory documented
- [x] Third-party notices/license audit written
- [x] Stockfish not bundled; GPL obligation documented
- [x] Template font/license caveat documented

## Packaging/signing

- [ ] Code signing certificate applied
- [ ] Clean Windows VM install/upgrade/uninstall validation
- [ ] 30-minute continuous soak under normal desktop use
- [x] Unsigned status disclosed
- [x] No antivirus certification claimed

## Final status

**RELEASE CANDIDATE** — portable build and installer script work, but code
signing, clean-VM validation, 30-minute soak, template licensing, and
interference-free 100/100 real execution evidence remain open.
