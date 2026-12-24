#!/usr/bin/env python3
"""Pixel-art assets for the Indomitus Classic theme, drawn by hand in PIL.

Every asset is drawn at 1x on an exact pixel grid, then scaled 2x with
nearest-neighbour so HiDPI keeps the hard-edged classic look.
"""
import os
import sys
from PIL import Image, ImageDraw

OUT = sys.argv[1]

# Palette ------------------------------------------------------------------
T = (0, 0, 0, 0)
W = (255, 255, 255, 255)
L = (238, 238, 238, 255)
B = (221, 221, 221, 255)   # grey base
M = (187, 187, 187, 255)
S = (153, 153, 153, 255)
D = (119, 119, 119, 255)
E = (85, 85, 85, 255)
K = (0, 0, 0, 255)
# lavender accent
LH = (238, 238, 255, 255)
LF = (204, 204, 255, 255)
LS = (153, 153, 204, 255)
LD = (102, 102, 153, 255)


def save(img, name, dirs):
    for d in dirs:
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
        img.save(os.path.join(OUT, d, name + ".png"))
        big = img.resize((img.width * 2, img.height * 2), Image.NEAREST)
        big.save(os.path.join(OUT, d, name + "@2.png"))


def px(img, pts, c):
    for x, y in pts:
        if 0 <= x < img.width and 0 <= y < img.height:
            img.putpixel((x, y), c)


def bevel_box(img, x0, y0, x1, y1, face, hi, lo, border=K):
    """1px black border, 1px highlight top/left, 1px shadow bottom/right."""
    d = ImageDraw.Draw(img)
    d.rectangle([x0, y0, x1, y1], fill=face, outline=border)
    d.line([x0 + 1, y0 + 1, x1 - 1, y0 + 1], fill=hi)
    d.line([x0 + 1, y0 + 1, x0 + 1, y1 - 1], fill=hi)
    d.line([x0 + 2, y1 - 1, x1 - 1, y1 - 1], fill=lo)
    d.line([x1 - 1, y0 + 2, x1 - 1, y1 - 1], fill=lo)


GTK = ["gtk-3.0/assets"]
CIN = ["cinnamon/assets"]
WM = ["metacity-1"]

# Check boxes: 14x14 canvas, box occupies (0,2)-(11,13); the check
# overflows the top-right corner.
CHECK_MARK = [
    # (x, y) of a 2px-thick stroke: short leg down-right, long leg up-right
    (2, 6), (3, 7), (4, 8), (5, 9), (5, 10), (4, 9),
    (6, 8), (7, 7), (8, 6), (9, 5), (10, 4), (11, 3), (12, 2), (13, 1),
]


def checkbox(state, checked, mixed=False):
    img = Image.new("RGBA", (14, 14), T)
    if state == "normal":
        bevel_box(img, 0, 2, 11, 13, L, W, S)
    elif state == "active":
        bevel_box(img, 0, 2, 11, 13, D, E, S)
    else:  # insensitive
        bevel_box(img, 0, 2, 11, 13, B, B, B, border=S)
    mark = K if state != "insensitive" else S
    if state == "active":
        mark = W
    if checked:
        for x, y in CHECK_MARK:
            px(img, [(x, y), (x, y + 1)], mark)
        # white edge so the overflowing tip reads against dark backgrounds
        if state == "normal":
            px(img, [(12, 3), (13, 2)], W)
    if mixed:
        d = ImageDraw.Draw(img)
        d.rectangle([3, 7, 8, 8], fill=mark)
    return img


for st in ("normal", "active", "insensitive"):
    suffix = "" if st == "normal" else "-" + st
    save(checkbox(st, False), "check" + suffix, GTK + CIN)
    save(checkbox(st, True), "check-checked" + suffix, GTK + CIN)
    save(checkbox(st, False, mixed=True), "check-mixed" + suffix, GTK + CIN)

# Radio buttons: 12x12, hand-plotted circle ---------------------------------
RADIO = [
    "....KKKK....",
    "..KKWWWWKK..",
    ".KWWLLLLLSK.",
    ".KWLLLLLLSK.",
    "KWLLLLLLLLSK",
    "KWLLLLLLLLSK",
    "KWLLLLLLLLSK",
    "KWLLLLLLLLSK",
    ".KLLLLLLLSK.",
    ".KSLLLLLSSK.",
    "..KKSSSSKK..",
    "....KKKK....",
]


