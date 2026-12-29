# App boxes: the code behind indomitusos-box, the package installer and the
# App boxes page in Welcome to IndomitusOS.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# A box is an ordinary Distrobox container run by rootless Podman, so
# DistroShelf, distrobox and podman all see and manage the same boxes.
# Nothing here needs administrator rights.

import bz2
import contextlib
import fcntl
import gzip
import io
import json
import lzma
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time

DATA_DIR = os.environ.get("INDOMITUSOS_BOXES_DATA", os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
STATE_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or f"{HOME}/.local/share", "indomitusos-boxes")
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or f"{HOME}/.config", "indomitusos", "boxes.json")
# distrobox-export always writes to these two, whatever XDG_DATA_HOME says.
LAUNCHERS = f"{HOME}/.local/share/applications"
BIN_DIR = f"{HOME}/.local/bin"
APPS_FILE = os.path.join(STATE_DIR, "apps.json")
UPDATES_FILE = os.path.join(STATE_DIR, "updates.json")
# The package files that were installed, so that rebuilding a box can put them back
KEPT = os.path.join(STATE_DIR, "packages")
LOCKS = os.path.join(STATE_DIR, "locks")
# Boxes someone made themselves, in the same form as in boxes.json
MADE = os.path.join(STATE_DIR, "made.json")
# Where boxes with a home folder of their own have it
HOMES = f"{HOME}/Boxes"
# What a box is called while its replacement is being made
ASIDE = "-before-rebuild"
REBUILDS = os.path.join(STATE_DIR, "rebuilds.json")     # {box: how far its rebuild is}
# Exported commands put away because the system has its own (see tidy_exports)
SET_ASIDE = os.path.join(STATE_DIR, "set-aside")
SYSTEM_BIN = ("/usr/local/bin", "/usr/bin", "/usr/local/sbin", "/usr/sbin")
# Commands that work outside their box without coming from a package that was
# installed through this program: {command: box}. See bring().
COMMANDS = os.path.join(STATE_DIR, "commands.json")
# These work on the box they're in, so taking one out of it would mislead: it
# would seem to work on the system. pip belongs to the Python it comes with.
STAYS = re.compile(r"(apt|debconf|pacman|dnf|yum|zypper|apk|snap|flatpak|distrobox|podman|docker|systemctl|service|host-spawn"
                   r"|dpkg-(query|reconfigure|divert|statoverride|trigger))(-.*)?|dpkg|rpm|pip[\d.]*|sudo|su")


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
# There while Nvidia's own driver is running (the IndomitusOS edition that has it)
NVIDIA = "/proc/driver/nvidia/version"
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
    return {**load_json(MADE, {}), **load_json(os.path.join(DATA_DIR, "boxes.json"), {}).get("boxes", {})}


def offered():
    """The names of the ready-made boxes that people can choose to set up."""
    return [name for name, r in recipes().items() if not (r.get("quiet") or r.get("made"))]


def distros():
    return load_json(os.path.join(DATA_DIR, "boxes.json"), {}).get("distros", [])


def capture(cmd, timeout=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, errors="replace")
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


@contextlib.contextmanager
def lock(name, wait=True, log=None):
    """Only one program at a time changes a box: Armory, Welcome, the terminal
    and the daily update check all can. Gives False if wait is False and
    another one is busy. Safe to use again inside itself."""
    held = lock.held.__dict__
    if name in held:
        yield True
        return
    os.makedirs(LOCKS, exist_ok=True)
    with open(os.path.join(LOCKS, name), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if not wait:
                yield False
                return
            if log:
                log("Waiting for another change to the box to finish…")
            fcntl.flock(f, fcntl.LOCK_EX)
        held[name] = True
        try:
            yield True
        finally:
            del held[name]


lock.held = threading.local()


@contextlib.contextmanager
def changed_json(path):
    """The contents of a state file, saved again afterwards."""
    with lock(os.path.basename(path)):
        data = load_json(path, {})
        yield data
        save_json(path, data)


class Job:
    """Work that a window shows. Pass one wherever a log function goes: it also
    says how far the work is, and can stop it."""

    def __init__(self, on_line=None, on_progress=None):
        self.lines, self.fraction, self.phase = [], None, ""
        self.cancelled, self.can_cancel = False, True
        self.on_line, self.on_progress = on_line, on_progress
        self.guard = threading.RLock()
        self.process = self.box = None      # what's running now, and in which box
        self.stoppers = []                  # called to stop work that isn't a program

    def __call__(self, line):
        self.lines.append(line)
        if self.on_line:
            self.on_line(line)

    def progress(self, fraction, phase=None, can_cancel=None):
        """fraction: 0 to 1, or None if it isn't known."""
        with self.guard:
            self.fraction = fraction
            self.phase = self.phase if phase is None else phase
            if can_cancel is not None:
                # From here on it's finished, even if it was cancelled just now.
                self.cancelled = self.cancelled and can_cancel
                self.can_cancel = can_cancel
        if self.on_progress:
            self.on_progress()

    def cancel(self):
        """Stop the work if it still can be. Takes a moment."""
        with self.guard:
            if not self.can_cancel:
                return False
            self.cancelled = True
            process, box, stoppers = self.process, self.box, list(self.stoppers)
        for stop in stoppers:
            stop()
        if process and box:
            # The package manager itself has to stop, not the way into its box.
            # It may not have started yet, so try for a while.
            for _ in range(20):
                capture(enter(box, "sudo", "sh", "-c", INTERRUPT), timeout=30)
                if process.poll() is not None or not self.cancelled:
                    break
                time.sleep(0.5)
        elif process:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, signal.SIGTERM)
        return True


# Asking a package manager to stop leaves everything in order as long as it's
# still downloading. Job doesn't let it be asked after that.
INTERRUPT = 'read -r pid < /run/indomitusos-job && kill -INT "$pid"'


