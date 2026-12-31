# Guardroom: the checks behind the window and the text report.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Each check only reads, as the person who runs it, without administrator
# rights. What can't be read is reported as such, never as fine. There's no
# score, and nothing here says that a computer is secure: only what was found.

import configparser
import gettext
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time

gettext.textdomain("indomitusos-guardroom")
_ = gettext.gettext
ngettext = gettext.ngettext

ROOT = os.environ.get("INDOMITUSOS_GUARDROOM_ROOT", "")     # for tests
HOME = os.path.expanduser("~")
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or f"{HOME}/.config", "indomitusos", "guardroom.json")
DAY = 86400

# States. LOOK is the only one that asks for attention; CHOSEN is a LOOK that
# someone said is how they want it.
GOOD, LOOK, NOTE, UNKNOWN, CHOSEN = "good", "look", "note", "unknown", "chosen"
WORDS = {GOOD: _("Fine"), LOOK: _("Take a look"), NOTE: _("Good to know"), UNKNOWN: _("Couldn't check"),
         CHOSEN: _("Your choice")}


class Finding:
    """What a check found.

    text: one or two sentences. details: more lines, shown when opened.
    action: (label, command) for a button. For a LOOK, mark tells apart what
    was found, so that a choice only holds until something changes."""

    def __init__(self, state, text, details=(), action=None, mark=""):
        self.state, self.text, self.details = state, text, list(details)
        self.action, self.mark = action, mark or state


# ---------------------------------------------------------------------------
# Reading the system
# ---------------------------------------------------------------------------
def run(*cmd, timeout=20):
    """(exit code, output). The output is always in English."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           errors="replace", env={**os.environ, "LC_ALL": "C.UTF-8"})
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


REPORT = threading.local()      # .seen: what was read already, while a report is made


def once(function):
    """Within one report, look only once: it's quicker, and its parts agree."""
    def look(*args):
        seen = getattr(REPORT, "seen", None)
        if seen is None:
            return function(*args)
        key = (function.__name__, *args)
        if key not in seen:
            seen[key] = function(*args)
        return seen[key]
    return look


def read(path, binary=False, most=-1):
    """A file's contents, or None if it can't be read. most: only the start"""
    try:
        with open(ROOT + path, "rb" if binary else "r", **({} if binary else {"errors": "replace"})) as f:
            return f.read(most)
    except OSError:
        return None


def files(pattern):
    return sorted(path[len(ROOT):] for path in glob.glob(ROOT + pattern))


def read_json(path):
    try:
        found = json.loads(read(path) or "")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def unit_on(*units):
    """Whether any of these services runs or starts by itself. None: can't tell.
    For what opens this computer to others, where either is worth knowing."""
    code, out = run("systemctl", "show", "--property=ActiveState,UnitFileState", *units)
    if code != 0 or "ActiveState=" not in out:
        return None
    return bool(re.search(r"^(ActiveState=(active|activating|reloading)|UnitFileState=enabled(-runtime)?)$", out, re.M))


def service(unit):
    """(whether it runs now, whether it starts by itself), or None: can't tell.
    To say that something protects this computer, it has to be running: a
    service that's set to start can have failed."""
    code, out = run("systemctl", "show", "--property=ActiveState,UnitFileState", unit)
    if code != 0 or "ActiveState=" not in out:
        return None
    return (bool(re.search(r"^ActiveState=(active|activating|reloading)$", out, re.M)),
            bool(re.search(r"^UnitFileState=enabled(-runtime)?$", out, re.M)))


