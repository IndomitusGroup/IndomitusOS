#!/usr/bin/python3
# What's new in a system update. SPDX-License-Identifier: GPL-3.0-or-later
"""Describes what's in a system image, and what's different in another one.

Every image has a description of itself, /usr/share/indomitusos/contents.json,
and the same in a label (LABEL). So a computer can compare a new image with the
one it runs before downloading it, whichever versions it skipped.

  recipe    a fingerprint of the files the image was made from (build_files
            and system_files), so our own changes show
  packages  {name: [version, source package, newest version of it that Fedora
            marked as a security fix, or ""]}
  notes     what we wrote about our own packages, newest first:
            [{package, version, lines}]

  --describe FOLDER FILE     describe the running system (used in the build).
                             FOLDER is what it was made from. If FILE is there
                             already, that's the image this one was made from
  --pack FILE                the description as text for the label
  --compare OLD NEW          what's new, as text. OLD and NEW are descriptions,
                             packed or not. Exit code 3: nothing at all
"""
import base64
import binascii
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zlib

LABEL = "com.indomitusgroup.contents"
OWN = "indomitusos-"
NOTES_LAST = 120 * 86400        # what's older isn't kept in an image
# Names for the parts that people know, most interesting first. By source
# package, since one usually makes several packages.
KNOWN = [("kernel", "Linux kernel"), ("nvidia-driver", "Nvidia driver"), ("mesa", "Graphics drivers (Mesa)"),
         ("linux-firmware", "Hardware firmware"), ("microcode_ctl", "Processor firmware"),
         ("cinnamon", "Cinnamon desktop"), ("muffin", "Window manager (Muffin)"), ("nemo", "Files (Nemo)"),
         ("cinnamon-control-center", "Cinnamon settings"), ("xed", "Text Editor (Xed)"),
         ("systemd", "System services (systemd)"), ("glibc", "C library (glibc)"), ("openssl", "OpenSSL"),
         ("gnutls", "GnuTLS"), ("openssh", "OpenSSH"), ("sudo", "sudo"), ("polkit", "Permissions (polkit)"),
         ("NetworkManager", "Networking (NetworkManager)"), ("wpa_supplicant", "Wi-Fi (wpa_supplicant)"),
         ("bluez", "Bluetooth (BlueZ)"), ("pipewire", "Sound (PipeWire)"), ("wireplumber", "Sound (WirePlumber)"),
         ("cups", "Printing (CUPS)"), ("firewalld", "Firewall (firewalld)"), ("selinux-policy", "SELinux rules"),
         ("flatpak", "Flatpak"), ("podman", "Podman"), ("distrobox", "Distrobox"), ("bootc", "Update system (bootc)"),
         ("gtk3", "GTK 3"), ("gtk4", "GTK 4"), ("xdg-desktop-portal", "Desktop portals"), ("fwupd", "Firmware updates (fwupd)"),
         ("xorg-x11-server-Xwayland", "Xwayland"), ("lightdm", "Login screen (LightDM)"), ("ffmpeg", "Codecs (FFmpeg)"),
         ("libreoffice", "LibreOffice"), ("clamav", "Virus scanner (ClamAV)"), ("xviewer", "Image Viewer (Xviewer)"),
         ("pix", "Photos (Pix)"), ("clockenstein", "Calendar and alarms (Clockenstein)"), ("superlight", "System monitor (Superlight)"),
         ("unfold", "Archives (Unfold)"), ("sticky", "Notes (Sticky)"), ("fingwit", "Fingerprint settings (Fingwit)"),
         ("webapp-manager", "Web Apps"), ("python3.14", "Python"), ("tzdata", "Time zones")]
OURS = {"indomitusos-armory": "Armory", "indomitusos-boxes": "App boxes", "indomitusos-guardroom": "Guardroom",
        "indomitusos-hardening": "Security settings", "indomitusos-updates": "Updates", "indomitusos-welcome": "Welcome",
        "indomitusos-layouts": "Desktop Layout", "indomitusos-graphics": "Graphics drivers",
        "indomitusos-file-dialogs": "Save and Open dialogs", "indomitusos-backgrounds": "Wallpapers", "indomitusos-logos": "Logos"}
NAMES, ORDER = dict(KNOWN), {source: n for n, (source, _name) in enumerate(KNOWN)}


# --- Versions, by RPM's own rules -------------------------------------------
def _part(a, b):
    """-1, 0 or 1: rpmvercmp"""
    while True:
        a, b = re.sub(r"^[^A-Za-z0-9~^]+", "", a), re.sub(r"^[^A-Za-z0-9~^]+", "", b)
        if a[:1] == "~" or b[:1] == "~":
            if a[:1] != "~":
                return 1
            if b[:1] != "~":
                return -1
            a, b = a[1:], b[1:]
            continue
        if a[:1] == "^" or b[:1] == "^":
            if not a:
                return -1
            if not b:
                return 1
            if a[0] != "^":
                return 1
            if b[0] != "^":
                return -1
            a, b = a[1:], b[1:]
            continue
        if not a or not b:
            return bool(a) - bool(b)
        kind = r"^[0-9]+" if a[0].isdigit() else r"^[A-Za-z]+"
        one, other = re.match(kind, a).group(), re.match(kind, b)
        if not other:
            return 1 if a[0].isdigit() else -1
        other = other.group()
        a, b = a[len(one):], b[len(other):]
        if one[0].isdigit():
            one, other = int(one), int(other)
        if one != other:
            return 1 if one > other else -1


