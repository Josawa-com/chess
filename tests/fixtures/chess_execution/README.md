# Chess execution fixture

Local-only, localhost-bound fixture used by Phase 4 tests and manual authorized
execution experiments.

- `server.py` serves the page and a small JSON API.
- Move legality is validated on the server by `python-chess`.
- The browser renders the FEN and sends source/destination clicks.
- Piece images are the local standard template assets.
- The page exposes the Phase 2/3 DOM data attributes, including current FEN,
  initial FEN, move history, side to move, and orientation.
- Promotion defaults to the selected promotion dropdown value (queen by
  default); a production platform adapter would need its own promotion UI logic.

Run:

```powershell
uv run python tests/fixtures/chess_execution/server.py --port 8765
```

Then open `http://127.0.0.1:8765/index.html` in the managed Chrome window.
No public chess website is used.
