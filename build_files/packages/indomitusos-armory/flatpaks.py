# Armory: installing, updating and removing Flatpaks, with progress, through
# Flatpak's own library.
# SPDX-License-Identifier: GPL-3.0-or-later
import configparser
import os

import gi

gi.require_version("Flatpak", "1.0")
from gi.repository import Flatpak, Gio, GLib  # noqa: E402

import boxes  # noqa: E402
import catalog  # noqa: E402


def installation(where="system"):
    # Another place can be used for tests.
    folder = os.environ.get("INDOMITUSOS_FLATPAK_INSTALL")
    if folder:
        return Flatpak.Installation.new_for_path(Gio.File.new_for_path(folder), True, None)
    return Flatpak.Installation.new_user(None) if where == "user" else Flatpak.Installation.new_system(None)


def _places():
    """The installations that can be used: the system's, and the user's if it has one."""
    if os.environ.get("INDOMITUSOS_FLATPAK_INSTALL"):
        return ["system"]
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return ["system"] + (["user"] if os.path.isdir(os.path.join(data, "flatpak", "repo")) else [])


def updates():
    """[{where, ref, id, name, version, app}] for everything with an update."""
    found = []
    for where in _places():
        place = installation(where)
        for ref in place.list_installed_refs_for_update(None):
            found.append({"where": where, "ref": ref.format_ref(), "id": ref.get_name(),
                          "name": ref.get_appdata_name() or ref.get_name(),
                          "version": ref.get_appdata_version() or "",
                          "app": ref.get_kind() == Flatpak.RefKind.APP})
    return found


def _app_ref(app_id, branch=None):
    return f"app/{app_id}/{Flatpak.get_default_arch()}/{branch or 'stable'}"


def _run(where, log, prepare, wrong):
    """Do a transaction. prepare(transaction, installation) says what's in it."""
    job = log if isinstance(log, boxes.Job) else None
    stop = Gio.Cancellable()
    if job:
        job.stoppers.append(stop.cancel)
        job.progress(None, "prepare", can_cancel=True)
    state = {"weights": {}, "done": 0, "now": 0, "total": 1}
    problems = []

    def ready(transaction):
        for op in transaction.get_operations():
            # Something with nothing to download still takes a moment.
            size = max(op.get_download_size(), 1 << 20)
            state["weights"][op.get_ref()] = size
        state["total"] = sum(state["weights"].values()) or 1
        return True

    def new_operation(_transaction, op, progress):
        removing = op.get_operation_type() == Flatpak.TransactionOperationType.UNINSTALL
        log(("Removing " if removing else "Getting ") + op.get_ref().split("/")[1])
        state["done"] += state["now"]       # the one before it is finished
        weight = state["now"] = state["weights"].get(op.get_ref(), 0)

        def changed(progress):
            if job:
                job.progress(min((state["done"] + weight * progress.get_progress() / 100) / state["total"], 1),
                             "remove" if removing else "download")
        progress.set_update_frequency(200)
        progress.connect("changed", changed)

    def operation_error(_transaction, op, error, _details):
        if error.matches(Flatpak.Error.quark(), Flatpak.Error.SKIPPED):
            return True
        name = op.get_ref().split("/")[1]
        log(f"{name}: {error.message}")
        problems.append(name)
        # What needs this one is skipped, and the others carry on.
        return not stop.is_cancelled()

    try:
        place = installation(where)
        transaction = Flatpak.Transaction.new_for_installation(place, stop)
        transaction.add_default_dependency_sources()    # as when a user's own app needs a system runtime
        transaction.connect("ready", ready)
        transaction.connect("new-operation", new_operation)
        transaction.connect("operation-error", operation_error)
        if prepare(transaction, place) is False:
            return
        transaction.run(stop)
    except GLib.Error as e:
        if stop.is_cancelled():
            raise boxes.BoxError("Cancelled.") from e
        log(e.message)
        raise boxes.BoxError(wrong) from e
    finally:
        if job:
            job.stoppers.remove(stop.cancel)
    if problems:
        raise boxes.BoxError(wrong)
    if job:
        job.progress(1, can_cancel=False)


def install(where, remote, url, app_id, log, wrong, replace=False):
    """From this source and no other: if its address isn't the one that the
    app's page showed, nothing is installed. replace: also if it's installed
    already, from another source"""
    def prepare(transaction, place):
        if not catalog.same_place(place.get_remote_by_name(remote, None).get_url() or "", url):
            raise boxes.BoxError(f"{remote} isn't the source it was when the list of apps was read. Get the newest list, "
                                 "and try again.")
        transaction.set_reinstall(replace)
        try:
            transaction.add_install(remote, _app_ref(app_id), None)
        except GLib.Error as e:
            if e.matches(Flatpak.Error.quark(), Flatpak.Error.ALREADY_INSTALLED):
                return False
            raise
        return True
    _run(where, log, prepare, wrong)


def update(refs, log, wrong):
    """refs: the ones to update, as updates() gives them."""
    failed = None
    for where in ("system", "user"):
        mine = [r["ref"] for r in refs if r["where"] == where]
        if mine:
            try:
                _run(where, log, lambda t, _p, m=mine: all(t.add_update(ref, None, None) for ref in m), wrong)
            except boxes.BoxError as e:
                failed = e
                if isinstance(log, boxes.Job) and log.cancelled:
                    break
    if failed:
        raise failed


def remove(app_id, where, log, wrong):
    def prepare(transaction, place):
        ref = place.get_current_installed_app(app_id, None)
        return transaction.add_uninstall(ref.format_ref())
    _run(where, log, prepare, wrong)


def read_flatpakref(path):
    """What a .flatpakref file offers: (app ID, address of its repository)."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        with open(path, encoding="utf-8") as f:
            parser.read_string(f.read(1 << 20))
        group = parser["Flatpak Ref"]
        if group.get("IsRuntime", "false").lower() == "true":
            return None
        return group["Name"].strip(), group["Url"].strip()
    except (OSError, UnicodeDecodeError, configparser.Error, KeyError):
        return None
