#!/usr/bin/python3
"""Make links inside the theme, icon and font folders work wherever those
folders are shared.

Fedora saves space in some packages (Linux Mint's themes and icons, for one) by
replacing identical files with links to a fixed path, such as
/usr/share/themes/Mint-Y/gtk-3.0/gtk.css. App boxes see these folders under
/usr/local/share instead, where such a link leads nowhere: apps in a box then
fall back to a plain look. Relative links work in both places. A file that's
linked from outside these folders is copied in.

    portable-theme-links.py [ROOT]
"""
import os
import shutil
import sys

ROOT = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else ""
SHARED = ("/usr/share/themes", "/usr/share/icons", "/usr/share/fonts")


def shared(path):
    return any(path.startswith(folder + "/") for folder in SHARED)


changed = copied = broken = 0
for tree in SHARED:
    for folder, dirs, files in os.walk(ROOT + tree):
        for name in dirs + files:
            path = os.path.join(folder, name)
            if not os.path.islink(path):
                continue
            target = os.readlink(path)
            here = folder[len(ROOT):]
            goal = os.path.normpath(target if target.startswith("/") else os.path.join(here, target))
            if target.startswith("/") and shared(goal):
                os.unlink(path)
                os.symlink(os.path.relpath(goal, here), path)
                changed += 1
            elif not shared(goal) and os.path.isfile(ROOT + goal):
                os.unlink(path)
                shutil.copy2(ROOT + goal, path)
                copied += 1
            if os.path.islink(path) and not os.path.exists(os.path.join(folder, os.readlink(path))):
                broken += 1
print(f"Theme and icon links: {changed} made relative, {copied} replaced by the file, {broken} lead nowhere")
