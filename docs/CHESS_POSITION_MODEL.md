# Chess Position Model

## 1. Source of truth

All chess legality is delegated to `python-chess` (version 1.11.2 in Phase 3).
NEXUS does not implement its own move generator.

Modules:

```text
fen_manager.py       FEN validation/normalization
board_state.py       board + history
position_processor.py high-level operations
move_validator.py    SAN/UCI parsing and legality
game_history.py      PGN parse/serialize/replay
game_status.py       check/mate/stalemate/draw/repetition
notation.py          human-readable notation
```

## 2. BoardState

`BoardState` contains:

- `chess.Board`;
- initial FEN;
- SAN move history;
- UCI move history;
- warnings.

Copying retains the move stack, which matters for repetition and draw claims.

## 3. FEN priority

When reconstructing from a browser observation:

1. **Current FEN from the page** — validated with python-chess.
2. **Initial FEN + replayable move history** — replay each move legally.
3. **Validated SAN/UCI history with known initial position.**
4. **Piece placement only** — synthetic FEN, explicitly incomplete.

Piece-only positions cannot establish:

- castling rights;
- en passant target;
- halfmove clock;
- fullmove number;
- repetition history;
- side to move if the page does not expose it.

NEXUS therefore marks them `INCOMPLETE`, emits warnings, sets confidence to
roughly 0.55, and `analysis_ready=false`.

## 4. BoardObservation

The browser adapter produces:

```text
source_tab_id
source_url
observation_timestamp
board_elements
piece_positions
side_to_move
move_history
initial_position
current_fen
board_orientation
observation_confidence
observation_completeness
warnings
metadata
```

Completeness:

- `COMPLETE`
- `INCOMPLETE`
- `POSITION_DESYNC`
- `INVALID`

## 5. Browser fixture adapter

`LocalFixtureChessAdapter` reads only the local fixture contract:

- root `data-chess-fixture="local"`;
- squares with `data-square`;
- occupied squares with `data-piece` (`wK`, `bQ`, etc.);
- root `data-current-fen`, `data-initial-fen`, `data-move-history`,
  `data-side-to-move`, `data-orientation`.

No generic selector is assumed for arbitrary chess websites. Every new platform
requires its own adapter.

## 6. Reconciliation

`observation_reconciler.py` compares:

- piece placement;
- side to move when known;
- normalized current FEN.

Replay and observed pieces must agree. Any mismatch produces
`POSITION_DESYNC`, confidence 0, and a resynchronization requirement. NEXUS does
not analyze or execute from a desynchronized position as if it were verified.

## 7. Persistence

`board-state.json` stores the last BoardObservation and reconciliation result.
Commands:

```powershell
uv run chess-ai board observe
uv run chess-ai board status
uv run chess-ai board fen
uv run chess-ai board reconcile
```

`board fen` prints a warning if the stored FEN is not `COMPLETE`.

## 8. Special positions

The local fixture and unit tests cover:

- normal moves;
- captures;
- check;
- checkmate;
- castling;
- en passant;
- promotion;
- stalemate;
- insufficient-material draw;
- repetition;
- deliberate desync;
- incomplete position-only metadata.

## 9. Limits

- A piece array alone is not a full game history.
- Synthetic metadata is not execution-safe.
- PGN/FEN input is length-bounded and malformed input fails closed.
- No automatic move execution exists in Phase 3.