def ago(seconds):
    days = int(seconds // DAY)
    if days < 1:
        return _("today") if seconds < DAY / 2 else _("less than a day ago")
    return ngettext("{} day ago", "{} days ago", days).format(days)


def listed(names):
    names = list(names)
    return ", ".join(names[:-1]) + _(" and ") + names[-1] if len(names) > 1 else "".join(names)


WELCOME = ["indomitusos-welcome", "--page", "first-steps"]
# Its Updates page has the system and the apps
OPEN_ARMORY = (_("Open Armory"), ["indomitusos-armory", "--updates"])


# ---------------------------------------------------------------------------
# Updates
# ---------------------------------------------------------------------------
def system_updates():
    status = read_json("/run/indomitusos/updates.json")
    checked = status.get("checked") or 0
    waiting = status.get("system") in ("available", "staged")
    if status.get("system") == "unblocking":
        return Finding(NOTE, _("Restart to get system updates again."), action=(_("Restart…"), ["cinnamon-session-quit", "--reboot"]))
    if status.get("system") == "blocked":
        added = booted()
        added = sorted({p for kind in ("requested-packages", "requested-local-packages") for p in added.get(kind) or []})
        return Finding(LOOK, _("System updates are blocked, so security fixes don't arrive. The reason is that the system "
                               "itself was changed, with \"rpm-ostree install\" for example."),
                       ([_("Added: {}").format(", ".join(added))] if added else [])
                       + [_("To undo it, run this in the terminal, then restart: {}").format("sudo rpm-ostree reset"),
                          _("Your files stay. Get what you need from Armory or an app box instead."),
                          _("To keep it like this, see {}.").format("/etc/rpm-ostreed.conf")],
                       mark="blocked:" + ",".join(added))
    if status.get("system") == "error":
        return Finding(UNKNOWN, _("Looking for updates hasn't worked since this computer started. It's tried again every hour."))
    if not checked and not waiting:
        return Finding(UNKNOWN, _("IndomitusOS hasn't looked for updates yet since it started. Look again in a few minutes."))
    when = _("Last checked {}.").format(ago(max(time.time() - checked, 0))) if checked else ""
    state, urgent = status.get("system"), [n.get("why", "") for n in status.get("urgent") or []]
    if urgent and waiting:
        if state == "staged" and status.get("urgent_fix") == "unsure":
            return Finding(LOOK, _("There's an important security update. Another update is downloaded, but whether it has "
                                   "this fix couldn't be found out. Restart, and look here again."), urgent,
                           (_("Restart…"), ["cinnamon-session-quit", "--reboot"]))
        if state == "staged":
            return Finding(LOOK, _("An important security update is downloaded. Restart to use it."), urgent,
                           (_("Restart…"), ["cinnamon-session-quit", "--reboot"]))
        return Finding(LOOK, _("There's an important security update."), urgent, OPEN_ARMORY)
    if state == "staged":
        return Finding(NOTE, _("An update is downloaded. It's used the next time you restart."), [when] if when else [])
    if state == "available":
        return Finding(NOTE, _("There's an update. No hurry."), [when] if when else [], OPEN_ARMORY)
    if time.time() - checked > 7 * DAY:
        return Finding(LOOK, _("IndomitusOS hasn't been able to look for updates for a while. {}").format(when),
                       action=OPEN_ARMORY)
    made = booted().get("timestamp") or 0
    if made and time.time() - made > 45 * DAY:
        return Finding(LOOK, _("There's no newer version, but this one was made {}. Updates normally come out far more "
                               "often, so something may be wrong with them.").format(ago(time.time() - made)), [when])
    return Finding(GOOD, _("IndomitusOS is up to date. {}").format(when),
                   [_("This version was made {}.").format(ago(max(time.time() - made, 0)))] if made else [])


@once
def booted():
    """What rpm-ostree says about the running system, or {}."""
    code, out = run("rpm-ostree", "status", "--json", "--booted")
    try:
        found = json.loads(out)["deployments"][0] if code == 0 else {}
    except (ValueError, KeyError, IndexError, TypeError):
        found = {}
    return found if isinstance(found, dict) else {}


OUR_KEY = "/etc/pki/containers/indomitusos.pub"


def update_signature():
    """Whether system updates are refused without Indomitus Group's signature.

    That's up to policy.json alone. An installed system also has a mode of its
    own (ostree-image-signed or ostree-unverified-...), but bootc uses the
    policy in both; the first only adds that it wants the policy's default to
    be a refusal."""
    # Where updates come from can already be another place than what's running.
    ref = read_json("/run/indomitusos/updates.json").get("image") or booted().get("container-image-reference") or ""
    image = re.sub(r"^.*docker://|^ostree-[a-z-]*registry:", "", ref).split("@")[0]
    policy = read_json("/etc/containers/policy.json")
    if not image or not policy:
        return Finding(UNKNOWN, _("Couldn't find out where this system's updates come from."))
    scopes = policy.get("transports", {}).get("docker", {})
    name = re.sub(r":[^/:]*$", "", image)
    # The most exact entry counts, as it does for the updater itself.
    rules = next((scopes[s] for s in sorted(scopes, key=len, reverse=True)
                  if s and (name == s or image == s or name.startswith(s.rstrip("/") + "/"))),
                 scopes.get("", policy.get("default", [])))
    where = _("The rules are in {}.").format("/etc/containers/policy.json")
    kinds = {r.get("type") for r in rules}      # an update has to satisfy all of them
    if "reject" in kinds:
        return Finding(LOOK, _("This computer refuses every system update, so security fixes don't arrive."), [image, where],
                       mark="refused:" + image)
    signed = [r for r in rules if r.get("type") in ("sigstoreSigned", "signedBy")]
    if any(r.get("type") == "sigstoreSigned" and r.get("keyPath") == OUR_KEY for r in signed):
        # The one that came with the system, which is kept next to /etc
        ours, now = read("/usr" + OUR_KEY), read(OUR_KEY)
        if now is None:
            return Finding(UNKNOWN, _("Updates need a signature, but the key it's checked with couldn't be read."), [image, OUR_KEY])
        if ours is None:
            return Finding(UNKNOWN, _("Updates need a signature. Whether it's Indomitus Group's couldn't be confirmed, because "
                                      "the key that came with the system couldn't be read."), [image, OUR_KEY, "/usr" + OUR_KEY])
        if ours.split() != now.split():
            return Finding(LOOK, _("The key that updates are checked with isn't the one that came with IndomitusOS."),
                           [image, OUR_KEY], mark="key:" + now)
        return Finding(GOOD, _("Updates are only accepted if they carry Indomitus Group's signature."), [image])
    if signed:
        return Finding(LOOK, _("Updates need a signature, but not Indomitus Group's."),
                       [image, *(r.get("keyPath") or _("The key is in the rules.") for r in signed), where], mark="other:" + image)
    return Finding(LOOK, _("Updates for this system aren't checked for a signature, so nothing would notice a forged one."),
                   [image, where], mark=image)


def app_updates():
    status = read_json("/run/indomitusos/updates.json")
    flatpaks, looked = status.get("flatpak_updates"), status.get("flatpak_checked") or 0
    data = os.environ.get("XDG_DATA_HOME") or f"{HOME}/.local/share"
    boxes = read_json(f"{data}/indomitusos-boxes/updates.json")
    waiting = sum(boxes.get("counts", {}).values())
    details = []
    if flatpaks:
        details.append(ngettext("{} update for Flatpak apps and what they run on",
                                "{} updates for Flatpak apps and what they run on", flatpaks).format(flatpaks))
    if waiting:
        details.append(ngettext("{} update in app boxes", "{} updates in app boxes", waiting).format(waiting))
    if flatpaks is not None and time.time() - looked > 2 * DAY:
        details.append(_("The Flatpak apps were last looked at {}.").format(ago(time.time() - looked)))
    if boxes.get("unsure"):
        details.append(_("App boxes couldn't be looked at the last time. What's shown for them is from before."))
    if files(f"{data}/flatpak/app/*"):
        details.append(_("Flatpak apps installed only for you aren't counted here. Armory shows their updates."))
    failed = [name for name, times in boxes.get("failed", {}).items() if times >= 3]
    if failed:
        return Finding(LOOK, _("App boxes couldn't be checked for updates several times in a row: {}. They may be "
                               "missing security fixes.").format(listed(failed)), details, OPEN_ARMORY, mark=",".join(failed))
    if flatpaks or waiting:
        return Finding(NOTE, _("There are updates for your apps."), details, OPEN_ARMORY)
    if flatpaks is None:
        return Finding(UNKNOWN, _("Couldn't look for updates of your Flatpak apps. It's tried again every hour.")
                       if status.get("checked") else _("IndomitusOS hasn't looked for app updates yet since it started."), details)
    if time.time() - looked > 2 * DAY:
        return Finding(UNKNOWN, _("IndomitusOS hasn't been able to look for app updates for a while."), details, OPEN_ARMORY)
    if boxes.get("unsure"):
        return Finding(UNKNOWN, _("Your Flatpak apps are up to date. App boxes couldn't be looked at."), details, OPEN_ARMORY)
    return Finding(GOOD, _("Your apps are up to date."), details)


# ---------------------------------------------------------------------------
# Network and remote access
# ---------------------------------------------------------------------------
FIREWALL_PAGE = ["indomitusos-guardroom", "--firewall"]     # the window goes there itself
FIREWALL = (_("Open Firewall"), FIREWALL_PAGE)
HOME_ZONE = "home"
# Networks that virtual machines, containers and hotspots make inside this computer
INSIDE = ("docker", "docker-forwarding", "libvirt", "libvirt-routed", "nm-shared", "netavark_zone")
# Only lets the network give this computer an address
HARMLESS = {"dhcpv6-client"}


@once
def firewall_status():
    """What firewalld says: {"on": True, "default": zone, "zones": {name: {...}}},
    or None if that can't be found out. When it's off: {"on": False, "back": when
    it comes on by itself (or None), "at start": whether a restart turns it on}."""
    code, out = run("firewall-cmd", "--list-all-zones")
    if code != 0:
        code, out = run("systemctl", "show", "--property=ActiveState,UnitFileState", "firewalld.service")
        if code != 0 or not re.search(r"^ActiveState=(inactive|failed)$", out, re.M):
            return None
        _code, timers = run("systemctl", "list-units", "--plain", "--no-legend", "indomitusos-firewall-on@*.timer")
        back = [int(t) for t in re.findall(r"^indomitusos-firewall-on@(\d+)\.timer\s+loaded\s+active\s", timers, re.M)]
        return {"on": False, "back": min((t for t in back if t > time.time()), default=None),
                "at start": "UnitFileState=enabled" in out}
    zones, zone, last = {}, None, ""
    for line in out.splitlines():
        if line and not line[0].isspace():
            name, _space, about = line.partition(" ")
            zone = zones[name] = {"active": "active" in about, "rich rules": []}
        elif zone is not None and line.startswith("  ") and ":" in line:
            last, _colon, value = line.strip().partition(":")
            if last != "rich rules":
                zone[last] = value.split()
        elif zone is not None and line.strip() and last == "rich rules":
            zone[last].append(line.strip())
    code, default = run("firewall-cmd", "--get-default-zone")
    if code != 0 or default.strip() not in zones:
        return None
    return {"on": True, "default": default.strip(), "zones": zones}


def clock(when):
    """The time, the way the panel's clock shows it"""
    _code, out = run("gsettings", "get", "org.cinnamon.desktop.interface", "clock-use-24h")
    return time.strftime("%-I:%M %p" if out.strip() == "false" else "%H:%M", time.localtime(when))


def comes_back(status):
    """When a firewall that's off comes on again"""
    if status["back"]:
        return _("It comes back on by itself at {}, or when the computer restarts.").format(clock(status["back"]))
    if status["at start"]:
        return _("It comes back on when the computer restarts.")
    return _("It stays off until you turn it on.")


def in_use(status):
    """{name: zone} of those that real networks use or can be marked as"""
    return {name: zone for name, zone in status["zones"].items()
            if name not in INSIDE and (zone["active"] or name in (status["default"], HOME_ZONE))}


def openings(status):
    """{service or port: "everywhere", "home" or the names of other zones}"""
    found = {}
    for name, zone in in_use(status).items():
        for what in {*zone.get("services", []), *zone.get("ports", [])} - HARMLESS:
            found.setdefault(what, set()).add(name)
    return {what: "everywhere" if status["default"] in zones else "home" if HOME_ZONE in zones else ", ".join(sorted(zones))
            for what, zones in found.items()}


SERVICES = {        # firewalld's name: (title, what opening it is for)
    "syncthing": (_("Syncthing"), _("Your other devices can connect to this one directly, which makes syncing faster.")),
    "warpinator": (_("Warpinator"), _("Computers on your network can send you files.")),
    "localsend": (_("LocalSend"), _("Phones and computers on your network can send you files.")),
    "kdeconnect": (_("KDE Connect"), _("Your phone can connect to this computer.")),
    "mdns": (_("Finding printers and other devices"), _("Printers, speakers and computers on the network can be found by name.")),
    "samba": (_("Shared folders"), _("Windows and other computers can open folders you share.")),
    "steam-streaming": (_("Steam Remote Play"), _("Play this computer's games on another device.")),
    "ssh": (_("Remote login (SSH)"), _("Sign in from another computer. Remote login also has to be turned on.")),
}


def called(what):
    """syncthing -> Syncthing, 8080/tcp -> port 8080 (TCP)"""
    if what in SERVICES:
        return SERVICES[what][0]
    port, _slash, protocol = what.partition("/")
    return _("port {} ({})").format(port, protocol.upper()) if protocol else what


@once
def service_ports(name, seen=()):
    """[(first, last, protocol)] of one of firewalld's services, or None if that
    can't be found out. Asks firewalld, which also knows changed ones."""
    code, out = run("firewall-cmd", f"--info-service={name}")
    if code == 0 and out.strip():
        about = dict(line.strip().split(":", 1) for line in out.splitlines()[1:] if ":" in line)
        if about.get("protocols", "").strip() or about.get("source-ports", "").strip():
            return None
        found = []
        for port in about.get("ports", "").split():
            ports, _slash, protocol = port.partition("/")
            first, _dash, last = ports.partition("-")
            found.append((int(first), int(last or first), protocol))
        for other in about.get("includes", "").split():
            if other not in seen:
                more = service_ports(other, (*seen, name))
                if more is None:
                    return None
                found += more
        return found
    text = read(f"/usr/lib/firewalld/services/{name}.xml")
    if text is None:
        return None
    found = []
    for tag in re.findall(r"<port\s[^>]*>", text):
        port, protocol = re.search(r'port="([\d-]+)"', tag), re.search(r'protocol="(\w+)"', tag)
        if port and protocol:
            first, _dash, last = port[1].partition("-")
            found.append((int(first), int(last or first), protocol[1]))
    for other in re.findall(r'<include\s+service="([^"]+)"', text):
        if other not in seen:
            found += service_ports(other, (*seen, name)) or []
    return found


def unclear(status):
    """What's set in the firewall that Guardroom can't work out the effect of"""
    return [f"{name}: {rule}" for name, zone in in_use(status).items() for rule in (
        *(r for r in zone["rich rules"] if re.search(r"\baccept\b|\bforward-port\b", r)),
        *(f"{kind} {what}" for kind in ("forward-ports", "protocols", "source-ports") for what in zone.get(kind, [])))] + [
        _("The service {}, which firewalld doesn't describe").format(what) for what in openings(status)
        if "/" not in what and service_ports(what) is None]


def reach(status, protocol, port):
    """Where the firewall lets others reach a port: "" (nowhere), "home" or "everywhere"."""
    answer = ""
    for what, where in openings(status).items():
        ports, _slash, kind = what.partition("/")
        first, _dash, last = ports.partition("-")
        ranges = [(int(first), int(last or first), kind)] if kind else service_ports(what) or []
        if any(a <= port <= b and kind == protocol for a, b, kind in ranges):
            answer = "everywhere" if "everywhere" in (answer, where) else where
    return answer


def lets_all_in(status):
    """Zones that real networks use and that block nothing."""
    return [name for name, zone in status["zones"].items() if name not in INSIDE and zone.get("target") == ["ACCEPT"]
            and (zone.get("interfaces") or name == status["default"])]


def firewall():
    status = firewall_status()
    if status is None:
        return Finding(UNKNOWN, _("Couldn't find out whether the firewall is on."), action=FIREWALL)
    if not status["on"]:
        return Finding(LOOK, _("The firewall is off, so other devices on your network can reach programs that are "
                               "listening.") + " " + comes_back(status), action=FIREWALL,
                       mark="for now" if status["back"] or status["at start"] else "off")
    if lets_all_in(status):
        return Finding(LOOK, _("The firewall is on, but lets everything in on some networks."),
                       [_("Zone: {}").format(name) for name in lets_all_in(status)], FIREWALL, mark="accept")
    opened = openings(status)
    everywhere = sorted((called(w) for w, where in opened.items() if where == "everywhere"), key=str.casefold)
    trusted = sorted((called(w) for w, where in opened.items() if where == "home"), key=str.casefold)
    some = sorted((called(w) for w, where in opened.items() if where not in ("everywhere", "home")), key=str.casefold)
    details = []
    if everywhere:
        details.append(_("Open on every network: {}").format(listed(everywhere)))
    if trusted:
        details.append(_("Open on trusted networks: {}").format(listed(trusted)))
    if some:
        details.append(_("Open on some networks: {}").format(listed(some)))
    rules = sum(len(z["rich rules"]) + len(z.get("forward-ports", [])) for z in in_use(status).values())
    if rules:
        details.append(ngettext("There's also {} detailed rule, set with firewall-cmd.",
                                "There are also {} detailed rules, set with firewall-cmd.", rules).format(rules))
    if details:
        return Finding(NOTE, _("On. It blocks incoming connections, except for what's been opened."), details, FIREWALL)
    return Finding(GOOD, _("On. It blocks all incoming connections. Nothing has been opened."), action=FIREWALL)


PORTS = {22: "SSH", 53: "DNS", 80: _("web server"), 137: _("Windows file sharing"), 138: _("Windows file sharing"),
         139: _("Windows file sharing"), 445: _("Windows file sharing"), 443: _("web server"), 546: _("network setup"),
         68: _("network setup"), 323: _("clock"), 631: _("printing"), 1716: "KDE Connect", 3389: _("remote desktop"),
         5353: _("finding printers and other devices"), 5355: _("finding computers by name"),
         8384: "Syncthing", 21027: "Syncthing", 22000: "Syncthing", 42000: "Warpinator", 42001: "Warpinator"}


@once
def listening():
    """[(protocol, port, program)] that other devices could reach, or None."""
    code, out = run("ss", "-H", "-t", "-u", "-l", "-n", "-p")
    if code != 0:
        return None
    found = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        address, _colon, port = parts[4].rpartition(":")
        address = address.strip("[]").partition("%")[0]
        if address.startswith(("127.", "::ffff:127.")) or address == "::1" or not port.isdigit():
            continue
        program = re.search(r'\(\("([^"]+)"', line)
        found.add((parts[0], int(port), program[1] if program else ""))
    return sorted(found, key=lambda f: (f[1], f[0]))


def open_ports():
    found = listening()
    if found is None:
        return Finding(UNKNOWN, _("Couldn't look for programs that are listening."))
    if not found:
        return Finding(GOOD, _("No programs are listening for connections from other devices."))
    details, seen, reachable = [], set(), set()
    status = firewall_status()
    for protocol, port, program in found:
        what = program or PORTS.get(port) or _("a system program or another person's")
        where = reach(status, protocol, port) if status and status["on"] else ""
        if where:
            reachable.add(port)
            what += " – " + (_("open on every network") if where == "everywhere" else _("open on trusted networks")
                             if where == "home" else _("open on some networks"))
        if (port, what) not in seen:
            seen.add((port, what))
            details.append(_("Port {} ({}): {}").format(port, protocol.upper(), what))
    count = len({port for _p, port, _n in found})
    text = ngettext("Programs are listening on {} port.", "Programs are listening on {} ports.", count).format(count)
    if status and status["on"] and not lets_all_in(status) and unclear(status):
        return Finding(UNKNOWN, text + " " + _("The firewall has detailed rules, so Guardroom can't tell which of them other "
                                               "devices can reach."), [*details, "", *unclear(status)], FIREWALL)
    if status and status["on"] and not lets_all_in(status):
        return Finding(NOTE, text + " " + (
            ngettext("Other devices can reach {} of them, because it's been opened in the firewall.",
                     "Other devices can reach {} of them, because they've been opened in the firewall.",
                     len(reachable)).format(len(reachable)) if reachable else
            _("The firewall keeps other devices away from them.")), details)
    return Finding(LOOK, text + " " + (_("The firewall doesn't protect them, so other devices can reach them.") if status else
                                       _("Couldn't find out whether the firewall protects them.")), details, FIREWALL,
                   mark=",".join(map(str, sorted({port for _p, port, _n in found}))))


def remote_login():
    on = unit_on("sshd.service", "sshd.socket")
    if on is None:
        return Finding(UNKNOWN, _("Couldn't find out whether remote login (SSH) is on."))
    status = firewall_status()
    # Which port it uses is only written where administrators can read it, and
    # whose ports are open isn't said for the system's own programs. So it's
    # safe if the firewall closes every port that could be SSH's.
    ports = sorted({port for protocol, port, program in listening() or []
                    if protocol == "tcp" and program in ("", "sshd", "systemd")})
    if on and status and status["on"] and not lets_all_in(status) and not unclear(status) and ports:
        open_ones = [port for port in ports if reach(status, "tcp", port)]
        if not open_ones:
            return Finding(NOTE, _("On, but the firewall doesn't let anyone reach it."), action=FIREWALL)
        if 22 in ports and 22 not in open_ones:
            return Finding(UNKNOWN, _("On. The firewall closes its usual port, but it may be using another one that's open: {}."
                                      ).format(listed(map(str, open_ones))), action=FIREWALL)
    if on:
        return Finding(LOOK, _("On. Someone who can reach this computer and knows a password can sign in from elsewhere."),
                       [_("Turning it off ends any connections that are open.")],
                       (_("Turn off"), ["pkexec", "systemctl", "disable", "--now", "sshd.service", "sshd.socket"]))
    return Finding(GOOD, _("Off. Nobody can sign in from another computer with SSH."))


SHARING = {"anydesk": "AnyDesk", "rustdesk": "RustDesk", "teamviewerd": "TeamViewer", "xrdp": "xrdp", "Xvnc": "VNC",
           "x0vncserver": "VNC", "x11vnc": "x11vnc", "wayvnc": "WayVNC", "krfb": "Krfb", "sunshine": "Sunshine",
           "gnome-remote-de": _("GNOME remote desktop"), "nxserver.bin": "NoMachine", "remoting_host": _("Chrome Remote Desktop"),
           "chrome-remote-d": _("Chrome Remote Desktop")}


def screen_sharing():
    code, out = run("ps", "-e", "-o", "comm=")
    ports = listening()
    if code != 0 and ports is None:
        return Finding(UNKNOWN, _("Couldn't look for remote desktop programs."))
    found = {SHARING[name.strip()] for name in out.splitlines() if name.strip() in SHARING}
    found |= {_("something on port {}").format(p) for _t, p, _n in ports or [] if p == 3389 or 5900 <= p <= 5910} \
        if not found else set()
    if found:
        return Finding(LOOK, _("Running: {}. Programs like this can let someone see and control your screen from "
                               "elsewhere.").format(listed(sorted(found))), mark=",".join(sorted(found)))
    return Finding(GOOD, _("None of the usual remote desktop programs is running."))


def signed_in():
    code, out = run("loginctl", "list-sessions", "--no-legend")
    if code != 0:
        return Finding(UNKNOWN, _("Couldn't find out who's signed in."))
    remote, local = [], set()
    for line in out.splitlines():
        if not line.split():
            continue
        code, shown = run("loginctl", "show-session", line.split()[0], "-p", "Name", "-p", "Remote", "-p", "RemoteHost",
                          "-p", "Class")
        about = dict(p.split("=", 1) for p in shown.splitlines() if "=" in p)
        if not about.get("Class", "").startswith("user"):
            continue    # the login screen, background services
        if about.get("Remote") == "yes":
            remote.append(_("{} from {}").format(about.get("Name"), about.get("RemoteHost") or _("another computer")))
        else:
            local.add(about.get("Name", "?"))
    if remote:
        return Finding(LOOK, _("Signed in from elsewhere right now: {}.").format(listed(remote)), mark=",".join(sorted(remote)))
    if len(local) > 1:
        return Finding(NOTE, _("{} are signed in on this computer.").format(listed(sorted(local))))
    if not local:
        return Finding(UNKNOWN, _("Couldn't find out who's signed in."))
    return Finding(GOOD, _("Only you, on this computer."))


# ---------------------------------------------------------------------------
# Starting up and signing in
# ---------------------------------------------------------------------------
def secure_boot():
    if not os.path.isdir(ROOT + "/sys/firmware/efi"):
        return Finding(NOTE, _("Not available. This computer started in the older BIOS way, which doesn't have it."))
    for path in files("/sys/firmware/efi/efivars/SecureBoot-*"):
        data = read(path, binary=True)
        if data:
            if data[-1] == 1:
                return Finding(GOOD, _("On. This computer only starts signed systems."))
            return Finding(LOOK, _("Off, so a changed system could be started without anyone noticing."),
                           [_("Turn it on in your computer's own settings (UEFI). They open with a key that's shown when "
                              "it starts, often F2, F12 or Delete. IndomitusOS works with it on.")])
    # Other settings are there, but not this one: some computers, and many
    # virtual machines, start the newer way without having Secure Boot.
    if files("/sys/firmware/efi/efivars/Boot*") and not files("/sys/firmware/efi/efivars/SecureBoot-*"):
        return Finding(NOTE, _("Not available. This computer doesn't offer it."))
    return Finding(UNKNOWN, _("Couldn't find out whether Secure Boot is on."))


def disk_encryption():
    source = ""
    for place in ("/sysroot", "/var", "/"):
        code, out = run("findmnt", "--noheadings", "--output", "SOURCE", "--first-only", place)
        source = out.strip().split("[")[0]
        if code == 0 and source.startswith("/dev/"):
            break
    else:
        return Finding(UNKNOWN, _("Couldn't find out whether your disk is encrypted."))
    code, out = run("lsblk", "--inverse", "--noheadings", "--list", "--output", "TYPE", source)
    kinds = out.split()
    if code != 0 or not kinds:
        return Finding(UNKNOWN, _("Couldn't find out whether your disk is encrypted."))
    if "crypt" in kinds:
        return Finding(GOOD, _("On. Without the passphrase, a lost or stolen disk can't be read."))
    return Finding(LOOK, _("Off. Someone who has this computer, or its disk, can read your files without your password."),
                   [_("It can only be turned on while installing IndomitusOS: choose “Encrypt my data” there. Keep "
                      "a copy of your files somewhere else first.")])


def auto_login():
    who, seen = "", False
    # Later files win, as they do for the login screen itself.
    for path in [*files("/usr/share/lightdm/lightdm.conf.d/*.conf"), *files("/etc/lightdm/lightdm.conf.d/*.conf"),
                 "/etc/lightdm/lightdm.conf"]:
        text = read(path)
        if text is None:
            if os.path.exists(ROOT + path):
                return Finding(UNKNOWN, _("The login screen's settings couldn't be read."))
            continue
        seen = True
        for found in re.finditer(r"^\s*autologin-user\s*=[ \t]*(.*)$", text, re.M):
            who = found[1].strip()
    if who:
        return Finding(LOOK, _("{} is signed in when the computer starts, without a password.").format(who),
                       action=(_("Open login settings"), ["lightdm-settings"]), mark=who)
    if not seen:
        return Finding(UNKNOWN, _("Couldn't find the login screen's settings."))
    return Finding(GOOD, _("The computer asks for a password when it starts."))


def screen_lock():
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        source = Gio.SettingsSchemaSource.get_default()
        if not source.lookup("org.cinnamon.desktop.screensaver", True):
            raise LookupError
        lock = Gio.Settings.new("org.cinnamon.desktop.screensaver").get_boolean("lock-enabled")
        idle = Gio.Settings.new("org.cinnamon.desktop.session").get_uint("idle-delay") \
            if source.lookup("org.cinnamon.desktop.session", True) else None
    except (ImportError, ValueError, LookupError, AttributeError):
        return Finding(UNKNOWN, _("Couldn't read the screen lock's settings."))
    return screen_lock_finding(lock, idle)


def screen_lock_finding(lock, idle):
    action = (_("Open settings"), ["cinnamon-settings", "screensaver"])
    if not lock:
        return Finding(LOOK, _("The screen doesn't lock when you're away."), action=action, mark="off")
    if idle == 0:
        return Finding(LOOK, _("The screen doesn't lock by itself. It only does when you lock it."), action=action, mark="never")
    if idle and idle > 1800:
        return Finding(NOTE, _("The screen locks by itself after {} minutes.").format(idle // 60), action=action)
    return Finding(GOOD, _("The screen locks by itself after {} minutes.").format(max(idle // 60, 1)) if idle
                   else _("The screen locks when you're away."))


def administrators():
    code, out = run("getent", "group", "wheel")
    if code != 0:
        return Finding(UNKNOWN, _("Couldn't find out who can change the system."))
    names = sorted(filter(None, out.strip().split(":")[-1].split(",")))
    if len(names) > 1:
        return Finding(NOTE, _("{} can change the system with their password.").format(listed(names)),
                       action=(_("Open Users"), ["cinnamon-settings-users"]))
    if not names:
        return Finding(NOTE, _("Nobody is an administrator except root."))
    return Finding(GOOD, _("Only {} can change the system, with a password.").format(names[0]))


# ---------------------------------------------------------------------------
# Protection
# ---------------------------------------------------------------------------
def selinux():
    value = read("/sys/fs/selinux/enforce")
    if value is None:
        if os.path.isdir(ROOT + "/sys/fs/selinux"):
            return Finding(UNKNOWN, _("Couldn't find out whether SELinux is on."))
        return Finding(LOOK, _("SELinux is off. It limits what a program can do after someone breaks into it."), mark="off")
    if value.strip() == "1":
        return Finding(GOOD, _("SELinux is on. It limits what a program can do after someone breaks into it."))
    return Finding(LOOK, _("SELinux only takes notes. It doesn't stop anything."),
                   [_("Restarting turns it on again, unless it was switched off in {}.").format("/etc/selinux/config")],
                   mark="permissive")


def hardening():
    strict = (read("/etc/indomitusos/security-level") or "standard").strip() == "strict"
    rules = read("/usr/lib/sysctl.d/60-indomitusos-hardening.conf")
    more = read("/etc/sysctl.d/70-indomitusos-strict.conf") if strict else ""
    if rules is None:
        return Finding(UNKNOWN, _("IndomitusOS's list of protective settings is missing."))
    changed, compared, settings = [], 0, {}
    for line in [*rules.splitlines(), *(more or "").splitlines()]:
        found = re.fullmatch(r"\s*-?([a-z][\w./-]*)\s*=\s*(.*?)\s*", line)
        # vm.* is in there for games, not for protection.
        if found and "*" not in found[1] and not found[1].startswith("vm."):
            settings[found[1]] = found      # strict's own come later, and win
    for found in settings.values():
        now = read("/proc/sys/" + found[1].replace(".", "/"))
        if now is None:
            continue
        compared += 1
        now, wanted = now.split(), found[2].split()
        if now == wanted:
            continue
        # A higher number is stricter for these, and what strict sets.
        if found[1] in ("kernel.yama.ptrace_scope", "kernel.kptr_restrict", "kernel.unprivileged_bpf_disabled",
                        "kernel.perf_event_paranoid") and now[0].isdigit() and int(now[0]) > int(wanted[0]):
            continue
        changed.append(_("{}: {} instead of {}").format(found[1], " ".join(now), " ".join(wanted)))
    if not compared:
        return Finding(UNKNOWN, _("IndomitusOS's protective settings couldn't be compared."))
    if changed:
        return Finding(LOOK, _("Some of IndomitusOS's protective settings have been changed."), changed, mark="|".join(changed))
    if strict:
        return strict_level(more, compared)
    return Finding(GOOD, _("Standard. All {} settings that could be checked are in use.").format(compared),
                   [_("Strict adds more, at some cost in convenience. It's in Welcome.")])


def strict_level(rules, compared):
    """The parts of strict that aren't among the settings compared already"""
    missing, waiting, notes = [], [], []
    if rules is None:
        missing.append(_("Its list of settings is missing."))
    options = re.sub(r"(?m)^ *#.*$", "", read("/usr/share/indomitusos/strict-kernel-options") or "").split()
    line = read("/proc/cmdline")
    if not options or line is None:
        missing.append(_("Its kernel options couldn't be checked."))
    else:
        waiting = [option for option in options if option not in line.split()]
    blocked = set(re.findall(r"(?m)^\s*install\s+(firewire[-_]\w+)\s+/(?:usr/)?bin/false\s*$",
                             read("/etc/modprobe.d/70-indomitusos-strict.conf") or ""))
    if not {"core", "ohci", "sbp2"} <= {name[9:] for name in blocked}:
        missing.append(_("FireWire isn't blocked."))
    elif re.search(r"(?m)^firewire_", read("/proc/modules") or ""):
        waiting.append(_("the block on FireWire, which is in use now"))
    usb, unsure = usb_protection()
    if usb:
        (notes if unsure else missing).append(usb)
    if missing:
        return Finding(LOOK, _("Strict was turned on, but not all of it is in use. Turning it on again in Welcome may help."),
                       missing + ([_("Not in use: {}").format(", ".join(waiting))] if waiting else []),
                       (_("Open Welcome"), WELCOME), mark="|".join(missing))
    if waiting:
        return Finding(NOTE, _("Strict. Some of it is used after the next restart."), [", ".join(waiting), *notes])
    if notes:
        return Finding(NOTE, _("Strict. {} settings and {} kernel options are in use.").format(compared, len(options)), notes)
    return Finding(GOOD, _("Strict. {} settings, {} kernel options and the block on new USB devices are in use.").format(
        compared, len(options)))


def usb_protection():
    """(what's wrong with the block on new USB devices, whether that's only that
    it can't be told), or ("", False)"""
    state = service("usbguard.service")
    if state is None:
        return _("Couldn't find out whether new USB devices are blocked."), False
    if not state[0]:
        return _("New USB devices aren't blocked: USBGuard isn't running."), False
    if not state[1]:
        return _("New USB devices are only blocked until the next restart: USBGuard isn't set to start."), False
    # An administrator's own rules can say anything, so ask what happens to a
    # device that no rule is about.
    rules = {}
    for name in ("InsertedDevicePolicy", "ImplicitPolicyTarget"):
        code, out = run("usbguard", "get-parameter", name, timeout=5)
        rules[name] = out.strip() if code == 0 else ""
    inserted, other = rules.values()
    if inserted in ("block", "reject") or inserted == "apply-policy" and other in ("block", "reject"):
        return "", False
    if inserted == "apply-policy" and other == "allow":
        return _("New USB devices aren't blocked: USBGuard is running, but its rules allow them."), False
    return _("USBGuard is running, but whether its rules block new USB devices couldn't be checked."), True


def virus_signatures():
    newest = 0
    # Only the start of the daily list says how old it is. The others are big.
    for path in files("/var/lib/clamav/daily.c[vl]d"):
        head = (read(path, binary=True, most=512) or b"").decode("ascii", "replace")
        # ClamAV-VDB:25 Dec 2026 04-25 -0500:27861:...
        found = re.match(r"ClamAV-VDB:(\d+ \w+ \d{4}) (\d\d)-(\d\d)", head)
        if found:
            try:
                newest = max(newest, time.mktime(time.strptime(f"{found[1]} {found[2]}:{found[3]}", "%d %b %Y %H:%M")))
            except ValueError:
                pass
    state = service("clamav-freshclam.service")
    start = (_("Turn on updates"), ["pkexec", "systemctl", "enable", "--now", "clamav-freshclam.service"])
    if state is None:
        return Finding(UNKNOWN, _("Couldn't find out whether the virus list is being updated."))
    updating, starts = state
    if not newest and files("/var/lib/clamav/daily.c[vl]d"):
        return Finding(UNKNOWN, _("Couldn't tell how old the virus list is."), action=None if updating else start)
    if not newest:
        if updating:
            return Finding(NOTE, _("The virus list hasn't been downloaded yet. That happens by itself, once there's a "
                                   "connection."))
        return Finding(LOOK, _("There's no virus list, and it isn't being downloaded."), action=start, mark="none")
    days = int(max(time.time() - newest, 0) // DAY)
    age = ngettext("The virus list is {} day old.", "The virus list is {} days old.", days).format(days) if days \
        else _("The virus list is less than a day old.")
    if time.time() - newest > 7 * DAY:
        return Finding(LOOK, age + " " + _("Scans can miss anything newer."),
                       action=None if updating else start, mark="old")
    if not updating:
        return Finding(LOOK, age + " " + (_("It isn't being updated: the service for that is on, but isn't running.") if starts
                                          else _("It isn't being updated.")), action=start, mark="stopped")
    if not starts:
        return Finding(NOTE, age + " " + _("It updates by itself, but only until the next restart."), action=start)
    return Finding(GOOD, age + " " + _("It updates by itself."),
                   [_("ClamAV scans when an app such as indiMailbox asks it to. Nothing is scanned in the background.")])


# ---------------------------------------------------------------------------
# Apps
# ---------------------------------------------------------------------------
def _flatpak_context(text):
    parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    parser.optionxform = str
    try:
        parser.read_string(text or "")
    except configparser.Error:
        return {}, {}
    context = {k: [v for v in value.split(";") if v] for k, value in parser["Context"].items()} \
        if parser.has_section("Context") else {}
    return context, dict(parser["Session Bus Policy"]) if parser.has_section("Session Bus Policy") else {}


def flatpak_access():
    """{app ID: (name, [what it can do that most apps can't])}, or None."""
    data = os.environ.get("XDG_DATA_HOME") or f"{HOME}/.local/share"
    bases = ["/var/lib/flatpak", f"{data}/flatpak"]
    if not any(os.path.isdir(f"{ROOT}{base}/app") for base in bases):
        return None
    found = {}
    for base in bases:
        for path in files(f"{base}/app/*/current/active/metadata"):
            app = path.split("/")[-4]
            # The app's own wishes, then changes for all apps, then for this
            # one; the system's before the user's. Later ones win.
            folders, talks = {}, {}
            layers = [path] + [f"{b}/overrides/{n}" for n in ("global", app) for b in bases]
            for layer in layers:
                context, bus = _flatpak_context(read(layer))
                for entry in context.get("filesystems", []):
                    place, _colon, mode = entry.lstrip("!").partition(":")
                    folders[place] = None if entry.startswith("!") else mode or "rw"
                    if entry == "!host":        # "no access to files" in Flatseal
                        folders["home"] = None
                talks.update(bus)
            can = []
            if talks.get("org.freedesktop.Flatpak") in ("talk", "own"):
                can.append(_("run programs outside its sandbox"))
            for place, text in (("host", _("open all your files, and most of the system's")), ("home", _("open all your files"))):
                mode = folders.get(place)
                if mode:
                    can.append(text + (_(" (but not change them)") if mode == "ro" else ""))
                    break
            if can:
                launcher = next((read(f"{b}/exports/share/applications/{app}.desktop") for b in bases
                                 if read(f"{b}/exports/share/applications/{app}.desktop")), "")
                name = re.search(r"^Name=(.+)$", launcher, re.M)
                found[app] = (name[1].strip() if name else app, can)
    return found


def bundled():
    """The apps that IndomitusOS installs itself."""
    return {m for path in files("/usr/share/flatpak/preinstall.d/*.preinstall")
            for m in re.findall(r"^\[Flatpak Preinstall ([^\]]+)\]", read(path) or "", re.M)}


def flatpaks():
    found = flatpak_access()
    if found is None:
        return Finding(UNKNOWN, _("Couldn't find any Flatpak apps to look at."))
    if not found:
        return Finding(GOOD, _("None of your Flatpak apps can open all your files."))
    flatseal = (_("Open Flatseal"), ["flatpak", "run", "com.github.tchx84.Flatseal"])
    ours = bundled()
    added = sorted(set(found) - ours)
    names = lambda apps: [f"{name}: {listed(can)}" for name, can in  # noqa: E731
                          sorted((found[a] for a in apps), key=lambda f: f[0].casefold())]
    explain = _("Some apps ask for this without needing it. You can take it away in Flatseal, and give it back if "
                "something stops working.")
    came = names(set(found) & ours)
    came = [_("Came with IndomitusOS:"), *came, ""] if came else []
    if not added:
        return Finding(NOTE, _("None of the Flatpak apps you added can open all your files. Some that came with "
                               "IndomitusOS can."), came + [explain], flatseal)
    return Finding(LOOK, ngettext("{} Flatpak app you added can reach much more than its own files.",
                                  "{} Flatpak apps you added can reach much more than their own files.",
                                  len(added)).format(len(added)),
                   names(added) + [""] + came + [explain], flatseal, mark=",".join(added))


def box_apps():
    apps = read_json(os.path.join(os.environ.get("XDG_DATA_HOME") or f"{HOME}/.local/share", "indomitusos-boxes", "apps.json"))
    names = sorted({a.get("name", p) for box in apps.values() for p, a in box.items()}, key=str.casefold)
    if not names:
        return Finding(GOOD, _("You have no apps in app boxes."))
    return Finding(NOTE, ngettext("{} app runs in an app box. A box keeps it apart from the system, but not from your files.",
                                  "{} apps run in app boxes. A box keeps them apart from the system, but not from your files.",
                                  len(names)).format(len(names)),
                   [listed(names)], (_("Open App Boxes"), ["indomitusos-app-boxes"]))


def certificates():
    """Certificate authorities that someone added to the system."""
    paths = [p for base in ("/etc/pki/ca-trust/source", "/usr/share/pki/ca-trust-source")
             for p in files(f"{base}/anchors/*") + files(f"{base}/*.p11-kit") + files(f"{base}/*.pem") + files(f"{base}/*.crt")
             if os.path.basename(p) != "README" and not os.path.isdir(ROOT + p)
             # The list that comes with the system, and its links in /etc
             and not (os.path.basename(p).startswith("ca-bundle.") and (base.startswith("/usr/") or os.path.islink(ROOT + p)))]
    if not os.path.isdir(ROOT + "/etc/pki/ca-trust/source"):
        return Finding(UNKNOWN, _("Couldn't look at the certificates this computer trusts."))
    also = _("This covers the system and most apps. Firefox keeps a list of its own, in its settings under Certificates.")
    if not paths:
        return Finding(GOOD, _("Nobody has added certificates that this computer trusts."), [also])
    names = []
    for path in paths:
        code, out = run("openssl", "x509", "-in", ROOT + path, "-noout", "-subject", "-nameopt", "multiline")
        who = (re.search(r"^\s*commonName\s*=\s*(.+)$", out, re.M)
               or re.search(r"^\s*organizationName\s*=\s*(.+)$", out, re.M)) if code == 0 else None
        names.append(f"{who[1].strip()} ({path})" if who else path)
    return Finding(LOOK, ngettext("{} certificate authority was added. Whoever controls it could read your encrypted traffic.",
                                  "{} certificate authorities were added. Whoever controls them could read your encrypted traffic.",
                                  len(names)).format(len(names)),
                   names + ["", _("Employers and some security programs add one on purpose. If you don't know where it came "
                                  "from, find out."), also], mark="|".join(sorted(paths)))


# ---------------------------------------------------------------------------
# All of them
# ---------------------------------------------------------------------------
GROUPS = [
    (_("Updates"), [("system-updates", _("System updates"), system_updates),
                    ("update-signature", _("Update signatures"), update_signature),
                    ("app-updates", _("App updates"), app_updates)]),
    (_("Network and remote access"), [("firewall", _("Firewall"), firewall),
                                      ("open-ports", _("Listening programs"), open_ports),
                                      ("remote-login", _("Remote login"), remote_login),
                                      ("screen-sharing", _("Screen sharing"), screen_sharing),
                                      ("signed-in", _("Signed in now"), signed_in)]),
    (_("Starting up and signing in"), [("secure-boot", _("Secure Boot"), secure_boot),
                                       ("disk-encryption", _("Disk encryption"), disk_encryption),
                                       ("auto-login", _("Automatic login"), auto_login),
                                       ("screen-lock", _("Screen lock"), screen_lock),
                                       ("administrators", _("Administrators"), administrators)]),
    (_("Protection"), [("selinux", _("SELinux"), selinux),
                       ("hardening", _("Protective settings"), hardening),
                       ("virus-signatures", _("Virus list"), virus_signatures)]),
    (_("Apps"), [("flatpaks", _("Flatpak access"), flatpaks),
                 ("box-apps", _("Apps in boxes"), box_apps),
                 ("certificates", _("Added certificates"), certificates)]),
]


def choices():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            found = json.load(f).get("choices", {})
            return found if isinstance(found, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def choose(name, mark):
    """Remember that a finding is how someone wants it (mark), or not (None)."""
    kept = {k: v for k, v in choices().items() if k != name}
    if mark is not None:
        kept[name] = mark
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG + ".new", "w", encoding="utf-8") as f:
        json.dump({"choices": kept}, f, indent=2)
    os.replace(CONFIG + ".new", CONFIG)


def check(name, function, chosen=None):
    try:
        found = function()
    except Exception as e:      # one broken check mustn't hide the others, or look fine
        print(f"guardroom: {name}: {type(e).__name__}: {e}", file=sys.stderr)
        found = Finding(UNKNOWN, _("This check didn't work: {}").format(e))
    if found.state == LOOK and (choices() if chosen is None else chosen).get(name) == found.mark:
        found.state = CHOSEN
    return found


def check_all():
    """[(group, [(name, title, Finding)])]"""
    chosen = choices()
    REPORT.seen = {}
    try:
        return [(group, [(name, title, check(name, function, chosen)) for name, title, function in checks])
                for group, checks in GROUPS]
    finally:
        REPORT.seen = None


def summary(results):
    """(headline, sentence) for what was found."""
    states = [f.state for _g, checks in results for _n, _t, f in checks]
    look, unknown = states.count(LOOK), states.count(UNKNOWN)
    headline = ngettext("{} thing to look at", "{} things to look at", look).format(look) if look \
        else _("Nothing stands out in what could be checked") if unknown else _("Nothing stands out")
    parts = [ngettext("Checked {} thing just now.", "Checked {} things just now.", len(states) - unknown).format(
        len(states) - unknown)]
    if unknown:
        parts.append(ngettext("{} couldn't be checked.", "{} couldn't be checked.", unknown).format(unknown))
    parts.append(_("Guardroom looks at settings. It can't tell whether someone has already broken in."))
    return headline, " ".join(parts)


def report(results):
    """Everything as text, for the terminal or for asking someone for help."""
    headline, sentence = summary(results)
    lines = [headline, sentence]
    for group, checks in results:
        lines += ["", group]
        for _name, title, found in checks:
            lines.append(f"  [{WORDS[found.state]}] {title}: {found.text}")
            lines += [f"      {line}" for line in found.details if line and found.state != GOOD]
    return "\n".join(lines)
