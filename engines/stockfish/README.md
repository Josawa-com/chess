# Stockfish binaries

Download Stockfish separately and place the executable here, for example:

```text
engines/stockfish/stockfish.exe
```

Then configure:

```powershell
$env:CHESS_AI_ENGINE__STOCKFISH_PATH = "$PWD\engines\stockfish\stockfish.exe"
```

Phase 1 only checks whether the configured executable exists. It does not start
the engine. Stockfish integration belongs to Phase 3.
