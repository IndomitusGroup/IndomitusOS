# App boxes: the code behind indomitusos-box, the package installer and the
# App boxes page in Welcome to IndomitusOS.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# A box is an ordinary Distrobox container run by rootless Podman, so
# DistroShelf, distrobox and podman all see and manage the same boxes.
# Nothing here needs administrator rights.

import io
import json
import lzma
import os
import re
import shlex
import shutil
import subprocess
import tarfile

DATA_DIR = os.environ.get("INDOMITUSOS_BOXES_DATA", os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
STATE_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or f"{HOME}/.local/share", "indomitusos-boxes")
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or f"{HOME}/.config", "indomitusos", "boxes.json")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or f"{HOME}/.cache", "indomitusos-boxes")
# distrobox-export always writes to these two, whatever XDG_DATA_HOME says.
LAUNCHERS = f"{HOME}/.local/share/applications"
BIN_DIR = f"{HOME}/.local/bin"
APPS_FILE = os.path.join(STATE_DIR, "apps.json")
UPDATES_FILE = os.path.join(STATE_DIR, "updates.json")
# Exported commands put away because the system has its own (see tidy_exports)
SET_ASIDE = os.path.join(STATE_DIR, "set-aside")
SYSTEM_BIN = ("/usr/local/bin", "/usr/bin", "/usr/local/sbin", "/usr/sbin")


class BoxError(Exception):
    """Something the user should be told, in plain words."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w") as f:
        json.dump(data, f, indent=2)
    os.replace(path + ".new", path)


# Set for every app in a box. On Wayland an app reads the theme, icons and font
# from settings that a box doesn't have. With this it asks the desktop itself, and
# follows when they're changed. File dialogs are the desktop's own too.
APP_ENV = {"GTK_USE_PORTAL": "1"}
# Libraries for apps that draw with the graphics card. Such apps load them while
# starting, without their packages asking for them, because every desktop has
# them. A box doesn't: there, an app like Alacritty works only while another app
# happens to need the same libraries. So every box gets them, for good.
GRAPHICS = {
    "deb": ["libegl1", "libgl1", "libgles2", "libgl1-mesa-dri"],
    "rpm": ["libglvnd-egl", "libglvnd-glx", "libglvnd-gles", "mesa-libEGL", "mesa-libGL", "mesa-dri-drivers"],
}
# Run as root in the box, with the libraries as arguments. The file in /etc
# remembers what's been done; it goes when the box goes. "Installed on request"
# keeps them when the last app that needed them is removed.
ADD_GRAPHICS = {
    "deb": """[ "$(cat /etc/indomitusos-graphics 2>/dev/null)" = "$*" ] && exit 0
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -q; apt-get install -y -q -o DPkg::Lock::Timeout=300 "$@" || exit 1
        apt-mark manual "$@" >/dev/null; echo "$*" > /etc/indomitusos-graphics""",
    "rpm": """[ "$(cat /etc/indomitusos-graphics 2>/dev/null)" = "$*" ] && exit 0
        dnf install -y "$@" || exit 1
        dnf mark user -y "$@"; echo "$*" > /etc/indomitusos-graphics""",
}
# Menu entries open apps with this, so that one that can't start says why.
LAUNCH = "/usr/libexec/indomitusos-box-launch"


def recipes():
    return load_json(os.path.join(DATA_DIR, "boxes.json"), {}).get("boxes", {})


def capture(cmd, timeout=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, errors="replace")
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def stream(cmd, log):
    """Run cmd, passing each line of its output to log(). Returns the exit code."""
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, errors="replace", bufsize=1)
    except OSError as e:
        log(str(e))
        return 127
    for line in p.stdout:
        line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).rstrip()
        if line:
            log(line.rsplit("\r", 1)[-1])
    return p.wait()


def enter(box, *command, tty=False):
    """The command line that runs something inside a box."""
    flags = [] if tty else ["--no-tty"]
    return ["distrobox", "enter", *flags, "--no-workdir", "--name", box, "--", *command]


# ---------------------------------------------------------------------------
# Boxes
# ---------------------------------------------------------------------------
def list_boxes():
    """[{name, image, state}] for every Distrobox container of this user."""
    code, out = capture(["podman", "ps", "--all", "--filter", "label=manager=distrobox",
                         "--format", "json"], timeout=30)
    if code != 0:
        return []
    try:
        found = json.loads(out or "[]")
    except ValueError:
        return []
    return sorted(({"name": c["Names"][0], "image": c.get("Image", ""), "state": c.get("State", "")}
                   for c in found), key=lambda b: b["name"])


def exists(box):
    return capture(["podman", "container", "exists", box], timeout=30)[0] == 0


def title(box):
    return recipes().get(box, {}).get("title", box)


def box_for(kind):
    return {"deb": "ubuntu-apps", "rpm": "fedora-apps"}[kind]


def ensure_box(name, log=print):
    """Set the box up if it isn't there yet. Takes a few minutes the first time."""
    if exists(name):
        add_graphics(name, log)
        return
    recipe = recipes().get(name)
    if not recipe:
        raise BoxError(f"There's no box called {name}.")
    log(f"Setting up {recipe['title']}. This takes a few minutes, and only happens once.")
    image = None
    for candidate in recipe["images"]:
        if capture(["podman", "image", "exists", candidate])[0] == 0 \
                or stream(["podman", "pull", candidate], log) == 0:
            image = candidate
            break
    if not image:
        raise BoxError("Couldn't download the box. Check your internet connection and try again.")
    cmd = ["distrobox", "create", "--yes", "--no-entry", "--name", name, "--image", image,
           "--additional-flags", " ".join(f"--env {k}={v}" for k, v in APP_ENV.items())]
    if recipe.get("packages"):
        cmd += ["--additional-packages", " ".join(recipe["packages"])]
    done = stream(cmd, log) == 0
    # Entering it the first time finishes the setup.
    done = done and stream(enter(name, "true"), log) == 0
    done = done and run_extra(name, log) == 0
    if done and recipe.get("setup"):
        done = stream(enter(name, "sh", "-c", recipe["setup"]), log) == 0
    if not done:
        # Leave nothing half-made behind, so trying again starts clean.
        capture(["distrobox", "rm", "--force", name], timeout=120)
        raise BoxError(f"{recipe['title']} couldn't be set up. The details show what went wrong.")
    add_graphics(name, log)
    write_terminal_entry(name)


