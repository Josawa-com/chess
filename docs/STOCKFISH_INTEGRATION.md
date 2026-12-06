# Stockfish Integration

## 1. Verified local binary

Phase 3 was tested with:

- **Stockfish 19**
- Official repository: `official-stockfish/Stockfish`
- Release tag: `sf_19`
- Asset: `stockfish-windows-x86-64-universal.zip`
- Published: 2026-09-05
- Zip SHA-256:
  `3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7`
- Local executable SHA-256:
  `45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0`
- License: **GPL v3** (`Copying.txt` in the official archive)

The zip digest matched the GitHub release asset digest before extraction. The
executable was then copied to `engines/stockfish/stockfish.exe` for local
discovery. Binaries and extracted sources are git-ignored.

NEXUS does not auto-download or auto-execute arbitrary binaries.

## 2. Discovery order

1. `CHESS_AI_ENGINE__STOCKFISH_PATH` (Pydantic setting)
2. `STOCKFISH_PATH` / `STOCKFISH_BINARY`
3. configured extra search paths
4. `<project>/engines/stockfish/`
5. common Stockfish folders and `PATH`

Every candidate must:

- be a file;
- use `.exe` on Windows;
- begin with the Windows PE header `MZ`;
- match `CHESS_AI_ENGINE__EXPECTED_SHA256` when configured.

`engine locate` displays the path, source, SHA-256, and verification state.

If absent, commands report `NOT_CONFIGURED`; no analysis is fabricated.

## 3. Persistent process

`EngineManager` owns one UCI process:

```text
STOPPED -> STARTING -> READY -> ANALYZING -> READY
                         |          |
                         v          v
                       ERROR <------+
```

Start:

1. locate and validate executable;
2. `asyncio` `popen_uci` (no shell);
3. ping/ready handshake;
4. read `engine.id` and `engine.options`;
5. validate/apply Threads, Hash, UCI_ShowWDL, optional Skill;
6. mark READY;
7. record PID, options, warnings.

Analysis reuses the same process. Phase 3 performance tests verified the same PID
across repeated analyses.

## 4. UCI options actually advertised by Stockfish 19

The test run discovered 19 options, including:

| Option | Type | Default | Range |
| --- | --- | --- | --- |
| Threads | spin | 1 | 1–1024 |
| Hash | spin | 16 | 1–33554432 |
| MultiPV | spin | 1 | 1–256 |
| UCI_ShowWDL | check | false | — |
| Skill Level | spin | 20 | 0–20 |

Configured in Phase 3 tests:

```text
Threads: 2
Hash: 128 MB
MultiPV: requested at analysis time (1–3 in CLI)
UCI_ShowWDL: true
```

MultiPV is automatically managed by python-chess; it is passed to `analyse()`,
not configured as a static UCI option.

## 5. Analysis limits

`SearchLimit` supports:

- time (`--time`);
- depth (`--depth`);
- nodes (`--nodes`);
- MultiPV (`--multipv 1..3`).

At least one limit is required. Defaults are configurable.

## 6. Timeout, cancellation, crash, restart

- Analysis runs under `asyncio.wait_for`.
- On timeout, NEXUS sends `stop`, pings the engine, and raises
  `EngineTimeoutError`.
- If recovery fails, state becomes `ERROR`.
- Caller can `restart()`.
- `EngineManager` checks the transport return code and UCI ping before analysis.
- Shutdown sends `quit`, waits, then terminates/kills only if necessary.

Tested:

- real timeout with 50 ms hard timeout against a longer search;
- recovery and successful analysis afterwards;
- same engine PID reused;
- clean shutdown with no orphan process.

## 7. CLI

```powershell
uv run chess-ai engine status
uv run chess-ai engine locate
uv run chess-ai engine test
uv run chess-ai engine configure
```

`engine status` does not start the engine. `engine test`/`configure` start a real
process, report actual options, then shut it down.

## 8. Safety

- no `shell=True`;
- engine commands are fixed UCI strings from NEXUS, never page content;
- FEN/PGN inputs bounded;
- Threads/Hash restricted by configuration and actual engine bounds;
- no mouse execution;
- no autonomous move selection.
