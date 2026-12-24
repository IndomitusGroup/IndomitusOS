#!/usr/bin/python3
"""Dock defaults: check the pinned apps, and show them once they're installed.

1. Every app pinned for new users has to exist: in the image, or as a Flatpak
   that's installed on first boot. Stops the build otherwise, since the dock
   would just leave the app out without saying so.
2. Cinnamon's window list skips pinned apps that aren't installed, and doesn't
   look again until the next login. Ours arrive a few minutes after the first
   one, so make it look again when apps are installed. If a new Cinnamon
   version changes that code, the build goes on without this: the apps then
   show up in the dock at the next login.

Usage: dock-defaults.py [ROOT]   (ROOT is for testing)
"""
import glob
import json
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/"
UUID = "grouped-window-list@cinnamon.org"
PINS = os.path.join(ROOT, "etc/skel/.config/cinnamon/spices", UUID, "2.json")
APPLET = os.path.join(ROOT, "usr/share/cinnamon/applets", UUID, "applet.js")

preinstalled = []
for path in glob.glob(os.path.join(ROOT, "usr/share/flatpak/preinstall.d/*.preinstall")):
    with open(path) as f:
        preinstalled += [line.strip()[len("[Flatpak Preinstall "):-1]
                         for line in f if line.startswith("[Flatpak Preinstall ")]

with open(PINS) as f:
    pins = json.load(f)["pinned-apps"]["value"]
missing = []
for pin in pins:
    name, _, kind = pin.partition(":")
    if kind == "flatpak":
        # One Flatpak can have several launchers (LibreOffice.writer, .calc).
        app = name.removesuffix(".desktop")
        found = any(app == p or app.startswith(p + ".") for p in preinstalled)
    else:
        found = os.path.exists(os.path.join(ROOT, "usr/share/applications", name))
    if not found:
        missing.append(pin)
if missing:
    sys.exit("Pinned to the dock, but not included in IndomitusOS: " + ", ".join(missing))
print(f"Dock: {len(pins)} pinned apps, all included.")

ANCHOR = "        this.signals.connect(Main.themeManager, 'theme-set',"
PATCH = """\
        // IndomitusOS: show pinned apps as soon as they're installed.
        this.signals.connect(Cinnamon.AppSystem.get_default(), 'installed-changed', () => {
            const appSystem = Cinnamon.AppSystem.get_default();
            const waiting = this.pinnedFavorites._favorites.filter( item => !item.app );
            if (waiting.some( item => appSystem.lookup_app(item.id) )) this.updateFavorites();
        });
"""
with open(APPLET) as f:
    code = f.read()
needed = ("Cinnamon.AppSystem.get_default()", "updateFavorites() {", "this.pinnedFavorites = new PinnedFavs",
          "const app = appSystem.lookup_app(id);")
if "IndomitusOS: show pinned apps" in code:
    print("Dock: already shows apps as they're installed.")
elif code.count(ANCHOR) == 1 and all(n in code for n in needed):
    with open(APPLET, "w") as f:
        f.write(code.replace(ANCHOR, PATCH + ANCHOR))
    print("Dock: shows pinned apps as soon as they're installed.")
else:
    print("::warning::Cinnamon's window list has changed, so apps installed on first boot "
          "only show up in the dock at the next login. See build_files/scripts/dock-defaults.py.")
