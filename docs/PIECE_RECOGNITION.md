# Piece Recognition

Phase 4 recognizes pieces from screenshot pixels using local template assets.
No commercial chess-site images, fonts, or network resources are used at runtime.

## Local templates

`scripts/generate_piece_templates.py` rasterizes the twelve Unicode chess glyphs
with `C:\Windows\Fonts\seguisym.ttf` (Segoe UI Symbol) and saves 128x128 RGBA
PNGs under:

```text
src/chess_ai/perception/assets/templates/standard/
```

Files are named `wK`, `wQ`, `wR`, `wB`, `wN`, `wP`, `bK`, ....

## Square sampling

For every square, `SquareDetector.sample_square()` samples four 4x4 patches near
the square corners, away from the centered piece, and takes the median BGR color.
That color is the expected square background.

`PieceClassifier` crops the square with an 8% inset, computes per-pixel maximum
absolute difference from the square background, and marks foreground pixels
above 80. This threshold keeps thin outlines and filled glyphs while suppressing
anti-aliased square edges.

If foreground is below 1.5% of the crop, the square is `EMPTY` (`.`).

## Template matching

The foreground mask is:

1. cropped to its bounding rectangle,
2. density-measured,
3. scaled aspect-preserving into a 64x64 canvas with padding, and
4. compared against each normalized template.

Score = `0.72 * IoU + 0.28 * density_similarity`.

The configured `piece_confidence_threshold` (default 0.48) decides whether a
match is accepted. A score below threshold or an invalid match becomes `?`
(`UNKNOWN`). Matches within `threshold + 0.12` are reported as
`LOW_CONFIDENCE`.

`PieceRecognizer` records confidence for all 64 squares. Any unknown or
low-confidence square makes the whole board `LOW_CONFIDENCE`; all squares can
appear in `unknown_squares` / `low_confidence_squares` and warnings. It never
silently treats an uncertain square as a normal piece.

## Verification evidence

Synthetic tests cover:

- all twelve piece codes on a standard board,
- an empty board,
- starting position in white and black orientation,
- a second (green) theme,
- occlusion producing a low-confidence square,
- strict thresholds producing `UNKNOWN`,
- noise never being silently accepted as high confidence.

The real Phase 4 integration test additionally recognizes all 32 starting pieces
from a real Chrome/Segoe UI Symbol fixture screenshot.

## Limitations

- The template profile is theme-specific in appearance, not color-specific:
  masks use alpha/shape, so light and dark square backgrounds both work.
- Severe occlusion, unusual piece sets, animation frames, or very small squares
  can produce `UNKNOWN`; those positions cannot reach execution.
- Recognition alone still does not supply castling rights, en-passant, clocks,
  or move history. DOM metadata remains required for a `COMPLETE` observation.
