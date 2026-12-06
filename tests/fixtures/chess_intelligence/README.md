# Chess intelligence fixture

Local, data-driven fixture for Phase 3 browser-to-chess tests. It is not a chess
rules implementation: the scenarios were generated and validated with
`python-chess`, then rendered as DOM squares.

Each square exposes `data-square`, occupied squares expose `data-piece`
(`wK`, `bQ`, etc.), and the root exposes:

```text
data-chess-fixture="local"
data-current-fen
data-initial-fen
data-move-history   (JSON array of SAN moves)
data-side-to-move
data-orientation
```

Scenarios: start, normal move, capture, check, checkmate, castling, en passant,
promotion, stalemate, insufficient-material draw, deliberate desync, and
position-only (no FEN/history/side metadata).
