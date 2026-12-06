# Stockfish binaries

Place a verified Stockfish executable here:

```text
engines/stockfish/stockfish.exe
```

NEXUS does not auto-download or auto-execute binaries. The locator verifies that
the file is a Windows PE executable and optionally checks a configured SHA-256.

## Local verified installation used in Phase 3

- Version: **Stockfish 19**
- Source: official `official-stockfish/Stockfish` GitHub release `sf_19`
- Release asset:
  `stockfish-windows-x86-64-universal.zip`
- Published: 2026-09-05
- SHA-256 of downloaded zip:
  `3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7`
- The zip digest matched the GitHub release asset digest before extraction.
- Extracted executable was copied to `stockfish.exe` for local discovery.
- SHA-256 of local `stockfish.exe`:
  `45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0`
- License: **GPL v3** (see `Copying.txt` from the official archive).

The binary and extracted archive are intentionally git-ignored. Do not commit
third-party engine binaries without reviewing distribution and GPL obligations.

## Configuration

```powershell
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "$PWD\engines\stockfish\stockfish.exe"
# Optional integrity pin:
$env:CHESS_AI_ENGINE__EXPECTED_SHA256 = "<sha256-of-executable>"
```

Discovery also checks `STOCKFISH_PATH`, `STOCKFISH_BINARY`, common install
folders, `PATH`, and the configured extra search paths.

If Stockfish is absent, engine commands report `NOT_CONFIGURED`; they do not
fabricate analysis.
