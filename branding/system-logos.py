#!/usr/bin/env python3
"""Makes the pictures in build_files/packages/indomitusos-logos/ from the shield
in the Welcome package. Only needed again when the shield or the name changes.

Usage: system-logos.py FONT   (Inter SemiBold; needs Pillow)"""
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build_files", "packages")
OUT = os.path.join(ROOT, "indomitusos-logos")
shield = Image.open(os.path.join(ROOT, "indomitusos-welcome", "logo.png")).convert("RGBA")
shield = shield.crop(shield.getbbox())


def scaled(height):
    return shield.resize((round(shield.width * height / shield.height), height), Image.LANCZOS)


def with_name(height, colour):
    """The shield with the name next to it."""
    font = ImageFont.truetype(sys.argv[1], round(height * 0.46))
    mark, gap = scaled(height), round(height * 0.28)
    if colour == (255, 255, 255):       # the wings are hard to see on black
        mark = ImageEnhance.Brightness(mark).enhance(1.45)
    left, top, right, bottom = font.getbbox("IndomitusOS")
    picture = Image.new("RGBA", (mark.width + gap + right - left + 2, height), colour + (0,))
    picture.paste(mark, (0, 0))
    ImageDraw.Draw(picture).text((mark.width + gap - left, (height - (bottom - top)) // 2 - top),
                                 "IndomitusOS", font=font, fill=colour + (255,))
    return picture


def square(size):
    mark = shield.copy()
    mark.thumbnail((size, size), Image.LANCZOS)
    picture = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    picture.paste(mark, ((size - mark.width) // 2, (size - mark.height) // 2))
    return picture


os.makedirs(os.path.join(OUT, "icons"), exist_ok=True)
with_name(56, (255, 255, 255)).save(os.path.join(OUT, "watermark.png"))      # on black, while starting
with_name(96, (255, 255, 255)).save(os.path.join(OUT, "logo-white.png"))
with_name(96, (32, 38, 42)).save(os.path.join(OUT, "logo.png"))              # on light backgrounds
for size in (16, 22, 24, 32, 36, 48, 96, 256):
    square(size).save(os.path.join(OUT, "icons", f"{size}.png"))
