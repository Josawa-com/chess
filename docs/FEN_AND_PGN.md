# FEN and PGN

## 1. FEN

NEXUS requires 4–6 fields and normalizes to the standard six:

1. piece placement;
2. side to move;
3. castling rights;
4. en passant target;
5. halfmove clock;
6. fullmove number.

Validation uses:

- maximum FEN length;
- python-chess FEN parser;
- `Board.is_valid()` legality checks;
- status diagnostics such as impossible check, too many kings/pawns, invalid
  en-passant square, or invalid castling rights.

Invalid input raises `InvalidFenError` and never reaches Stockfish.

Commands:

```powershell
uv run chess-ai board validate --fen "<FEN>"
```

## 2. Position-only synthesis

When a browser provides only pieces, `FenManager.from_pieces` may construct a FEN
using explicitly synthetic defaults:

```text
castling:   none
en passant: none
halfmove:   0
fullmove:   1
side:       page value, or configured synthetic default
```

The resulting observation is `INCOMPLETE`, warning-labelled, and not marked
execution-ready.

## 3. SAN and UCI

- SAN parsing uses `board.parse_san`.
- UCI parsing uses `chess.Move.from_uci`.
- Legality is checked against `board.legal_moves`.
- SAN serialization uses `board.san`.
- PV SAN conversion replays on a copied board and stops at the first illegal
  move with a warning.

## 4. Game history

`BoardState` retains:

- starting FEN;
- SAN move list;
- UCI move list;
- python-chess board and stack.

`game_history.replay_moves()` replays SAN or UCI from a specified initial FEN.
Repetition and draw claims depend on the move stack, so FEN-only positions cannot
reconstruct repetition history.

## 5. PGN

`parse_pgn`:

- enforces a size limit;
- reads a game with python-chess;
- rejects missing games, malformed/illegal moves, and meaningless input;
- enforces a maximum move count;
- replays every mainline move legally;
- records headers, result, initial/final FEN, SAN/UCI history.

`serialize_pgn` writes headers and the mainline and can preserve a non-standard
starting FEN through `SetUp`/`FEN` headers.

Commands:

```powershell
uv run chess-ai analyze --pgn game.pgn
uv run chess-ai analyze --file game.pgn
uv run chess-ai analyze --file position.fen
```

## 6. Limits

Default limits:

```text
FEN:          500 chars
PGN:          1,000,000 chars
History:      2,000 moves
```

Missing or malformed files exit with an actionable error. No partial analysis is
run on invalid input.

## 7. Supported test cases

- starting position;
- castling rights and castling move;
- en passant;
- promotion;
- check;
- checkmate;
- stalemate;
- insufficient material;
- threefold repetition;
- PGN replay;
- malformed PGN;
- illegal PGN/SAN/UCI moves;
- synthetic position-only FEN.