def stream(cmd, log, box=None, read=None):
    """Run cmd, passing each line of its output to log(). Returns the exit code.

    With a Job as the log, box is the box a package manager is running in, and
    read(line) returns True for lines that only say how far it is."""
    job = log if isinstance(log, Job) else None
    with job.guard if job else contextlib.nullcontext():
        if job and job.cancelled:
            return 130
        try:
            # A session of its own, so that everything it started can be stopped.
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, text=True, errors="replace", bufsize=1,
                                 start_new_session=bool(job))
        except OSError as e:
            log(str(e))
            return 127
        if job:
            job.process, job.box = p, box
    for line in p.stdout:
        line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).rstrip().rsplit("\r", 1)[-1]
        if line and not (read and read(line)):
            log(line)
    code = p.wait()
    if job:
        with job.guard:
            job.process = job.box = None
    return code


def say_progress(log, fraction, phase=None, can_cancel=None):
    if isinstance(log, Job):
        log.progress(fraction, phase, can_cancel)


def apt_progress(job):
    """Reads what apt says with APT::Status-Fd. Downloading is most of the wait."""
    def read(line):
        found = re.match(r"(dlstatus|pmstatus|pmerror|pmconffile|media-change):[^:]*:([\d.]+)?", line)
        if not found:
            return False
        done = min(float(found[2] or 0) / 100, 1)
        if found[1] == "dlstatus":
            job.progress(done * 0.7, "download")
        elif found[1] == "pmstatus":
            job.progress(0.7 + done * 0.3, "install", can_cancel=False)
        return found[1] != "pmerror"
    return read


def dnf_progress(job):
    """Reads dnf's numbered lines: [ 3/12], first for downloads, then for changes."""
    def read(line):
        if re.match(r"(Running transaction|Transaction test)", line):
            job.progress(0.7, "install", can_cancel=False)
        found = re.match(r"\[\s*(\d+)/(\d+)\]", line)
        if found:
            done = int(found[1]) / max(int(found[2]), 1)
            if job.phase == "install":
                job.progress(0.7 + done * 0.3)
            else:
                job.progress(done * 0.7, "download")
        return False
    return read


def manage(box, kind, *args, log=print):
    """Run apt-get or dnf as root in a box."""
    job = log if isinstance(log, Job) else None
    if kind == "deb":
        cmd = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-o", "DPkg::Lock::Timeout=300"]
        cmd += ["-o", "APT::Status-Fd=1"] if job and args[0] != "update" else []
    else:
        cmd = ["dnf"]
    if job:     # leave word of which program to stop; see INTERRUPT
        cmd = ["sh", "-c", 'echo $$ > /run/indomitusos-job; exec "$@"', "sh", *cmd]
    read = (apt_progress if kind == "deb" else dnf_progress)(job) if job else None
    return stream(enter(box, "sudo", *cmd, *args), log, box=box, read=read)


def enter(box, *command, tty=False):
    """The command line that runs something inside a box."""
    flags = [] if tty else ["--no-tty"]
    return ["distrobox", "enter", *flags, "--no-workdir", "--name", box, "--", *command]


# ---------------------------------------------------------------------------
# Boxes
# ---------------------------------------------------------------------------
def list_boxes(aside=False, sure=False):
    """[{name, image, state}] for every Distrobox container of this user. Empty
    if Podman didn't say; with sure, that's a BoxError instead."""
    code, out = capture(["podman", "ps", "--all", "--filter", "label=manager=distrobox",
                         "--format", "json"], timeout=30)
    try:
        found = json.loads(out or "[]") if code == 0 else None
    except ValueError:
        found = None
    if found is None:
        if sure:
            raise BoxError("Podman didn't say which boxes there are.")
        return []
    return sorted(({"name": c["Names"][0], "image": c.get("Image", ""), "state": c.get("State", "")}
                   for c in found if aside or not c["Names"][0].endswith(ASIDE)), key=lambda b: b["name"])


def box_id(box):
    """Podman's own number for a box, which stays when it's renamed. "" if unknown"""
    code, out = capture(["podman", "container", "inspect", "--format", "{{.Id}}", box], timeout=30)
    return out.strip() if code == 0 else ""


def exists(box):
    return capture(["podman", "container", "exists", box], timeout=30)[0] == 0


def title(box):
    return recipes().get(box, {}).get("title", box)


def box_for(kind):
    """The box that the apt and dnf commands work in."""
    return {"deb": "ubuntu-apps", "rpm": "fedora-apps"}[kind]


def file_box(kind):
    """The box for package files someone downloaded. They can bring anything
    along, such as another source of packages, so they stay away from the apps
    that come from the distributions themselves."""
    return {"deb": "deb-files", "rpm": "rpm-files"}[kind]


def names_taken():
    return {b["name"] for b in list_boxes(aside=True)} | set(recipes())


def name_problem(name, taken):
    """Why a new box can't be called this, or None if it can."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,39}", name):
        return "Use lowercase letters, numbers and dashes, starting with a letter or number."
    if name in taken or name.endswith(ASIDE):
        return "There's already a box with this name."
    return None


def free_name(name, taken):
    return next(n for n in [name, *(f"{name}-{i}" for i in range(2, 1000))] if n not in taken)


def create_box(name, distro, own_home=False, log=print):
    """Make a box of someone's own. distro is one of distros(), or
    {"title", "images"} for any other image."""
    problem = name_problem(name, names_taken())
    if problem:
        raise BoxError(problem)
    for image in distro["images"]:
        # Nothing that podman could take for an option, or for a file here
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*(:\d+)?(/[a-z0-9._-]+)+(:[\w.-]+)?(@sha256:[0-9a-f]{64})?", image):
            raise BoxError("That isn't the address of an image. It looks like: docker.io/library/archlinux:latest")
    recipe = {"title": name, "summary": distro["title"], "icon": "utilities-terminal", "made": True,
              "images": distro["images"], **({"kind": distro["kind"]} if "kind" in distro else {})}
    if own_home:
        recipe["home"] = os.path.join(HOMES, name)
        os.makedirs(recipe["home"], exist_ok=True)
    with changed_json(MADE) as made:
        made[name] = recipe
    try:
        ensure_box(name, log)
    except BaseException:
        with changed_json(MADE) as made:
            made.pop(name, None)
        if own_home:
            with contextlib.suppress(OSError):
                os.removedirs(recipe["home"])       # only if there's nothing in it
        raise


def ensure_box(name, log=print):
    """Set the box up if it isn't there yet. Takes a few minutes the first time."""
    with lock(name, log=log):
        if exists(name):
            add_graphics(name, log)
        else:
            make_box(name, log)


