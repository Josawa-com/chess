"""Generate local piece template assets for the standard fixture theme.

The glyphs are rasterized locally with Segoe UI Symbol. No commercial website
assets are used.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

GLYPHS = {
    "wK": "♔",
    "wQ": "♕",
    "wR": "♖",
    "wB": "♗",
    "wN": "♘",
    "wP": "♙",
    "bK": "♚",
    "bQ": "♛",
    "bR": "♜",
    "bB": "♝",
    "bN": "♞",
    "bP": "♟",
}
FONT_PATH = Path("C:/Windows/Fonts/seguisym.ttf")
OUT = Path("src/chess_ai/perception/assets/templates/standard")


def render(code: str, glyph: str) -> None:
    font = ImageFont.truetype(str(FONT_PATH), 112)
    canvas = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.text((80, 80), glyph, font=font, fill=(0, 0, 0, 255), anchor="mm")
    bbox = canvas.getbbox()
    if bbox is None:
        raise RuntimeError(f"no glyph pixels for {code}")
    cropped = canvas.crop(bbox)
    side = max(cropped.width, cropped.height)
    padded = Image.new("RGBA", (side + 16, side + 16), (0, 0, 0, 0))
    padded.alpha_composite(
        cropped,
        ((padded.width - cropped.width) // 2, (padded.height - cropped.height) // 2),
    )
    padded = padded.resize((96, 96), Image.Resampling.LANCZOS)
    final = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    final.alpha_composite(padded, (16, 16))
    final.save(OUT / f"{code}.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for code, glyph in GLYPHS.items():
        render(code, glyph)
    print(f"generated {len(GLYPHS)} templates in {OUT}")


if __name__ == "__main__":
    main()
