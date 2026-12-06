# Installation — NEXUS CHESS AI 1.0.0 (Windows 11)

NEXUS CHESS AI is a terminal-only application. There is no GUI installer wizard.

## Portable package

1. Extract `NEXUS-CHESS-AI-1.0.0.zip`.
2. Open PowerShell in the extracted folder.
3. Verify and run:

```powershell
Get-FileHash .\chess-ai.exe -Algorithm SHA256
.\chess-ai.exe --version
.\chess-ai.exe doctor
```

The executable is unsigned. SHA-256 verifies integrity, not publisher identity.
No antivirus certification is claimed.

## Recommended directories

| Item | Default |
| --- | --- |
| Data / SQLite / logs | `%LOCALAPPDATA%\NexusChessAI` |
| Dedicated Chrome profile | `%LOCALAPPDATA%\NexusChess\ChromeProfile` |
| Stockfish (external) | `engines\stockfish\stockfish.exe` next to project/release, or configured path |
| Chrome | installed Google Chrome |

Override data directory with:

```powershell
$env:CHESS_AI_DATA_DIR = "D:\NexusChessAI"
```

## Per-user PowerShell installer

The release includes a per-user installer script (not a signed MSI):

```powershell
powershell -ExecutionPolicy Bypass -File .\installer\install.ps1 `
  -InstallDir "$env:LOCALAPPDATA\Programs\NexusChessAI" -AddToPath
```

Then:

```powershell
& "$env:LOCALAPPDATA\Programs\NexusChessAI\chess-ai.exe" --version
```

## Stockfish

Stockfish is **not bundled**. Place a verified Stockfish 19 (or compatible)
binary at:

```text
engines/stockfish/stockfish.exe
```

or configure:

```powershell
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "C:\tools\stockfish\stockfish.exe"
```

If an expected SHA-256 is configured, it is enforced. Stockfish is GPL-3.0;
distribution obligations apply if you redistribute it.

## Chrome

Chrome is **not bundled**. Install Google Chrome; Playwright connects to the
installed Chrome over CDP. NEXUS uses a dedicated profile and refuses the main
Chrome profile.

## Build from source

```powershell
uv sync --python 3.12 --group browser --group perception
uv run ruff check src tests performance
uv run mypy
uv run pytest -q -m "not live_chrome and not live_mouse and not real_desktop"

uv run --with pyinstaller python scripts/build_release.py
```

Release output:

```text
release/NEXUS-CHESS-AI/
  portable/NEXUS-CHESS-AI-1.0.0/
  portable/NEXUS-CHESS-AI-1.0.0.zip
  installer/
  manifests/
  checksums/SHA256SUMS.txt
  release-notes/
```

## Upgrade

Replace the executable/portable folder with the new build. User data in
`%LOCALAPPDATA%\NexusChessAI` is preserved; SQLite schema initialization is
backward-compatible within the 1.x line. Run `chess-ai database backup` before a
major upgrade.

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File .\installer\uninstall.ps1
```

Application files are removed. User data is preserved by default. Explicitly add
`-RemoveData` only if you intend to delete the local database, logs, calibration,
and session history.

## Clean install evidence

Isolated temp-directory testing performed in this phase:

- portable executable copied outside the repository and run (`--version`,
  `doctor`, `database status`, benchmark);
- per-user install script copied the executable and docs;
- installed executable ran and opened the same database;
- uninstall removed application files and preserved the database;
- reinstall reused the preserved database;
- `database status` reported `integrity=ok`, schema version 2.

A clean Windows VM was not available. This is a release-candidate limitation.
