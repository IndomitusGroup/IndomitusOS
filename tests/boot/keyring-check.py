#!/usr/bin/python3
"""Ask the desktop for an app's secret, the way Flatpak apps do.

An app that keeps a password or a sign-in asks for a key first and waits for
the answer, however long it takes. So if the keyring is locked, or two of them
get in each other's way, the app freezes without a window.

Prints "ok" and exits 0 if a key arrives within the time given (20 seconds)."""
import os
import select
import sys
import time

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 20
# Keys belong to an app, so say which one this is (it has to be installed).
APP = sys.argv[2] if len(sys.argv) > 2 else "com.indomitusgroup.Armory"

bus = Gio.bus_get_sync(Gio.BusType.SESSION)
try:
    bus.call_sync("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                  "org.freedesktop.host.portal.Registry", "Register",
                  GLib.Variant("(sa{sv})", (APP, {})), None, Gio.DBusCallFlags.NONE, 20000, None)
except GLib.Error as e:
    print(f"(couldn't say which app this is: {e.message})", file=sys.stderr)
read_end, write_end = os.pipe()
files = Gio.UnixFDList.new()
handle = files.append(write_end)
os.close(write_end)
try:
    bus.call_with_unix_fd_list_sync(
        "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Secret", "RetrieveSecret",
        GLib.Variant("(ha{sv})", (handle, {})), None,
        Gio.DBusCallFlags.NONE, LIMIT * 1000, files, None)
except GLib.Error as e:
    sys.exit(f"the desktop has no keyring for apps: {e.message}")
del files       # closes our copy of the end that's written to

secret, end = b"", time.monotonic() + LIMIT
while True:
    ready, _, _ = select.select([read_end], [], [], max(0, end - time.monotonic()))
    if not ready:
        sys.exit("the keyring didn't answer; an app would freeze here")
    data = os.read(read_end, 4096)
    if not data:
        break
    secret += data
if len(secret) < 16:
    sys.exit("the keyring gave no key")
print("ok")
