#!/usr/bin/python3
"""Dock defaults: check the pinned apps, and show them once they're installed.

1. Every app pinned for new users should exist: in the image, or as a Flatpak
   that's installed on first boot. If a launcher in the image goes by another
   name (distributions rename them), it's found by the command it runs, and the
   pin is corrected. If there is none, the build goes on with a warning: the
   dock leaves that app out, which isn't worth holding up updates for.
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
import shlex
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/"
UUID = "grouped-window-list@cinnamon.org"
PINS = os.path.join(ROOT, "etc/skel/.config/cinnamon/spices", UUID, "2.json")
APPS = os.path.join(ROOT, "usr/share/applications")
APPLET = os.path.join(ROOT, "usr/share/cinnamon/applets", UUID, "applet.js")

preinstalled = []
for path in glob.glob(os.path.join(ROOT, "usr/share/flatpak/preinstall.d/*.preinstall")):
    with open(path) as f:
        preinstalled += [line.strip()[len("[Flatpak Preinstall "):-1]
                         for line in f if line.startswith("[Flatpak Preinstall ")]



def find_launcher(command):
    """The launcher in the image that runs this command, or None."""
    found = []
    for path in glob.glob(os.path.join(APPS, "*.desktop")):
        entry, section = {}, ""
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    section = line
                elif section == "[Desktop Entry]" and "=" in line:
                    key, _, value = line.partition("=")
                    entry.setdefault(key.strip(), value.strip())
        if "true" in (entry.get("NoDisplay"), entry.get("Hidden")):
            continue
        try:
            words = shlex.split(entry.get("Exec", ""))
        except ValueError:
            continue
        if words and os.path.basename(words[0]) == command:
            # The plain one, rather than, say, "pix --import".
            options = [w for w in words[1:] if not w.startswith("%")]
            found.append((len(options), os.path.basename(path)))
    return min(found)[1] if found else None


with open(PINS) as f:
    settings = json.load(f)
pins = settings["pinned-apps"]["value"]
renamed = False
missing = []
for i, pin in enumerate(pins):
    name, _, kind = pin.partition(":")
    app = name.removesuffix(".desktop")
    if kind == "flatpak":
        # One Flatpak can have several launchers (LibreOffice.writer, .calc).
        if not any(app == p or app.startswith(p + ".") for p in preinstalled):
            missing.append(pin)
    elif not os.path.exists(os.path.join(APPS, name)):
        actual = find_launcher(app)
        if actual:
            print(f"Dock: {name} is called {actual} here.")
            pins[i] = actual
            renamed = True
        else:
            missing.append(pin)
if renamed:
    with open(PINS, "w") as f:
        json.dump(settings, f, indent=4)
        f.write("\n")
if missing:
    print("::warning::Pinned to the dock, but not included in IndomitusOS: " + ", ".join(missing))
    print("Launchers in the image: " + " ".join(sorted(os.listdir(APPS))))
else:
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
