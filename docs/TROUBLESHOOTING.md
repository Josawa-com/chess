# Troubleshooting — NEXUS CHESS AI 1.0.0

Run `chess-ai doctor` and `chess-ai diagnostics` first. Logs are under
`%LOCALAPPDATA%\NexusChessAI\logs\chess-ai.log` unless overridden.

## Chrome is not found

- Install Google Chrome.
- Set `CHESS_AI_BROWSER__CHROME_EXECUTABLE` to `chrome.exe`.
- `doctor` reports `chrome_binary WARN` when absent; browser commands then fail
  with a specific error.

## Chrome/CDP port conflict

```text
a CDP endpoint is already active on the configured port
```

- Change `CHESS_AI_BROWSER__DEBUG_PORT`.
- Stop the previous managed Chrome with `chess-ai browser stop`.
- The endpoint must remain loopback; non-loopback debug hosts are rejected by
  configuration validation.

## Main Chrome profile rejection

NEXUS refuses `browser.user_data_dir` pointing at the main Chrome profile. Set a
dedicated path, e.g. `%LOCALAPPDATA%\NexusChess\ChromeProfile`.

## Stockfish is missing/not verified

- Place `stockfish.exe` at `engines/stockfish/stockfish.exe`.
- Or set `CHESS_AI_ENGINE__STOCKFISH_PATH`.
- `engine locate` performs PE/hash validation.
- Check the configured SHA-256 if `expected_sha256` is set.

## Analysis fails or times out

- Increase `CHESS_AI_ENGINE__ANALYSIS_TIME_LIMIT_SECONDS` or timeout grace.
- Reduce threads/hash if the machine is overloaded.
- `chess-ai engine status` / `engine test` show process state.
- A crash is reported; the application does not fabricate a manual move.

## Execution is disabled

```text
EXECUTION_DISABLED
```

Set only for an authorized local fixture:

```powershell
$env:CHESS_AI_EXECUTION__MOUSE_EXECUTION_MODE = "enabled"
```

Remote/competitive-human targets remain non-executable regardless of this flag.

## Board not detected / calibration stale

- Ensure the browser window is foreground and the board is fully visible.
- Remove occlusion/other windows.
- Run `chess-ai perception calibrate` again.
- Check monitor/DPI/viewport changes; stale calibration blocks execution.
- Do not lower confidence thresholds to force a result.

## Pointer mismatch / no move executed

This means Windows cursor verification or post-move FEN verification failed. The
application does **not** re-click blindly. Common causes:

- physical mouse movement by a human during the test;
- browser/window focus changes;
- another window overlapping the board;
- page still animating.

Re-run after leaving the desktop idle, or use `--mode analyze` / observe-only.

## Real benchmark reports BLOCKED/FAILED

Live benchmarks require:

- local fixture server at the configured URL;
- interactive Windows desktop;
- Chrome;
- Stockfish;
- enabled mouse mode for `--execute`.

Human cursor interference is reported honestly, not converted to a PASS.

## SQLite locked or corrupt

```powershell
chess-ai database status
chess-ai database verify
chess-ai database backup --output D:\backups\chess-ai.db
```

- Close a running session before restoring/copying files manually.
- Malformed database: preserve the file, create a backup if possible, then start
  with a fresh data directory. There is no automatic destructive restore command.
- WAL sidecar files (`-wal`, `-shm`) belong to the live database; copy all three
  or use `database backup`.

## Unicode/encoding issues in redirected output

- Set `$env:PYTHONUTF8="1"` and `$env:PYTHONIOENCODING="utf-8"`.
- `--json` output is plain UTF-8 JSON intended for scripts.

## Uninstall removed the app but kept data

This is intentional. Add `-RemoveData` to `uninstall.ps1` only when you explicitly
want to delete the database, logs, sessions, and calibration.

## Windows SmartScreen / unsigned warning

The 1.0.0 executable is unsigned. Verify SHA-256 from
`checksums/SHA256SUMS.txt`. Checksums prove integrity, not publisher identity.
A code-signing certificate is required for a signed release.