def add_graphics(box, log=print):
    """Make sure a box has the libraries in GRAPHICS. Quick if it does. Not
    having them only matters to some apps, so a failure is said and no more."""
    kind = recipes().get(box, {}).get("kind")
    if kind and stream(enter(box, "sudo", "sh", "-c", ADD_GRAPHICS[kind], "sh", *GRAPHICS[kind]), log) != 0:
        log("Couldn't add the graphics libraries. Some apps may not open; this is tried again next time.")


def extra_script(box):
    """The recipe's own install-and-update script, as text, or None."""
    name = recipes().get(box, {}).get("extra")
    if not name:
        return None
    with open(os.path.join(DATA_DIR, os.path.basename(name))) as f:
        return f.read()


def run_extra(box, log):
    script = extra_script(box)
    return stream(enter(box, "sudo", "sh", "-c", script, "extra"), log) if script else 0


def terminal_entry(box):
    return os.path.join(LAUNCHERS, f"indomitusos-box-{box}.desktop")


def write_terminal_entry(box):
    """A menu entry that opens a terminal in the box."""
    os.makedirs(LAUNCHERS, exist_ok=True)
    recipe = recipes().get(box, {})
    with open(terminal_entry(box), "w") as f:
        f.write("[Desktop Entry]\nType=Application\n"
                f"Name={title(box)} terminal\n"
                f"Comment=Open a terminal in the {title(box)} box\n"
                f"Exec=indomitusos-box terminal {box}\n"
                f"Icon={recipe.get('icon', 'utilities-terminal')}\n"
                "Terminal=false\nCategories=System;TerminalEmulator;\n"
                "Keywords=box;distrobox;container;terminal;\n")


def delete_box(box, log=print):
    for package in list(load_json(APPS_FILE, {}).get(box, {})):
        forget_app(box, package)
    if stream(["distrobox", "rm", "--force", box], log) != 0 and exists(box):
        raise BoxError(f"{title(box)} couldn't be deleted.")
    if os.path.exists(terminal_entry(box)):
        os.unlink(terminal_entry(box))