def make_box(name, log):
    recipe = recipes().get(name)
    if not recipe:
        raise BoxError(f"There's no box called {name}.")
    log(f"Setting up {recipe['title']}. This takes a few minutes, and only happens once.")
    say_progress(log, None, "setup")
    image = None
    for candidate in recipe["images"]:
        if capture(["podman", "image", "exists", candidate])[0] == 0 \
                or stream(["podman", "pull", candidate], log) == 0:
            image = candidate
            break
    if isinstance(log, Job) and log.cancelled:
        raise BoxError("Cancelled.")
    if not image:
        raise BoxError("Couldn't download the box. Check your internet connection and try again.")
    cmd = ["distrobox", "create", "--yes", "--no-entry", "--name", name, "--image", image,
           "--additional-flags", " ".join(f"--env {k}={v}" for k, v in APP_ENV.items())]
    if recipe.get("home"):
        cmd += ["--home", recipe["home"]]
    if os.path.exists(NVIDIA):
        # Apps in the box draw with the same driver as the rest of the system.
        cmd.append("--nvidia")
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
        discard(name)
        raise BoxError(f"{recipe['title']} couldn't be set up. The details show what went wrong.")
    add_graphics(name, log)
    if not recipe.get("quiet"):
        write_terminal_entry(name)
    bring_all(name, log)


def discard(name):
    """Delete a container and nothing else ("distrobox rm" also deletes the
    menu entries of its apps). Returns whether it's gone."""
    return capture(["podman", "rm", "--force", "--volumes", "--time", "5", name], timeout=180)[0] == 0 and not exists(name)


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
    with lock(box, log=log):
        for package in list(load_json(APPS_FILE, {}).get(box, {})):
            forget_app(box, package)
        for command in [c for c, b in load_json(COMMANDS, {}).items() if b == box]:
            send_back(command)
        if stream(["distrobox", "rm", "--force", box], log) != 0 and exists(box):
            raise BoxError(f"{title(box)} couldn't be deleted.")
        if os.path.exists(terminal_entry(box)):
            os.unlink(terminal_entry(box))
        with changed_json(MADE) as made:
            made.pop(box, None)
        with changed_json(UPDATES_FILE) as status:
            for part in ("counts", "failed", "updates"):
                status.get(part, {}).pop(box, None)


# What someone asked for in a box, and not what came along with it
CHOSEN = {"deb": "apt-mark showmanual", "rpm": 'dnf -q repoquery --userinstalled --qf "%{name}\\n"'}


def chosen_packages(box, kind):
    code, out = capture(enter(box, "sh", "-c", CHOSEN[kind]), timeout=120)
    return {n for n in out.split() if re.fullmatch(r"[A-Za-z0-9][\w.+-]*", n)} if code == 0 else None


class Incomplete(BoxError):
    """A rebuild was undone because some of what's in the box couldn't be put
    back. missing: {package: the name people know it by}"""

    def __init__(self, box, missing):
        self.missing = missing
        super().__init__(f"The box is still as it was, because this couldn't be put back: {', '.join(missing.values())}.")


class Unreadable(BoxError):
    """What's installed in a box couldn't be found out, so nobody could say
    what a rebuild would lose. Nothing was changed."""

    def __init__(self, box):
        super().__init__(f"What's installed in {title(box)} couldn't be found out, so it wasn't rebuilt. "
                         "It's still as it was.")


def rebuild_box(box, log=print, without=(), unread=False):
    """Make a box again from scratch and put its apps back.

    The old one is only deleted once the new one has everything, so if this
    fails or is interrupted, nothing has changed. If something can't be put
    back, that's an Incomplete, unless it's in without: packages someone said
    they can do without. If what's in the box can't be read, as when it doesn't
    start any more, that's an Unreadable; with unread it's rebuilt all the
    same, and the old one stays next to it under another name. Returns the
    names of what's missing. The person's own files aren't in the box, so
    they're not touched.

    REBUILDS notes how far this is, so that what was interrupted is finished by
    what's written there, and not by what the boxes are called."""
    recipe = recipes().get(box)
    if not recipe or not recipe.get("kind"):
        raise BoxError("Only boxes that App Boxes made from Fedora, Debian, Ubuntu or a relative can be rebuilt.")
    with lock(box, log=log):
        finish_rebuild(box)
        if not exists(box):
            raise BoxError(f"There's no box called {box}. See: indomitusos-box list")
        kind, old = recipe.get("kind", "deb"), box + ASIDE
        if exists(old):
            raise BoxError(f"{title(box)} couldn't be rebuilt, because {old} is still there from the last time. "
                           f"To delete that one: podman rm --force {old}")
        apps = load_json(APPS_FILE, {}).get(box, {})
        log("Looking at what's installed…")
        say_progress(log, None, "setup", can_cancel=True)
        had = chosen_packages(box, kind)
        if had is None and not unread:
            raise Unreadable(box)
        capture(["podman", "stop", "--time", "10", box], timeout=60)
        with changed_json(REBUILDS) as going:
            going[box] = {"old": box_id(box), "apps": apps, "done": False}
        if capture(["podman", "rename", box, old], timeout=60)[0] != 0:
            finish_rebuild(box)
            raise BoxError(f"{title(box)} couldn't be rebuilt. It's still as it was.")
        missing = {}
        try:
            make_box(box, log)
            fresh = chosen_packages(box, kind)
            if fresh is None:
                raise BoxError("The new box doesn't say what's in it.")
            for app in apps.values():
                if isinstance(log, Job) and log.cancelled:
                    raise BoxError("Cancelled.")
                if app["kind"] == "launcher":
                    continue
                try:
                    _put_back(box, kind, app, log)
                except BoxError as e:
                    log(str(e))
                    missing[app["package"]] = app["name"]
            # Things installed in the box's own terminal, such as libraries
            for package in sorted((had or set()) - fresh - set(apps)):
                if isinstance(log, Job) and log.cancelled:
                    raise BoxError("Cancelled.")
                if manage(box, kind, "install", "-y", package, log=log) != 0:
                    missing[package] = package
            there = {path for path, _name in launchers_in(box)}
            for app in apps.values():
                if app["kind"] == "launcher" and app["source_launchers"][0] not in there:
                    missing[app["package"]] = app["name"]
            if set(missing) - set(without):
                raise Incomplete(box, missing)
            # From here on the new box stays.
            say_progress(log, None, "install", can_cancel=False)
            with changed_json(REBUILDS) as going:
                going[box].update(done=True, keep=had is None)
        except BaseException as e:
            log("Putting the old box back…")
            back = finish_rebuild(box)
            if isinstance(e, Incomplete) and back:
                raise
            if isinstance(e, BoxError):
                raise BoxError(f"{e} " + ("The box is still as it was." if back else
                                          f"The old box is still there, as {old}, and is put back the next time "
                                          "you sign in.")) from e
            raise
        if not finish_rebuild(box):
            log(f"The old box couldn't be deleted. That's tried again the next time you sign in ({old}).")
    with lock(box, log=log):
        for package in missing:
            forget_app(box, package)
        try:
            update_boxes([box], log)
        except BoxError as e:
            log(str(e))         # the daily check tries again
    return list(missing.values())


