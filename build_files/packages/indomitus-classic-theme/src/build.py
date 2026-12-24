#!/usr/bin/env python3
"""Expand gtk.css.in into Indomitus-Classic/gtk-3.0/gtk.css."""
import re
import sys

src, out = sys.argv[1], sys.argv[2]
css = open(src).read()


def asset(m):
    n = m.group(1)
    return f'-gtk-scaled(url("assets/{n}.png"), url("assets/{n}@2.png"))'


css = re.sub(r"ASSET\(([\w-]+)\)", asset, css)

# Solid plate behind the title: the glyphs' shadow, offset over a grid,
# clears the pinstripes 7px either side of the text and 5px above/below.
shadows = []
for dy in range(-5, 6):
    for dx in range(-7, 8, 2):
        shadows.append(f"{dx}px {dy}px @classic")
for dy in range(-5, 6):
    shadows.append(f"8px {dy}px @classic")
    shadows.append(f"-8px {dy}px @classic")
for dy in range(-5, 6):
    for dx in (-6, -4, -2, 0, 2, 4, 6):
        shadows.append(f"{dx}px {dy}px @classic")
css = css.replace("TITLE_PLATE", ", ".join(shadows))

open(out, "w").write(css)
print(f"wrote {out}: {len(css.splitlines())} lines, {len(shadows)} title shadows")