def split(version):
    """2:1.4-3.fc45 -> ("2", "1.4", "3.fc45")"""
    epoch, colon, rest = version.partition(":")
    epoch, rest = (epoch, rest) if colon else ("0", version)
    rest, _dash, release = rest.partition("-")
    return epoch, rest, release


def vercmp(a, b):
    return next((c for c in (_part(x, y) for x, y in zip(split(a), split(b))) if c), 0)


# --- Describing the running system --------------------------------------------
def ask(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", check=True).stdout


def security_fixes():
    """{package: newest version that's installed or older, and fixed a security
    problem}, from Fedora's advisories. Nice to have, not worth failing over."""
    try:
        found = json.loads(ask(["dnf5", "advisory", "list", "--installed", "--security", "--json"]) or "[]")
        fixes = {}
        for advisory in found:
            name, version = re.fullmatch(r"(.+)-((?:\d+:)?[^-:]+-[^-]+)\.[^.]+", advisory["nevra"]).groups()
            version = version.removeprefix("0:")
            if name not in fixes or vercmp(version, fixes[name]) > 0:
                fixes[name] = version
        return fixes
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError, AttributeError) as e:
        said = (getattr(e, "stderr", "") or "").strip()[-300:]
        print(f"::warning::Couldn't find out which updates fix security problems: {type(e).__name__}: {e} {said}")
        return {}


def read_packages(text, fixes):
    packages = {}
    for line in text.splitlines():
        name, version, source = line.split("\t")
        if name == "gpg-pubkey":
            continue
        version = version.removeprefix("(none):").removeprefix("0:")
        source = re.sub(r"-[^-]+-[^-]+\.(no)?src\.rpm$", "", source)
        # Some have a 32-bit version, too.
        if name not in packages or vercmp(version, packages[name][0]) > 0:
            packages[name] = [version, name if source == "(none)" else source, fixes.get(name, "")]
    return dict(sorted(packages.items()))


def read_notes(text):
    notes = []
    for entry in text.split("\x1e"):
        if not entry.strip():
            continue
        package, when, who, lines = entry.lstrip("\n").split("\x1f")
        version = who.rpartition(" - ")[2].strip()
        if time.time() - int(when) > NOTES_LAST:
            continue
        # A line that doesn't start with "- " belongs to the one before.
        joined = re.sub(r"\n(?!- )\s*", " ", lines.strip())
        notes.append({"package": package, "version": version,
                      "lines": [line.removeprefix("- ").strip() for line in joined.split("\n") if line.strip()]})
    return notes


def fingerprint(folder):
    digest = hashlib.sha256()
    for where, folders, files in os.walk(folder):
        folders[:] = sorted(f for f in folders if f != "__pycache__")
        for name in sorted(files):
            path = os.path.join(where, name)
            digest.update(os.path.relpath(path, folder).encode() + b"\0")
            with open(path, "rb") as f:
                digest.update(hashlib.sha256(f.read()).digest())
    return digest.hexdigest()


def installed():
    """The packages of this system, for one without a description."""
    return {"packages": read_packages(ask(["rpm", "-qa", "--qf", "%{NAME}\t%{EPOCH}:%{VERSION}-%{RELEASE}\t%{SOURCERPM}\n"]), {})}


def describe(folder, base):
    """base: the description of the image this one is made from, or {}"""
    fixes = security_fixes() or {n: p[2] for n, p in base.get("packages", {}).items() if p[2]}
    recipe = fingerprint(folder)
    if base:
        recipe = hashlib.sha256(f"{base.get('recipe')} {recipe}".encode()).hexdigest()
    text = ask(["rpm", "-qa", OWN + "*", "--qf",
                "[%{=NAME}\x1f%{CHANGELOGTIME}\x1f%{CHANGELOGNAME}\x1f%{CHANGELOGTEXT}\x1e]"])
    packages = read_packages(ask(["rpm", "-qa", "--qf", "%{NAME}\t%{EPOCH}:%{VERSION}-%{RELEASE}\t%{SOURCERPM}\n"]), fixes)
    return {"recipe": recipe, "packages": packages, "notes": read_notes(text)}


def pack(contents):
    return base64.b64encode(zlib.compress(json.dumps(contents, separators=(",", ":")).encode(), 9)).decode()


def unpack(text):
    """A description, packed or not; {} if that isn't one."""
    try:
        if not text.lstrip().startswith("{"):
            # Nothing we make is anywhere near that big.
            text = zlib.decompressobj().decompress(base64.b64decode(text, validate=True), 8 << 20).decode()
        found = json.loads(text)
        ok = isinstance(found, dict) and isinstance(found["packages"], dict) and all(
            len(p) == 3 and all(isinstance(x, str) for x in p) for p in found["packages"].values())
        return found if ok else {}
    except (ValueError, KeyError, TypeError, AttributeError, zlib.error, binascii.Error):
        return {}