def _put_back(box, kind, app, log):
    kept = kept_file(box, app["package"], kind)
    if os.path.exists(kept):
        _install_file(box, kind, app["package"], kept, log)
    else:
        install_package(box, app["package"], log, asked=app.get("asked", ""))


def finish_rebuild(only=None):
    """Finish what a rebuild left behind when it failed or the computer was
    turned off: go back to the old box, or, if the new one was complete,
    delete the old one. Doing it again changes nothing. Leaves alone what's
    being rebuilt right now. Returns whether everything is finished."""
    finished = True
    if only is None:
        # From a version that didn't note anything: a box that's only there
        # under its other name gets its own back. Nothing is deleted.
        there, noted = {b["name"] for b in list_boxes(aside=True)}, load_json(REBUILDS, {})
        for name in [n[:-len(ASIDE)] for n in there if n.endswith(ASIDE)]:
            if name not in there and name not in noted:
                with lock(name, wait=False) as free:
                    if free:
                        capture(["podman", "rename", name + ASIDE, name], timeout=60)
    for name, note in load_json(REBUILDS, {}).items():
        if only not in (None, name):
            continue
        with lock(name, wait=False) as free:
            if not free:
                continue
            if not _finish(name, note):
                finished = False
                continue
            with changed_json(REBUILDS) as going:
                going.pop(name, None)
    return finished


def _finish(name, note):
    old = name + ASIDE
    try:
        there = {b["name"] for b in list_boxes(aside=True, sure=True)}
    except BoxError:
        return False
    if old not in there:        # it hadn't begun, or it's finished
        return True
    known = note.get("old")
    if known and box_id(old) != known:
        return False            # another box that's called that
    if note.get("done"):
        if not note.get("keep"):
            return discard(old)
        # Nobody knows what's in it, so that's for the person to say.
        return capture(["podman", "rename", old, free_name(f"{name}-old", there | set(recipes()))], timeout=60)[0] == 0
    if name in there and (known and box_id(name) == known or not discard(name)):
        return False
    if capture(["podman", "rename", old, name], timeout=60)[0] != 0:
        return False
    # What was noted about its apps goes back too.
    with changed_json(APPS_FILE) as noted:
        noted[name] = note.get("apps") or {}
    return True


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
class _Part(io.RawIOBase):
    """A part of an open file, read as if it were a file of its own."""

    def __init__(self, file, length):
        super().__init__()
        self.file, self.left = file, length

    def readable(self):
        return True

    def readinto(self, buffer):
        data = self.file.read(min(len(buffer), self.left))
        if not data and self.left and len(buffer):
            raise EOFError("the file ends too early")
        self.left -= len(data)
        buffer[:len(data)] = data
        return len(data)


# Far more than any real package has. Something that's made to unpack to
# terabytes stops here instead of filling the memory or keeping a core busy.
MOST_FILES, MOST_NAMES, MOST_SECONDS = 500_000, 100 << 20, 120


