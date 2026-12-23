#!/usr/bin/python3
"""Show our wallpapers as "IndomitusOS" in System Settings > Backgrounds.

Cinnamon names each collection after its file and lowercases all but the
first letter, giving "Indomitusos". It has a special case for Linux Mint's
name; this adds one for ours, with our icon, at the top of the list.
It's only cosmetic, so if Cinnamon's code changes this warns and moves on.
"""
import glob
import os
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else \
    "/usr/share/cinnamon/cinnamon-settings/modules/cs_backgrounds.py"
MARK = 'if display_name == "Indomitusos":'
try:
    with open(path) as f:
        text = f.read()
except OSError as e:
    sys.exit(print(f"WARNING: wallpaper collection not renamed: {e}"))
if MARK in text:
    sys.exit(print("Wallpaper collection already renamed"))

new, count = re.subn(
    r"^( +)(backgrounds\.append\(\[\[False, icon, display_name,)",
    lambda m: (f'{m[1]}{MARK}\n{m[1]}    display_name = "IndomitusOS"\n'
               f'{m[1]}    icon = "indomitusos-symbolic"\n{m[1]}    order = 0\n{m[1]}{m[2]}'),
    text, flags=re.M)
if count != 1:
    sys.exit(print("WARNING: wallpaper collection not renamed: Cinnamon's code has changed"))
compile(new, path, "exec")
with open(path, "w") as f:
    f.write(new)
for pyc in glob.glob(os.path.join(os.path.dirname(path), "__pycache__", "cs_backgrounds.*")):
    os.remove(pyc)
print("Wallpaper collection renamed to IndomitusOS")