# --- Comparing -------------------------------------------------------------------
def compare(old, new):
    """What's in the image new that isn't in old:
    {"notes": [{name, package, version, lines}],
     "packages": [{name, package, source, old, new, security, known, count}],
     "added": [...], "removed": [...]}, or {} if either isn't known.
    Packages made from the same source count as one, with count of them."""
    if not old.get("packages") or not new.get("packages"):
        return {}
    before, after = old["packages"], new["packages"]
    groups = {}
    for name, (version, source, fix) in after.items():
        if name.startswith(OWN) or name not in before or before[name][0] == version:
            continue
        had = before[name][0]
        groups.setdefault(source, []).append((name, had, version, bool(fix) and vercmp(had, fix) < 0 <= vercmp(version, fix)))
    packages = []
    for source, changed in groups.items():
        name, had, version, _fix = min(changed, key=lambda c: (c[0] != source, len(c[0]), c[0]))
        packages.append({"name": NAMES.get(source, name), "package": name, "source": source, "old": had, "new": version,
                         "security": any(c[3] for c in changed), "count": len(changed), "known": source in NAMES})
        packages[-1]["order"] = ORDER.get(source, len(ORDER))
    packages.sort(key=lambda p: (p.pop("order"), p["name"].casefold()))
    notes, seen = [], set()
    for note in new.get("notes") or []:
        package = note["package"]
        # Of a new package, only the newest: nobody here had the ones before.
        if vercmp(before[package][0], note["version"]) < 0 if package in before else package not in seen:
            notes.append({"name": OURS.get(package, package), **note})
        seen.add(package)
    return {"notes": notes, "packages": packages,
            "added": sorted(n for n in after if n not in before and not n.startswith(OWN)),
            "removed": sorted(n for n in before if n not in after and not n.startswith(OWN))}


def short(version):
    """Without what only matters to packagers: 2:1.4-3.fc45 -> 1.4"""
    return split(version)[1]


def arrow(package):
    old, new = short(package["old"]), short(package["new"])
    return f"{old} → {new}" if old != new else f"{new}, rebuilt or patched"


def summary(changes):
    """One or two lines: "Linux kernel, Files (Nemo) and 12 others. 3 of them fix security problems." """
    packages, text = changes.get("packages") or [], ""
    if packages:
        first = [p["name"] for p in packages if p.get("known")][:3] or [packages[0]["name"]]
        others = len(packages) - len(first)
        rest = "" if not others else " and 1 other" if others == 1 else f" and {others} others"
        text = (", ".join(first) if rest or len(first) == 1 else ", ".join(first[:-1]) + " and " + first[-1]) + rest + "."
        fixes = sum(p["security"] for p in packages)
        if fixes:
            text += (" It fixes a security problem." if len(packages) == 1 else " One of them fixes a security problem."
                     if fixes == 1 else f" {fixes} of them fix security problems.")
    ours = sum(len(n["lines"]) for n in changes.get("notes") or [])
    if ours:
        text = ("Improvements to IndomitusOS itself" + (", plus: " if text else ".")) + text
    return text or ("Small changes to the system." if changes else "")


def report(changes):
    """For people who read the build's summary on GitHub."""
    lines = [summary(changes), ""]
    for note in changes["notes"]:
        lines += [f"**{note['name']} {short(note['version'])}**", *(f"- {line}" for line in note["lines"]), ""]
    if changes["packages"]:
        lines += ["| Package | Version | |", "|---|---|---|"]
        lines += [f"| {p['name']} | {arrow(p)} | {'security' if p['security'] else ''} |" for p in changes["packages"]]
    for title, names in (("New", changes["added"]), ("Gone", changes["removed"])):
        if names:
            lines += ["", f"{title}: {', '.join(names)}"]
    return "\n".join(lines)


def main(args):
    if args[:1] == ["--describe"] and len(args) == 3:
        base = {}
        if os.path.exists(args[2]):
            with open(args[2], encoding="utf-8") as f:
                base = json.load(f)
        text = json.dumps(describe(args[1], base), separators=(",", ":"))
        with open(args[2], "w", encoding="utf-8") as f:
            f.write(text + "\n")
        return 0
    if args[:1] == ["--pack"] and len(args) == 2:
        with open(args[1], encoding="utf-8") as f:
            print(pack(json.load(f)))
        return 0
    if args[:1] == ["--compare"] and len(args) == 3:
        found = []
        for name in args[1:]:
            with open(name, encoding="utf-8") as f:
                found.append(unpack(f.read().strip()))
        changes = compare(*found)
        if not changes:
            print("One of the two images has no description of itself.")
            return 1
        if not any(changes.values()) and found[0].get("recipe") == found[1].get("recipe"):
            print("Nothing is new.")
            return 3
        print(report(changes))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