def terminal_command(box, folder=None):
    folder = folder if folder and os.path.isdir(folder) else HOME
    # /home is a link to /var/home. Use the usual name, so the prompt shows ~.
    if f"{folder}/".startswith(f"/var{HOME}/"):
        folder = folder[len("/var"):]
    return ["velocitty", "--working-directory", folder, "--title", title(box),
            "--", "distrobox", "enter", box]


# ---------------------------------------------------------------------------
# Package files: read on the host without running anything in them
# ---------------------------------------------------------------------------
def _deb_archives(path):
    """{'control': tar, 'data': tar} from a .deb."""
    parts = {}
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if f.read(8) != b"!<arch>\n":
            raise BoxError("This isn't a valid .deb package. It may not have downloaded completely.")
        while f.tell() < size:
            head = f.read(60)
            if len(head) < 60:
                break
            name = head[:16].decode("ascii", "replace").strip().rstrip("/")
            length, start = int(head[48:58]), f.tell()
            for part in ("control", "data"):
                if name.startswith(part + ".tar"):
                    parts[part] = (name, f.read(length))
            f.seek(start + length + (length % 2))
    if set(parts) != {"control", "data"}:
        raise BoxError("This isn't a valid .deb package. It may not have downloaded completely.")
    return parts


def _open_tar(name, data):
    if name.endswith(".zst"):
        p = subprocess.run(["zstd", "-dcq"], input=data, capture_output=True, check=True)
        data = p.stdout
    elif name.endswith((".xz", ".lzma")):
        data = lzma.decompress(data)
    return tarfile.open(fileobj=io.BytesIO(data))


def _read_deb(path):
    parts = _deb_archives(path)
    fields, key = {}, None
    with _open_tar(*parts["control"]) as tar:
        member = next(m for m in tar if os.path.basename(m.name) == "control")
        for line in tar.extractfile(member).read().decode("utf-8", "replace").splitlines():
            if line[:1] in (" ", "\t") and key:
                fields[key] += "\n" + line.strip()
            elif ":" in line:
                key, value = line.split(":", 1)
                fields[key] = value.strip()
    with _open_tar(*parts["data"]) as tar:
        files = [m.name.lstrip(".") for m in tar if not m.isdir()]
    summary, _, _rest = fields.get("Description", "").partition("\n")
    return {"kind": "deb", "package": fields.get("Package", ""), "version": fields.get("Version", ""),
            "arch": fields.get("Architecture", ""), "maker": fields.get("Maintainer", ""),
            "homepage": fields.get("Homepage", ""), "summary": summary, "files": files,
            "installed_kb": int(fields.get("Installed-Size", "0") or 0)}


def _read_rpm(path):
    query = "%{NAME}\\n%{VERSION}-%{RELEASE}\\n%{ARCH}\\n%{VENDOR}\\n%{URL}\\n%{SIZE}\\n%{SUMMARY}\\n"
    code, out = capture(["rpm", "-qp", "--nosignature", "--qf", query, path], timeout=60)
    values = out.splitlines()
    if code != 0 or len(values) < 7:
        raise BoxError("This isn't a valid .rpm package. It may not have downloaded completely.")
    values = ["" if v == "(none)" else v for v in values]
    files = capture(["rpm", "-qlp", "--nosignature", path], timeout=60)[1].splitlines()
    return {"kind": "rpm", "package": values[0], "version": values[1], "arch": values[2],
            "maker": values[3], "homepage": values[4], "installed_kb": int(values[5] or 0) // 1024,
            "summary": values[6], "files": files}


# Things a package can contain that only work on the system itself.
SYSTEM_PARTS = [
    ("a driver", re.compile(
        r"^/(usr/)?lib(64)?/(modules|udev|firmware)/|^/etc/(udev|modprobe\.d|modules-load\.d|dkms)/"
        r"|^/usr/src/[^/]+/dkms\.conf$|^/usr/lib(64)?/(cups|sane)/|^/etc/cups/")),
    ("a background service", re.compile(
        r"^/(usr/)?lib/systemd/system/|^/etc/(systemd/system|init\.d|cron[^/]*)/")),
    ("login or permission settings", re.compile(
        r"^/(etc|usr/lib)/pam\.d/|^/(usr/)?lib(64)?/([^/]+/)?security/pam_|^/etc/sudoers\.d/"
        r"|^/(usr/share|etc)/polkit-1/")),
    ("firewall or VPN settings", re.compile(
        r"^/(etc|usr/lib)/(ufw|firewalld|nftables|iptables|wireguard|openvpn)/|^/etc/NetworkManager/"
        r"|^/usr/lib(64)?/([^/]+/)?NetworkManager/")),
    ("startup (boot) files", re.compile(
        r"^/boot/|^/etc/(grub\.d|default/grub|kernel|initramfs-tools|dracut\.conf\.d)|^/usr/lib/(dracut|kernel)/")),
]