def radio(state, checked):
    cmap = {
        "normal": {"K": K, "W": W, "L": L, "S": S},
        "active": {"K": K, "W": E, "L": D, "S": S},
        "insensitive": {"K": S, "W": B, "L": B, "S": B},
    }[state]
    img = Image.new("RGBA", (12, 12), T)
    for y, row in enumerate(RADIO):
        for x, ch in enumerate(row):
            if ch in cmap:
                img.putpixel((x, y), cmap[ch])
    if checked:
        dot = {"normal": K, "active": W, "insensitive": S}[state]
        d = ImageDraw.Draw(img)
        d.rectangle([4, 4, 7, 7], fill=dot)
        d.rectangle([5, 3, 6, 8], fill=dot)
        d.rectangle([3, 5, 8, 6], fill=dot)
    return img


for st in ("normal", "active", "insensitive"):
    suffix = "" if st == "normal" else "-" + st
    save(radio(st, False), "radio" + suffix, GTK + CIN)
    save(radio(st, True), "radio-checked" + suffix, GTK + CIN)

# Window title-bar boxes: 13x13 ---------------------------------------------
def wm_box(kind, state):
    img = Image.new("RGBA", (13, 13), T)
    d = ImageDraw.Draw(img)
    # recessed well: shadow top/left, highlight bottom/right
    d.line([0, 0, 12, 0], fill=S)
    d.line([0, 0, 0, 12], fill=S)
    d.line([1, 12, 12, 12], fill=W)
    d.line([12, 1, 12, 12], fill=W)
    if state == "pressed":
        bevel_box(img, 1, 1, 11, 11, D, E, M)
        ink, ink2 = W, E
    elif state == "prelight":
        bevel_box(img, 1, 1, 11, 11, LF, LH, LS)
        ink, ink2 = K, LH
    else:
        bevel_box(img, 1, 1, 11, 11, L, W, M)
        # soft diagonal gradient on the face
        for i in range(3, 10):
            px(img, [(i, 9), (9, i)], M)
        ink, ink2 = K, W
    if kind == "zoom":
        d.rectangle([3, 3, 7, 7], outline=ink)
        px(img, [(4, 8), (8, 4), (8, 8)] + [(x, 8) for x in range(4, 9)] + [(8, y) for y in range(4, 9)], ink2 if state != "pressed" else E)
    elif kind == "collapse":
        d.line([3, 5, 9, 5], fill=ink)
        d.line([3, 6, 9, 6], fill=ink)
        d.line([3, 7, 9, 7], fill=ink2 if state != "pressed" else E)
    return img


for kind in ("close", "zoom", "collapse"):
    for st in ("normal", "prelight", "pressed"):
        save(wm_box(kind, st), f"{kind}-{st}", WM + GTK)

# Pinstripe tile (1 x 2): highlight ridge over shadow ridge ----------------
stripe = Image.new("RGBA", (1, 2), T)
stripe.putpixel((0, 0), W)
stripe.putpixel((0, 1), S)
for d in WM + GTK + CIN:
    os.makedirs(os.path.join(OUT, d), exist_ok=True)
    stripe.save(os.path.join(OUT, d, "pinstripe.png"))
    stripe.resize((2, 4), Image.NEAREST).save(os.path.join(OUT, d, "pinstripe@2.png"))

# Scrollbar thumb grips ------------------------------------------------------
def grip(vertical):
    img = Image.new("RGBA", (7, 8), T)
    for r in range(4):
        y = r * 2
        for x in range(7):
            img.putpixel((x, y), LH)
            img.putpixel((x, y + 1), LD)
    return img if vertical else img.transpose(Image.Transpose.ROTATE_90)


save(grip(True), "grip-v", GTK + CIN)
save(grip(False), "grip-h", GTK + CIN)

# Arrows: solid black triangles ---------------------------------------------
def arrow(direction, color, size=4):
    w, h = size * 2 - 1, size
    img = Image.new("RGBA", (w, h), T)
    for row in range(size):
        for x in range(row, w - row):
            img.putpixel((x, size - 1 - row), color)  # pointing up
    if direction == "down":
        img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    elif direction == "left":
        img = img.transpose(Image.Transpose.ROTATE_90)
    elif direction == "right":
        img = img.transpose(Image.Transpose.ROTATE_270)
    return img


for dname in ("up", "down", "left", "right"):
    save(arrow(dname, K), f"arrow-{dname}", GTK + CIN)
    save(arrow(dname, S), f"arrow-{dname}-insensitive", GTK + CIN)
    save(arrow(dname, W), f"arrow-{dname}-selected", GTK + CIN)