@contextlib.contextmanager
def _open_tar(name, part):
    """The archive as a stream: only a little of it is in memory at a time."""
    with contextlib.ExitStack() as after:
        if name.endswith(".zst"):
            p = subprocess.Popen(["zstd", "-dcq"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

            def feed():
                with contextlib.suppress(OSError, EOFError), p.stdin:
                    shutil.copyfileobj(part, p.stdin, 1 << 16)
            feeder = threading.Thread(target=feed, daemon=True)
            after.callback(feeder.join)
            after.callback(p.wait)
            after.callback(p.stdout.close)
            after.callback(p.kill)
            feeder.start()
            part = p.stdout
        elif name.endswith((".xz", ".lzma")):
            part = after.enter_context(lzma.LZMAFile(part))
        elif name.endswith(".gz"):
            part = after.enter_context(gzip.GzipFile(fileobj=part))
        elif name.endswith(".bz2"):
            part = after.enter_context(bz2.BZ2File(part))
        yield after.enter_context(tarfile.open(fileobj=part, mode="r|"))


def _members(tar):
    end, names = time.monotonic() + MOST_SECONDS, 0
    for count, member in enumerate(tar):
        names += len(member.name)
        if count > MOST_FILES or names > MOST_NAMES or time.monotonic() > end:
            raise BoxError("This package is too big to look into, so it can't be installed this way.")
        yield member
        tar.members = []        # tarfile would keep them all


def _deb_parts(path):
    """(name, file) of the archives in a .deb, one after the other"""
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
            if start + length > size:
                raise EOFError("the file ends too early")
            if name.startswith(("control.tar", "data.tar")):
                yield name, io.BufferedReader(_Part(f, length))
            f.seek(start + length + (length % 2))


def _read_deb(path):
    fields, key, files = {}, None, None
    for part, data in _deb_parts(path):
        with _open_tar(part, data) as tar:
            if part.startswith("data"):
                files = [m.name.lstrip(".") for m in _members(tar) if not m.isdir()]
                continue
            control = next(m for m in _members(tar) if os.path.basename(m.name) == "control")
            for line in tar.extractfile(control).read(1 << 20).decode("utf-8", "replace").splitlines():
                if line[:1] in (" ", "\t") and key:
                    fields[key] += "\n" + line.strip()
                elif ":" in line:
                    key, value = line.split(":", 1)
                    fields[key] = value.strip()
    if not fields or files is None:
        raise BoxError("This isn't a valid .deb package. It may not have downloaded completely.")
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


def kept_file(box, package, kind):
    return os.path.join(KEPT, box, f"{package}.{kind}")


def install_file(info, log=print):
    """Install a package file in the box for them and add it to the menu."""
    kind, package = info["kind"], info["package"]
    box = file_box(kind)
    with lock(box, log=log):
        ensure_box(box, log)
        # A copy in the home folder is visible in the box wherever the file was,
        # and is what a rebuild of the box installs again.
        kept = kept_file(box, package, kind)
        copy = f"{kept[:-4]}.new.{kind}"
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        try:
            shutil.copyfile(info["path"], copy)
            app = _install_file(box, kind, package, copy, log)
            os.replace(copy, kept)
        finally:
            if os.path.exists(copy):
                os.unlink(copy)
        return app


def _install_file(box, kind, package, path, log):
    log(f"Installing {package}…")
    say_progress(log, None, "prepare", can_cancel=True)
    if kind == "deb":
        # The names of new packages may have changed since the last install.
        manage(box, kind, "update", "-q", log=log)
        code = manage(box, kind, "install", "-y", "-q", "--allow-downgrades",
                      "-o", "APT::Sandbox::User=root", path, log=log)
    else:
        code = manage(box, kind, "install", "-y", "--setopt=localpkg_gpgcheck=False", path, log=log)
    if code != 0:
        raise BoxError(f"{package} didn't install. The details show what went wrong.")
    say_progress(log, 1, "install", can_cancel=False)
    return export_package(box, kind, package, log)


def install_package(box, package, log=print, asked=""):
    """Install a package from a box's own repositories and add it to the menu.
    Its updates arrive with the box's."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", package):
        raise BoxError("That isn't a valid package name.")
    kind = recipes().get(box, {}).get("kind", "deb")
    with lock(box, log=log):
        ensure_box(box, log)
        log(f"Installing {package}…")
        say_progress(log, None, "prepare", can_cancel=True)
        options = []
        if kind == "deb":
            manage(box, kind, "update", "-q", log=log)
            # Recommended packages include what gives Qt apps the system's look.
            options = ["-q", "-o", "APT::Install-Recommends=true"]
        if manage(box, kind, "install", "-y", *options, package, log=log) != 0:
            raise BoxError(f"{package} didn't install. The details show what went wrong.")
        say_progress(log, 1, "install", can_cancel=False)
        return export_package(box, kind, package, log, asked)


# ---------------------------------------------------------------------------
# Commands: typed in any terminal, run in the box that has them
# ---------------------------------------------------------------------------
# Where a program is in a box, read from where Podman keeps the box's files. That
# starts nothing and takes no time. A file can be in any of the box's layers, the
# last changes first; one that was deleted has a mark in its place. Arguments: how
# many boxes, each one's name and layers, and then the commands.
LOOK = r"""
count=$1; shift; boxes=
while [ "$count" -gt 0 ]; do boxes="$boxes$1 $2
"; shift 2; count=$((count - 1)); done
printf %s "$boxes" | while read -r box layers; do
    for command; do
        for place in usr/local/bin usr/bin usr/games; do
            IFS=:
            for layer in $layers; do
                file="$layer/$place/$command"
                if [ -L "$file" ] || { [ -f "$file" ] && [ -x "$file" ]; }; then
                    printf '=%s %s %s\n' "$box" "$command" "/$place/$command"; break 2
                fi
                [ -e "$file" ] && break
            done
        done
        unset IFS
    done
done"""


def look(commands):
    """{box: {command: its full name in there}} for every box, even one that's
    being rebuilt, or None if Podman didn't say."""
    code, out = capture(["podman", "ps", "--all", "--quiet", "--filter", "label=manager=distrobox"], timeout=30)
    if code != 0:
        return None
    code, out = capture(["podman", "inspect", "--type=container", *out.split()], timeout=30) if out.split() else (0, "[]")
    try:
        found = json.loads(out) if code == 0 else None
    except ValueError:
        found = None
    if found is None:
        return None
    where = {c["Name"]: (c.get("GraphDriver") or {}).get("Data") or {} for c in found}
    folders = [arg for name, data in where.items() for arg in
               (name, ":".join(filter(None, (data.get("UpperDir"), data.get("LowerDir")))))]
    # The files belong to the boxes' own users, which only Podman can become.
    code, out = capture(["podman", "unshare", "sh", "-c", LOOK, "sh", str(len(where)), *folders, *commands], timeout=60)
    if code != 0:
        return None
    result = {name: {} for name in where}
    for box, command, path in (line[1:].split() for line in out.splitlines() if re.fullmatch(r"=\S+ \S+ \S+", line)):
        result[box][command] = path
    return result


def having(command):
    """[(box, path)] of the boxes with this command, the likeliest first."""
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._+-]*", command) or STAYS.fullmatch(command):
        return []
    made_for = [n for n, r in recipes().items() if command in r.get("commands", [])]
    found = [(box, has[command]) for box, has in (look([command]) or {}).items()
             if command in has and not box.endswith(ASIDE)]
    return sorted(found, key=lambda f: (f[0] not in made_for, f[0] not in recipes(), f[0]))


def write_command(box, path):
    """Make a command in BIN_DIR that runs the box's one.

    Like distrobox-export's, with one difference: in another box it runs that
    box's own command, if there is one. All boxes share BIN_DIR, and gcc in one
    box shouldn't turn into the gcc of another."""
    mine = os.path.join(BIN_DIR, os.path.basename(path))
    name = shlex.quote(os.path.basename(path))
    os.makedirs(BIN_DIR, exist_ok=True)
    with open(mine + ".new", "w") as f:
        f.write(f"""#!/bin/sh
# distrobox_binary
# name: {box}
# Runs {os.path.basename(path)} in the app box "{box}". See: indomitusos-box commands
if [ -z "${{CONTAINER_ID}}" ]; then
    exec distrobox-enter -n {shlex.quote(box)} -- {shlex.quote(path)} "$@"
elif [ "${{CONTAINER_ID}}" = {shlex.quote(box)} ]; then
    exec {shlex.quote(path)} "$@"
fi
for folder in /usr/local/bin /usr/bin /bin /usr/games; do
    [ -x "${{folder}}"/{name} ] && exec "${{folder}}"/{name} "$@"
done
exec distrobox-host-exec {shlex.quote(mine)} "$@"
""")
    os.chmod(mine + ".new", 0o755)
    os.replace(mine + ".new", mine)
    return mine


def in_the_way(command, box):
    """Why a box's command can't be in BIN_DIR, or None."""
    path = os.path.join(BIN_DIR, command)
    owner = exported_from(path)
    if host_has(command):
        return "the system already has"
    if owner is not None and owner != box:
        return f"your {title(owner)} box already provides"
    if owner is None and os.path.lexists(path):
        return "you already have your own"
    return None


def bring(command, box=None):
    """Make a box's command work in every terminal and for every program.
    Returns the file that runs it."""
    found = dict(having(command))
    if not found or (box and box not in found):
        raise BoxError(f"{command} isn't in {'any of your boxes' if not box else f'your {title(box)} box'}, "
                       "or can only be used inside it.")
    box = box or next(iter(found))
    before = exported_from(os.path.join(BIN_DIR, command))
    if before and before != box and load_json(COMMANDS, {}).get(command) == before:
        send_back(command)      # someone chose the other box before, and now this one
    why = in_the_way(command, box)
    if why:
        raise BoxError(f"Not added, because {why}: {command}. "
                       f"To run this one: indomitusos-box run {box} {command}")
    with changed_json(COMMANDS) as commands:
        commands[command] = box
    return write_command(box, found[box])


def send_back(command):
    """Only in its box again"""
    with changed_json(COMMANDS) as commands:
        box = commands.pop(command, None)
    # A package that was installed through this program may still provide it.
    if box and not any(command in app["commands"] for app in load_json(APPS_FILE, {}).get(box, {}).values()):
        for path in (os.path.join(BIN_DIR, command), os.path.join(SET_ASIDE, command)):
            if exported_from(path) == box:
                os.unlink(path)
    return box


def box_commands():
    """{command: box} of everything in BIN_DIR that runs in a box"""
    found = {name: exported_from(os.path.join(BIN_DIR, name)) for name in
             (os.listdir(BIN_DIR) if os.path.isdir(BIN_DIR) else [])}
    return {name: box for name, box in found.items() if box}


def bring_all(box, log=print):
    """The commands a ready-made box is for (see boxes.json), so that editors
    and other programs find them too. Those someone sent back stay in the box."""
    wanted = [c for c in recipes().get(box, {}).get("commands", []) if c not in load_json(CONFIG, {}).get("sent_back", [])]
    has = (look(wanted) or {}).get(box, {}) if wanted else {}
    new = []
    for command, path in has.items():
        if not in_the_way(command, box) and exported_from(os.path.join(BIN_DIR, command)) is None:
            with changed_json(COMMANDS) as commands:
                commands[command] = box
            write_command(box, path)
            new.append(command)
    if new:
        log("New commands: " + ", ".join(new))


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
    finish_rebuild()
    moved = []
    for apps in load_json(APPS_FILE, {}).values():
        for name in (n for app in apps.values() for n in app["launchers"]):
            if os.path.exists(os.path.join(LAUNCHERS, name)):
                tidy_launcher(os.path.join(LAUNCHERS, name))
    brought = load_json(COMMANDS, {})
    there = look(brought) if brought else None
    for command, box in brought.items():
        # Uninstalled in the box's own terminal, or the box is gone (and isn't
        # being rebuilt right now)
        if there is not None and box + ASIDE not in there and command not in there.get(box, {}):
            send_back(command)
    provided = [c for apps in load_json(APPS_FILE, {}).values() for app in apps.values() for c in app["commands"]]
    for command in dict.fromkeys([*provided, *load_json(COMMANDS, {})]):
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
        why = in_the_way(name, box)
        if why:
            taken.setdefault(why, []).append(name)
        else:
            free.append(c)
    commands = free

    script = "".join(f"distrobox-export --app {shlex.quote(f)} --export-label none\n" for f in launchers)
    for c in commands:
        write_command(box, c)
    said = []
    if script:
        stream(enter(box, "sh", "-c", script), said.append)

    app = {"package": package, "version": installed_version(box, kind, package) or "", "kind": kind,
           "source_launchers": launchers, "launchers": [], "commands": [], "name": package}
    if asked and asked != package:
        app["asked"] = asked
    for f in launchers:
        name = f"{box}-{os.path.basename(f)}"
        if os.path.exists(os.path.join(LAUNCHERS, name)):
            app["launchers"].append(name)
            app["name"] = tidy_launcher(os.path.join(LAUNCHERS, name)) or app["name"]
    app["commands"] = [os.path.basename(c) for c in commands
                       if exported_from(f"{BIN_DIR}/{os.path.basename(c)}") == box]
    with changed_json(APPS_FILE) as apps:
        apps.setdefault(box, {})[package] = app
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


def launchers_in(box):
    """[(file, name)] of the apps in a box that could be in the menu."""
    script = r"""for f in /usr/share/applications/*.desktop; do
        [ -r "$f" ] && ! grep -qiE '^(NoDisplay|Hidden)=true' "$f" &&
        n="$(sed -n '/^\[Desktop Entry\]/,/^\[/s/^Name=//p' "$f" | head -n 1)" && printf '=%s\t%s\n' "$f" "$n"
    done; exit 0"""
    code, out = capture(enter(box, "sh", "-c", script), timeout=300)
    if code != 0:
        raise BoxError(f"{title(box)} couldn't be opened.")
    found = [line[1:].split("\t", 1) for line in out.splitlines() if line.startswith("=/") and "\t" in line]
    return sorted(((path, name or os.path.basename(path)) for path, name in found), key=lambda a: a[1].lower())


def addable_launchers(box):
    """launchers_in() without those that are in the menu already."""
    have = {f for app in load_json(APPS_FILE, {}).get(box, {}).values() for f in app["source_launchers"]}
    return [found for found in launchers_in(box) if found[0] not in have]


def add_launcher(box, path, log=print):
    """Put an app in the menu that was installed in the box's own terminal."""
    stem = os.path.basename(path)
    if not re.fullmatch(r"/usr/share/applications/[^/]+\.desktop", path):
        raise BoxError("That isn't an app in the box.")
    with lock(box, log=log):
        stream(enter(box, "distrobox-export", "--app", path, "--export-label", "none"), log)
        mine = os.path.join(LAUNCHERS, f"{box}-{stem}")
        if not os.path.exists(mine):
            raise BoxError(f"{stem[:-len('.desktop')]} couldn't be added to the menu.")
        app = {"package": stem, "version": "", "kind": "launcher", "source_launchers": [path],
               "launchers": [f"{box}-{stem}"], "commands": [], "name": tidy_launcher(mine) or stem}
        with changed_json(APPS_FILE) as apps:
            apps.setdefault(box, {})[stem] = app
        log(f"{app['name']} is in the menu.")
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
    with changed_json(APPS_FILE) as apps:
        app = apps.get(box, {}).pop(package, None)
    if not app:
        return
    if app["source_launchers"]:
        script = "".join(f"distrobox-export --app {shlex.quote(f)} --delete\n" for f in app["source_launchers"])
        capture(enter(box, "sh", "-c", script), timeout=300)   # also removes the icons
    for path in [os.path.join(LAUNCHERS, n) for n in app["launchers"]]:
        if os.path.exists(path):
            os.unlink(path)
    if app["commands"]:
        with changed_json(COMMANDS) as commands:
            for command in [c for c in app["commands"] if commands.get(c) == box]:
                del commands[command]
    for path in [os.path.join(folder, c) for folder in (BIN_DIR, SET_ASIDE) for c in app["commands"]]:
        if exported_from(path) == box:
            os.unlink(path)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(kept_file(box, package, app["kind"]))


def remove_app(box, package, log=print):
    with lock(box, log=log):
        app = load_json(APPS_FILE, {}).get(box, {}).get(package)
        kind = app["kind"] if app else recipes().get(box, {}).get("kind", "deb")
        say_progress(log, None, "remove", can_cancel=False)
        forget_app(box, package)
        if kind == "launcher":      # someone else's work installed it, so it's only out of the menu
            return
        if manage(box, kind, "remove", "-y", *(["--autoremove"] if kind == "deb" else []), package, log=log) != 0:
            raise BoxError(f"{package} couldn't be removed.")


# ---------------------------------------------------------------------------
# Updates
# ---------------------------------------------------------------------------
def config():
    return load_json(CONFIG, {})


def set_config(**values):
    save_json(CONFIG, {**config(), **values})


# One line for each update: the package's name and its new version
LIST_UPDATES = r"""
if command -v apt-get >/dev/null; then
    # Without Error-Mode, apt reports success even if it couldn't download.
    sudo apt-get update -qq -o APT::Update::Error-Mode=any >/dev/null 2>&1 || exit 1
    apt-get -s upgrade --with-new-pkgs 2>/dev/null |
        sed -nE 's/^Inst ([^ ]+) (\[[^]]*\] )?\(([^ ]+).*/=\1 \3/p'
elif command -v dnf >/dev/null; then
    out="$(sudo dnf -q check-upgrade --refresh 2>/dev/null)"; code=$?
    [ "$code" = 0 ] || [ "$code" = 100 ] || exit 1
    printf '%s\n' "$out" | awk '/^Obsoleting/ {exit} NF==3 && $1 ~ /\./ {sub(/\.[^.]*$/, "", $1); print "=" $1, $2}'
elif command -v pacman >/dev/null; then
    # Into a list of its own: refreshing Arch's without updating everything
    # would break the next install.
    db="$(mktemp -d)" && trap 'sudo rm -rf "$db"' EXIT && ln -s /var/lib/pacman/local "$db/local" || exit 1
    sudo pacman -Sy --dbpath "$db" --logfile /dev/null --disable-sandbox >/dev/null 2>&1 ||
        sudo pacman -Sy --dbpath "$db" --logfile /dev/null >/dev/null 2>&1 || exit 1
    pacman -Qu --dbpath "$db" 2>/dev/null | awk '$3 == "->" && !/\[ignored\]/ {print "=" $1, $4}'
elif command -v zypper >/dev/null; then
    sudo zypper --non-interactive refresh >/dev/null 2>&1 || exit 1
    zypper --non-interactive --quiet list-updates 2>/dev/null |
        awk -F'|' '$1 ~ /^ *v/ {gsub(/ /, ""); print "=" $3, $5}'
else
    exit 3      # no way to tell
fi
exit 0
"""


def _while_running(box, action):
    """Do action(), then stop the box again if it wasn't running before and
    nobody has opened anything in it since."""
    was_running = any(b["name"] == box and b["state"] == "running" for b in list_boxes())
    try:
        return action()
    finally:
        if not was_running and capture(["podman", "inspect", "--type=container", "--format={{len .ExecIDs}}",
                                        box], timeout=30)[1].strip() in ("", "0"):
            capture(["distrobox", "stop", "--yes", box], timeout=120)


def update_status():
    """{"counts": {box: updates}, "failed": {box: checks failed in a row},
    "updates": {box: [[package, new version]]}, "checked": time of the last check}"""
    status = load_json(UPDATES_FILE, {})
    return {"counts": {}, "failed": {}, "updates": {}, "checked": 0, **status}


UNKNOWN = object()


def _list_updates(box):
    """[[package, new version]], None if that couldn't be found out, or
    UNKNOWN if there's no way to for this kind of box."""
    code, out = capture(enter(box, "sh", "-c", LIST_UPDATES), timeout=900)
    if code == 3:
        return UNKNOWN
    if code != 0:
        return None
    found = [line[1:].split() for line in out.splitlines() if re.fullmatch(r"=\S+ \S+", line)]
    script = extra_script(box)
    if script:
        code, out = capture(enter(box, "sh", "-c", script, "extra", "--check"), timeout=300)
        if code != 0 or out.strip() not in ("0", "1"):
            return None
        if out.strip() == "1":
            found.append([recipes()[box].get("extra_title", "extra"), ""])
    return found


def check_updates():
    """Look for updates in every box that's in use. Returns update_status().

    A box that can't be checked keeps its last count and is listed as failed,
    so it's never mistaken for an up-to-date one."""
    before = update_status()
    counts, failed, updates = {}, {}, {}
    try:
        present = list_boxes(sure=True)
    except BoxError as e:
        # Not the same as having no boxes: what was known stays, and isn't new.
        # The next time that works, this is gone.
        print(e, file=sys.stderr)
        with changed_json(UPDATES_FILE) as saved:
            saved["unsure"] = True
        return {**before, "unsure": True}
    for box in present:
        if box["state"] == "created":   # never opened, so not set up yet
            continue
        name = box["name"]
        with lock(name, wait=False) as free:
            if free:
                found = _while_running(name, lambda n=name: _list_updates(n))
            else:       # it's being changed right now, so what was known has to do
                for now, known in ((counts, "counts"), (updates, "updates"), (failed, "failed")):
                    if name in before[known]:
                        now[name] = before[known][name]
                continue
        if found is UNKNOWN:
            continue
        if found is None:
            failed[name] = before["failed"].get(name, 0) + 1
            if name in before["counts"]:
                counts[name], updates[name] = before["counts"][name], before["updates"].get(name, [])
        else:
            counts[name], updates[name] = len(found), found
    status = {"counts": counts, "failed": failed, "updates": updates, "checked": int(time.time()),
              "titles": {name: title(name) for name in counts}}     # for the update icon
    with changed_json(UPDATES_FILE) as saved:
        saved.clear()
        saved.update(status)
    return status


def _update(box, log):
    kind = recipes().get(box, {}).get("kind")
    say_progress(log, None, "prepare", can_cancel=True)
    if not kind:        # a box someone made themselves
        return stream(["distrobox", "upgrade", box], log) == 0
    if kind == "deb":
        # Without Error-Mode, apt reports success even if it couldn't download,
        # and then an old list makes it look as if there's nothing to update.
        if manage(box, kind, "update", "-q", "-o", "APT::Update::Error-Mode=any", log=log) != 0:
            log("Couldn't get the newest list of packages.")
            return False
        code = manage(box, kind, "upgrade", "--with-new-pkgs", "-y", "-q",
                      "-o", "Dpkg::Options::=--force-confold", log=log)
    else:
        code = manage(box, kind, "upgrade", "--refresh", "-y", log=log)
    if code != 0 or run_extra(box, log) != 0:
        return False
    if recipes()[box].get("setup") and stream(enter(box, "sh", "-c", recipes()[box]["setup"]), log) != 0:
        log("The box is up to date, but its setup couldn't be finished.")
    say_progress(log, 1, "install", can_cancel=False)
    add_graphics(box, log)
    refresh_apps(box, kind, log)
    bring_all(box, log)
    return True


def refresh_apps(box, kind, log=print):
    """Note the new versions of a box's apps after an update, and make the menu
    entries of those that changed again."""
    apps = {p: a for p, a in load_json(APPS_FILE, {}).get(box, {}).items() if a["kind"] != "launcher"}
    if not apps:
        return
    query = ["dpkg-query", "-W", "-f", "${Package} ${Version}\\n"] if kind == "deb" \
        else ["rpm", "-q", "--qf", "%{NAME} %{VERSION}-%{RELEASE}\\n"]
    out = capture(enter(box, *query, *apps), timeout=300)[1]
    now = dict(line.split() for line in out.splitlines() if len(line.split()) == 2)
    for package, app in apps.items():
        if now.get(package, app["version"]) != app["version"]:
            export_package(box, kind, package, lambda _line: None, app.get("asked", ""))
            log(f"{app['name']} is now version {now[package]}.")


def update_boxes(names=None, log=print):
    failed = []
    for name in names or [b["name"] for b in list_boxes() if b["state"] != "created"]:
        if isinstance(log, Job) and log.cancelled:
            raise BoxError("Cancelled.")
        log(f"Updating {title(name)}…")
        with lock(name, log=log):
            if not _while_running(name, lambda n=name: _update(n, log)):
                failed.append(title(name))
                continue
            with changed_json(UPDATES_FILE) as status:
                status.setdefault("counts", {})[name] = 0
                status.setdefault("updates", {})[name] = []
                status.setdefault("failed", {}).pop(name, None)
    if failed:
        raise BoxError("Couldn't update: " + ", ".join(failed))