def system_parts(files):
    return [name for name, pattern in SYSTEM_PARTS if any(pattern.match(f) for f in files)]


def read_package(path):
    """What's in a .deb or .rpm file. Raises BoxError if it can't be installed."""
    if not os.path.isfile(path):
        raise BoxError("The file isn't there any more.")
    with open(path, "rb") as f:
        magic = f.read(8)
    try:
        info = _read_rpm(path) if magic[:4] == b"\xed\xab\xee\xdb" else _read_deb(path)
    except (KeyError, StopIteration, ValueError, EOFError, lzma.LZMAError, tarfile.TarError,
            OSError, subprocess.CalledProcessError) as e:
        raise BoxError("This package can't be read. It may not have downloaded completely.") from e
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", info["package"]):
        raise BoxError("This package can't be read: it has no valid name.")
    if info["arch"] not in ("amd64", "all", "x86_64", "noarch", "i386", "i686"):
        raise BoxError(f"This package is for a different kind of computer ({info['arch']}). "
                       "Look for one marked amd64 or x86_64.")
    info["system_parts"] = system_parts(info["files"])
    info["path"] = os.path.abspath(path)
    return info


def alternative(package):
    """A better way to get this app: ("included", None), (app ID, remote) or None."""
    known = load_json(os.path.join(DATA_DIR, "flatpaks.json"), {}).get(package)
    if known == "included":
        return "included", None
    if not isinstance(known, list):
        return None
    app_id, remote = known
    if capture(["flatpak", "info", app_id], timeout=20)[0] == 0:
        return app_id, "installed"
    if capture(["flatpak", "remote-info", "--system", remote, app_id], timeout=30)[0] == 0:
        return app_id, remote
    return None


# ---------------------------------------------------------------------------
# Installing and removing
# ---------------------------------------------------------------------------
def installed_version(box, kind, package):
    query = ["dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", package] if kind == "deb" \
        else ["rpm", "-q", "--qf", "installed %{VERSION}-%{RELEASE}", package]
    code, out = capture(enter(box, *query), timeout=300)
    status, _, version = out.strip().rpartition("\n")[2].partition(" ")
    return version if code == 0 and status == "installed" else None


def install_file(info, log=print):
    """Install a package file in its box and add it to the menu."""
    kind, box = info["kind"], box_for(info["kind"])
    ensure_box(box, log)
    # A copy in the home folder is visible in the box wherever the file was.
    os.makedirs(CACHE, exist_ok=True)
    copy = os.path.join(CACHE, f"{info['package']}.{kind}")
    shutil.copyfile(info["path"], copy)
    try:
        log(f"Installing {info['package']}…")
        if kind == "deb":
            # The names of new packages may have changed since the last install.
            stream(enter(box, "sudo", "apt-get", "update", "-q"), log)
            code = stream(enter(box, "sudo", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install",
                                "-y", "-q", "--allow-downgrades", "-o", "APT::Sandbox::User=root", copy), log)
        else:
            code = stream(enter(box, "sudo", "dnf", "install", "-y", "--setopt=localpkg_gpgcheck=False",
                                copy), log)
    finally:
        os.unlink(copy)
    if code != 0:
        raise BoxError(f"{info['package']} didn't install. The details show what went wrong.")
    return export_package(box, kind, info["package"], log)