# Disclosure triangles: 9x9, black outline + grey fill -----------------------
def disclosure(expanded, hot=False):
    img = Image.new("RGBA", (9, 9), T)
    fill = LF if hot else S
    # right-pointing: columns 2..6, rows 0..8
    for x in range(5):
        top, bot = x, 8 - x
        for y in range(top, bot + 1):
            img.putpixel((x + 2, y), K if y in (top, bot) or x == 0 else fill)
    px(img, [(6, 4)], K)
    if expanded:
        img = img.transpose(Image.Transpose.ROTATE_270)
    return img


save(disclosure(False), "disclosure", GTK + CIN)
save(disclosure(True), "disclosure-open", GTK + CIN)
save(disclosure(False, True), "disclosure-hover", GTK + CIN)
save(disclosure(True, True), "disclosure-open-hover", GTK + CIN)

# Slider thumbs: pentagon "pointer" ------------------------------------------
def slider(state, vertical=False):
    img = Image.new("RGBA", (11, 15), T)
    face, hi, lo = {
        "normal": (LF, LH, LS),
        "active": (LS, LF, LD),
        "insensitive": (B, B, B),
    }[state]
    out = S if state == "insensitive" else K
    for y in range(15):
        i = max(0, y - 9)
        x0, x1 = i, 10 - i
        if x0 > x1:
            continue
        for x in range(x0, x1 + 1):
            img.putpixel((x, y), face)
        if y == 0 or x0 == x1:
            for x in range(x0, x1 + 1):
                img.putpixel((x, y), out)
        else:
            img.putpixel((x0, y), out)
            img.putpixel((x1, y), out)
            img.putpixel((x0 + 1, y), hi)
            if x1 - 1 > x0 + 1:
                img.putpixel((x1 - 1, y), lo)
    d = ImageDraw.Draw(img)
    d.line([1, 1, 9, 1], fill=hi)
    if state != "insensitive":
        for x in (3, 5, 7):
            d.line([x, 3, x, 8], fill=hi)
            d.line([x + 1, 3, x + 1, 8], fill=LD if state == "normal" else K)
    if vertical:
        img = img.transpose(Image.Transpose.ROTATE_90).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return img


for st in ("normal", "active", "insensitive"):
    suffix = "" if st == "normal" else "-" + st
    save(slider(st), "slider-h" + suffix, GTK + CIN)
    save(slider(st, True), "slider-v" + suffix, GTK + CIN)

# Menu check / bullet (no box, as in classic menus) -------------------------
def menu_check(color):
    img = Image.new("RGBA", (12, 12), T)
    for x, y in CHECK_MARK:
        px(img, [(x - 1, y + 1), (x - 1, y + 2)], color)
    return img


def menu_bullet(color):
    img = Image.new("RGBA", (12, 12), T)
    d = ImageDraw.Draw(img)
    d.rectangle([4, 3, 7, 8], fill=color)
    d.rectangle([3, 4, 8, 7], fill=color)
    return img


for name, c in (("", K), ("-selected", W), ("-insensitive", S)):
    save(menu_check(c), "menu-check" + name, GTK + CIN)
    save(menu_bullet(c), "menu-bullet" + name, GTK + CIN)

# Generic "computer" emblem for the Cinnamon menu button ---------------------
# (deliberately not any company's logo: a tiny beige all-in-one)
CPU = [
    "..KKKKKKKKKK..",
    ".KWWWWWWWWWWK.",
    ".KWKKKKKKKKMK.",
    ".KWKCCCCCCKMK.",
    ".KWKCWCCCCKMK.",
    ".KWKCCCCCCKMK.",
    ".KWKCCCCCCKMK.",
    ".KWKKKKKKKKMK.",
    ".KWWWWWWWWWMK.",
    ".KWWWWWWKKKMK.",
    ".KWMMMMMMMMMK.",
    "..KKKKKKKKKK..",
    "..KMMMMMMMMK..",
    "..KKKKKKKKKK..",
]
cmap = {"K": K, "W": (240, 236, 222, 255), "M": (190, 184, 168, 255), "C": (102, 102, 204, 255)}
cpu = Image.new("RGBA", (14, 14), T)
for y, row in enumerate(CPU):
    for x, ch in enumerate(row):
        if ch in cmap:
            cpu.putpixel((x, y), cmap[ch])
save(cpu, "computer", CIN)

print("assets written to", OUT)
