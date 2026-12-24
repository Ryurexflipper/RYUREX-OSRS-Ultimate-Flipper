#!/usr/bin/env python3
"""Build public/og-image.png (1200x630), the card shown when a link to the site is shared.

Run from anywhere: python3 scripts/make-og-image.py
Needs Pillow and the installed `geist` npm package (for the site's own font).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WEB = Path(__file__).resolve().parents[1]
FONTS = WEB / "node_modules" / "geist" / "dist" / "fonts" / "geist-sans"
OUT = WEB / "public" / "og-image.png"

# The site's dark palette (src/styles/globals.css).
BG, TEXT, MUTED, ACCENT, BORDER = "#0f1115", "#e6ecff", "#9fb1d6", "#4da3ff", "#2a3244"


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"Geist-{weight}.ttf"), size)


def main() -> None:
    img = Image.new("RGB", (1200, 630), BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 1200, 10), fill=ACCENT)

    mascot = Image.open(WEB / "public" / "ryurex_mascot.png").convert("RGBA")
    mascot = mascot.crop(mascot.getbbox())
    mascot.thumbnail((300, 360), Image.LANCZOS)
    img.paste(mascot, (870 + (270 - mascot.width) // 2, 70 + (360 - mascot.height) // 2), mascot)

    draw.text((70, 85), "Ryurexflipper", font=font("Black", 108), fill=TEXT)
    for i, line in enumerate(("Free Grand Exchange", "flipping tools for", "Old School RuneScape")):
        draw.text((72, 242 + i * 66), line, font=font("SemiBold", 56), fill=TEXT)

    draw.line((72, 485, 1128, 485), fill=BORDER, width=2)
    draw.text((72, 525), "Every profit shown after tax", font=font("Medium", 40), fill=MUTED)
    draw.text((1128, 525), "ryurexflipper.bond", font=font("Bold", 40), fill=ACCENT, anchor="ra")

    img.save(OUT, optimize=True)
    print(f"{OUT} {img.size} {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