def install_package(box, package, log=print):
    """Install a package from a box's own repositories and add it to the menu.
    Its updates arrive with the box's."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", package):
        raise BoxError("That isn't a valid package name.")
    kind = recipes().get(box, {}).get("kind", "deb")
    ensure_box(box, log)
    log(f"Installing {package}…")
    if kind == "deb":
        stream(enter(box, "sudo", "apt-get", "update", "-q"), log)
        cmd = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q",
               # Recommended packages include what gives Qt apps the system's
               # look. An update of the box may be running, so wait for it.
               "-o", "APT::Install-Recommends=true", "-o", "DPkg::Lock::Timeout=300", package]
    else:
        cmd = ["dnf", "install", "-y", package]
    if stream(enter(box, "sudo", *cmd), log) != 0:
        raise BoxError(f"{package} didn't install. The details show what went wrong.")
    return export_package(box, kind, package, log)


def host_has(command):
    """True if the system itself has this command (exported ones don't count)."""
    path = os.pathsep.join(p for p in os.environ.get("PATH", "/usr/bin").split(os.pathsep)
                           if os.path.realpath(p) != os.path.realpath(BIN_DIR))
    return shutil.which(command, path=path) is not None


def exported_from(path):
    """The box an exported command runs in, or None if the file isn't one."""
    try:
        with open(path, errors="replace") as f:
            head = f.read(400)
    except OSError:
        return None
    if "# distrobox_binary" not in head:
        return None
    found = re.search(r"^# name: (.+)$", head, re.M)
    return found.group(1).strip() if found else ""


def system_has(command):
    return any(os.access(os.path.join(folder, command), os.X_OK) for folder in SYSTEM_BIN)


def tidy_exports():
    """Keep the system's own commands first.

    ~/.local/bin comes before /usr/bin, so if an image update adds a command
    that a box already provides, the box's copy would win. Put such copies
    aside, and bring them back if the system stops having the command (after a
    rollback, for example). Also finishes menu entries made by older versions.
    Doesn't start any box. Returns what was put aside."""
    moved = []
    for apps in load_json(APPS_FILE, {}).values():
        for name in (n for app in apps.values() for n in app["launchers"]):
            if os.path.exists(os.path.join(LAUNCHERS, name)):
                tidy_launcher(os.path.join(LAUNCHERS, name))
        for command in (c for app in apps.values() for c in app["commands"]):
            here, aside = os.path.join(BIN_DIR, command), os.path.join(SET_ASIDE, command)
            if system_has(command):
                if exported_from(here) is not None:
                    os.makedirs(SET_ASIDE, exist_ok=True)
                    os.replace(here, aside)
                    moved.append(command)
            elif os.path.exists(aside) and not os.path.lexists(here):
                os.replace(aside, here)
    return moved


def find_package(box, kind, name):
    """The installed package someone means by a name, or None.

    dnf also accepts the name of a program, or something a package provides:
    "dnf install npm" installs nodejs24-npm."""
    if kind == "deb":
        return name if installed_version(box, kind, name) else None
    find = r"""q="rpm -q --qf %{NAME}\\n"
$q "$1" 2>/dev/null || $q --whatprovides "$1" 2>/dev/null ||
$q -f "$(readlink -f "$(command -v "$1")")" 2>/dev/null"""
    code, out = capture(enter(box, "sh", "-c", find, "sh", name), timeout=300)
    names = [line for line in out.splitlines() if re.fullmatch(r"[A-Za-z0-9][\w.+-]*", line)]
    return names[-1] if code == 0 and names else None


def export_package(box, kind, package, log=print, asked=""):
    """Put a package's apps in the menu and its commands on the PATH.

    asked is the name that was asked for, if it's another. When that's a
    program, it's added too: a package can leave out the plain name of its
    program from its files, as Fedora does for programs with several versions."""
    listing = ["dpkg", "-L", package] if kind == "deb" else ["rpm", "-ql", package]
    code, out = capture(enter(box, *listing), timeout=300)
    if code != 0:
        return None
    files = out.splitlines()
    launchers = [f for f in files if re.fullmatch(r"/usr/(local/)?share/applications/[^/]+\.desktop", f)]
    commands = [f for f in files if re.fullmatch(r"/usr/(local/)?(s?bin|games)/[^/]+", f)]
    if re.fullmatch(r"[\w.+-]+", asked) and asked not in map(os.path.basename, commands) \
            and capture(enter(box, "test", "-x", f"/usr/bin/{asked}"), timeout=60)[0] == 0:
        commands.insert(0, f"/usr/bin/{asked}")
    # Helpers that shouldn't show in the menu
    if launchers:
        shown = "for f; do grep -qiE '^(NoDisplay|Hidden)=true' \"$f\" || printf '%s\\n' \"$f\"; done"
        launchers = capture(enter(box, "sh", "-c", shown, "sh", *launchers), timeout=300)[1].splitlines()
    # Never cover a command the system has, another box's, or a file of the
    # user's own.
    free, taken = [], {}
    for c in commands[:40]:
        name = os.path.basename(c)
        path = os.path.join(BIN_DIR, name)
        owner = exported_from(path)
        if host_has(name):
            taken.setdefault("the system already has", []).append(name)
        elif owner is not None and owner != box:
            taken.setdefault(f"your {title(owner)} box already provides", []).append(name)
        elif owner is None and os.path.lexists(path):
            taken.setdefault("you already have your own", []).append(name)
        else:
            free.append(c)
    commands = free

    os.makedirs(BIN_DIR, exist_ok=True)
    script = "".join(f"distrobox-export --app {shlex.quote(f)} --export-label none\n" for f in launchers)
    script += "".join(f"distrobox-export --bin {shlex.quote(c)} --export-path {shlex.quote(BIN_DIR)}\n"
                      for c in commands)
    said = []
    if script:
        stream(enter(box, "sh", "-c", script), said.append)

    app = {"package": package, "version": installed_version(box, kind, package) or "", "kind": kind,
           "source_launchers": launchers, "launchers": [], "commands": [], "name": package}
    for f in launchers:
        name = f"{box}-{os.path.basename(f)}"
        if os.path.exists(os.path.join(LAUNCHERS, name)):
            app["launchers"].append(name)
            app["name"] = tidy_launcher(os.path.join(LAUNCHERS, name)) or app["name"]
    app["commands"] = [os.path.basename(c) for c in commands
                       if exported_from(f"{BIN_DIR}/{os.path.basename(c)}") == box]
    apps = load_json(APPS_FILE, {})
    apps.setdefault(box, {})[package] = app
    save_json(APPS_FILE, apps)
    if app["launchers"]:
        log(f"{app['name']} is in the menu.")
    elif launchers:
        for line in said[-5:]:
            log(line)
        log(f"{package} is installed, but couldn't be added to the menu.")
    if app["commands"]:
        log("New commands: " + ", ".join(app["commands"]))
    for why, names in taken.items():
        log(f"Not added, because {why}: {', '.join(names)}. "
            f"To run this one: indomitusos-box run {box} {names[0]}")
    return app


def tidy_launcher(path):
    """Finish a menu entry that distrobox-export made; returns the app's name.

    Corrects a wrongly guessed window class, without which the panel can't tell
    which app a window belongs to, adds APP_ENV, and opens the app with LAUNCH.
    Safe to repeat."""
    with open(path, errors="replace") as f:
        lines = f.read().splitlines()
    program, name = "", ""
    for line in lines:
        if line.startswith("Exec=") and not program:
            words = line.partition(" -- ")[2].replace("'", " ").replace('"', " ").split()
            words = [w for w in words if "=" not in w and w not in ("env", "sh", "-c", "-l", "-lc")]
            program = os.path.basename(words[0]) if words else ""
        if line.startswith("Name=") and not name:
            name = line[5:].strip()
    fixed = [f"StartupWMClass={program}" if line.startswith("StartupWMClass=/") and program else line
             for line in lines]
    settings = "env " + " ".join(f"{k}={v}" for k, v in APP_ENV.items())
    fixed = [re.sub(r"( -- )\s*", rf"\g<1>{settings} ", line, count=1)
             if line.startswith("Exec=") and settings not in line else line for line in fixed]
    fixed = [re.sub(r"^Exec=\S*distrobox-enter\s+(?:-n|--name)\s+(\S+)\s+-- ", rf"Exec={LAUNCH} \g<1> -- ", line)
             for line in fixed]
    if fixed != lines:
        with open(path, "w") as f:
            f.write("\n".join(fixed) + "\n")
    return name


def installed_apps():
    """[(box, app)] for everything installed through this program."""
    present = {b["name"] for b in list_boxes()}
    return [(box, app) for box, apps in sorted(load_json(APPS_FILE, {}).items()) if box in present
            for app in sorted(apps.values(), key=lambda a: a["name"].lower())]


def forget_app(box, package):
    """Take a package's menu entries and commands away again."""
    apps = load_json(APPS_FILE, {})
    app = apps.get(box, {}).pop(package, None)
    if not app:
        return
    if app["source_launchers"]:
        script = "".join(f"distrobox-export --app {shlex.quote(f)} --delete\n" for f in app["source_launchers"])
        capture(enter(box, "sh", "-c", script), timeout=300)   # also removes the icons
    for path in [os.path.join(LAUNCHERS, n) for n in app["launchers"]]:
        if os.path.exists(path):
            os.unlink(path)
    for path in [os.path.join(folder, c) for folder in (BIN_DIR, SET_ASIDE) for c in app["commands"]]:
        if exported_from(path) == box:
            os.unlink(path)
    save_json(APPS_FILE, apps)


def remove_app(box, package, log=print):
    app = load_json(APPS_FILE, {}).get(box, {}).get(package)
    kind = app["kind"] if app else recipes().get(box, {}).get("kind", "deb")
    forget_app(box, package)
    tool = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "remove", "-y", "--autoremove",
            "-o", "DPkg::Lock::Timeout=300"] \
        if kind == "deb" else ["dnf", "remove", "-y"]
    if stream(enter(box, "sudo", *tool, package), log) != 0:
        raise BoxError(f"{package} couldn't be removed.")


# ---------------------------------------------------------------------------
# Updates
# ---------------------------------------------------------------------------
def config():
    return load_json(CONFIG, {})


def set_config(**values):
    save_json(CONFIG, {**config(), **values})


COUNT_UPDATES = r"""
if command -v apt-get >/dev/null; then
    # Without Error-Mode, apt reports success even if it couldn't download.
    sudo apt-get update -qq -o APT::Update::Error-Mode=any >/dev/null 2>&1 || exit 1
    apt-get -s upgrade 2>/dev/null | grep -c '^Inst '
elif command -v dnf >/dev/null; then
    out="$(sudo dnf -q check-upgrade --refresh 2>/dev/null)"; code=$?
    [ "$code" = 0 ] || [ "$code" = 100 ] || exit 1
    printf '%s\n' "$out" | awk '/^Obsoleting/ {exit} NF==3 && $1 ~ /\./ {n++} END {print n+0}'
else
    echo 0
fi
exit 0
"""


def _while_running(box, action):
    """Do action(), then stop the box again if it wasn't running before."""
    was_running = any(b["name"] == box and b["state"] == "running" for b in list_boxes())
    try:
        return action()
    finally:
        if not was_running:
            capture(["distrobox", "stop", "--yes", box], timeout=120)


def update_status():
    """{"counts": {box: updates}, "failed": {box: checks failed in a row}}"""
    status = load_json(UPDATES_FILE, {})
    return {"counts": status.get("counts", {}), "failed": status.get("failed", {})}


def _count_updates(box):
    """How many updates a box has, or None if that couldn't be found out."""
    code, out = capture(enter(box, "sh", "-c", COUNT_UPDATES), timeout=900)
    last = out.strip().rpartition("\n")[2]
    if code != 0 or not last.isdigit():
        return None
    count, script = int(last), extra_script(box)
    if script:
        code, out = capture(enter(box, "sh", "-c", script, "extra", "--check"), timeout=300)
        if code != 0 or out.strip() not in ("0", "1"):
            return None
        count += int(out.strip())
    return count


def check_updates():
    """Look for updates in every box that's in use. Returns update_status().

    A box that can't be checked keeps its last count and is listed as failed,
    so it's never mistaken for an up-to-date one."""
    before = update_status()
    counts, failed = {}, {}
    for box in list_boxes():
        if box["state"] == "created":   # never opened, so not set up yet
            continue
        name = box["name"]
        count = _while_running(name, lambda n=name: _count_updates(n))
        if count is None:
            failed[name] = before["failed"].get(name, 0) + 1
            if name in before["counts"]:
                counts[name] = before["counts"][name]
        else:
            counts[name] = count
    status = {"counts": counts, "failed": failed}
    save_json(UPDATES_FILE, status)
    return status


def update_boxes(names=None, log=print):
    failed = []

    def update(name):
        done = stream(["distrobox", "upgrade", name], log) == 0 and run_extra(name, log) == 0
        if done:
            add_graphics(name, log)
        return done

    for name in names or [b["name"] for b in list_boxes() if b["state"] != "created"]:
        log(f"Updating {title(name)}…")
        if not _while_running(name, lambda n=name: update(n)):
            failed.append(title(name))
            continue
        status = update_status()
        status["counts"][name] = 0
        status["failed"].pop(name, None)
        save_json(UPDATES_FILE, status)
    if failed:
        raise BoxError("Couldn't update: " + ", ".join(failed))
