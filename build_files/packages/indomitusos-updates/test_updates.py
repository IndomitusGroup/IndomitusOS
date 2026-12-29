#!/usr/bin/python3
# Tests for the update checker, the notifier and the icon's texts. Run in
# every build. SPDX-License-Identifier: GPL-3.0-or-later
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
HERE = os.environ.get("INDOMITUSOS_UPDATES_SOURCE", os.path.dirname(os.path.abspath(__file__)))
A, B, C, D = ("sha256:" + x * 64 for x in "abcd")
DAY = 86400


def module(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), f"{HERE}/{name}")
    found = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(found)
    return found


checker, notifier, icon = (module(f"indomitusos-update-{n}") for n in ("check", "notifier", "icon"))


class Checker(unittest.TestCase):
    """A made-up computer that runs version A."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        checker.OUT = f"{self.folder}/run/updates.json"
        checker.KEPT = f"{self.folder}/kept.json"
        checker.CONF, checker.OWN_NOTICES = f"{self.folder}/conf", f"{self.folder}/notices"
        checker.CHANGES = [f"{self.folder}/deploy"]
        self.booted, self.staged, self.newest = A, None, A
        self.online, self.fixes, self.apps, self.ran, self.can_download = True, {}, 0, [], True
        self.mute, self.no_status = set(), False         # versions whose fixes can't be read
        self.gone = None                                 # an app that was removed
        self.no_flatpak, self.changed = False, set()     # which were changed with rpm-ostree
        checker.run, checker.bootc = self.run_, self.bootc
        checker.print = lambda *_a, **_k: None
        checker.log = lambda _t: None
        os.environ["INDOMITUSOS_SETTLE"] = "0"

    def bootc(self, *args):
        self.ran.append(" ".join(args))
        def entry(slot, digest):
            # As in bootc: what a changed system runs, it doesn't say.
            return digest and {"image": None if slot in self.changed else {"imageDigest": digest},
                               "incompatible": slot in self.changed}
        if args[0] == "status" and self.no_status:
            return 1, "", "timeout"
        if args[0] == "status":
            return 0, json.dumps({"spec": {"image": {"image": "ghcr.io/x/y:latest"}},
                                  "status": {"booted": entry("booted", self.booted), "staged": entry("staged", self.staged)}}), ""
        if not self.online:
            return 1, "", "no route to host"
        if self.changed:
            return 1, "", "error: Upgrading: Deployment contains local rpm-ostree modifications; cannot upgrade via bootc."
        if args == ("upgrade", "--check"):
            return (0, f"Update available for: x\n  Digest: {self.newest}\n", "") if self.newest != self.booted \
                else (0, "No changes in: x\n", "")
        if not self.can_download:
            return 1, "", "connection lost"
        self.staged = self.newest
        return 0, "", ""

    def run_(self, *cmd, timeout=None):
        self.ran.append(" ".join(cmd))
        if cmd[-1] == "--installed":
            return 0, json.dumps({f"app/{n}": "old" if n < self.apps else "new" for n in range(9) if n != self.gone}), ""
        if cmd[-1] == "--flatpaks":
            if self.no_flatpak or not self.online:
                return 1, "", "broken"
            return 0, json.dumps([{"ref": f"app/{n}", "id": f"org.{n}", "name": f"App {n}", "app": True, "commit": "old"}
                                  for n in range(self.apps)]), ""
        if cmd[0] == "flatpak":
            self.apps = 0
            return 0, "", ""
        if cmd[0] == "skopeo" and cmd[3].split("@")[1] in self.mute:
            return 1, "", "timeout"
        if cmd[0] == "skopeo":
            label = json.dumps([{"id": k, "why": v} for k, v in self.fixes.get(cmd[3].split("@")[1], {}).items()])
            return (0, json.dumps({"config": {"Labels": {checker.LABEL: label}}}), "") if self.online else (1, "", "offline")
        return 0, "u 4\n", ""

    def go(self, *args):
        sys.argv = ["check", *args]
        code = checker.main()
        return code, checker.previous()

    def expect(self, args, code, system, update="", **more):
        got, status = self.go(*args)
        self.assertEqual((got, status["system"], status["update"]), (code, system, update))
        for key, value in more.items():
            self.assertEqual(status[key], value, key)
        return status

    def test_normal_life(self):
        self.expect([], 0, "none")
        self.newest, self.apps = B, 3
        self.expect([], 0, "available", B, flatpak_updates=3)
        self.assertNotIn("upgrade --quiet", self.ran)
        self.expect(["--download"], 0, "staged", B, flatpak_updates=3)
        # A newer one that isn't urgent doesn't replace the downloaded one
        self.newest = C
        self.expect([], 0, "staged", B)
        self.newest, self.fixes = D, {D: {"x": "Fixes a hole."}}
        self.expect([], 0, "available", D, urgent=[{"id": "x", "why": "Fixes a hole."}])
        self.expect(["--download"], 0, "staged", D)

    def test_offline(self):
        self.online = False
        self.expect([], 1, "error", checked=0)
        self.online, self.newest, self.apps, self.fixes = True, B, 2, {B: {"x": "Y."}}
        before = self.expect([], 0, "available", B)
        self.online = False
        # What was found before is still there
        self.expect([], 1, "available", B, checked=before["checked"], urgent=before["urgent"], flatpak_updates=2)
        self.expect(["--download"], 1, "available", B)
        # ... but not after restarting into it
        self.booted = B
        self.expect([], 1, "error")

    def test_download_fails(self):
        self.newest, self.can_download = B, False
        self.expect(["--download"], 1, "available", B)
        self.can_download = True
        self.expect(["--download"], 0, "staged", B)

    def asked_servers(self):
        return [c for c in self.ran if c.startswith(("skopeo", "upgrade"))]

    def test_urgent_fix_newer_than_the_download(self):
        """B is downloaded; only C has the urgent fix, and can't be downloaded."""
        fix = [{"id": "x", "why": "Fixes a hole."}]
        self.staged, self.newest, self.fixes, self.can_download = B, C, {C: {"x": "Fixes a hole."}}, False
        self.expect([], 0, "available", C, urgent=fix, staged=B, newest=C)
        self.ran.clear()
        self.expect(["--refresh"], 0, "available", C, urgent=fix)
        self.assertEqual(self.asked_servers(), [])
        self.expect(["--download"], 1, "available", C, urgent=fix)
        self.online = False
        self.expect([], 1, "available", C, urgent=fix)
        # Restarted into B, and /run is empty: still without a connection
        self.booted, self.staged = B, None
        os.unlink(checker.OUT)
        self.expect(["--if-due"], 0, "available", C, urgent=fix, checked=0)
        self.online = self.can_download = True
        self.expect(["--download"], 0, "staged", C, urgent=fix)
        self.booted, self.staged = C, None
        with open(checker.OWN_NOTICES, "w") as f:
            json.dump(fix, f)
        self.expect([], 0, "none", urgent=[])

    def test_failed_download_of_something_newer(self):
        """Not urgent, but whoever asked for it has to hear that it failed."""
        self.staged, self.newest, self.can_download = B, C, False
        self.expect(["--download"], 1, "staged", B, urgent=[])

    def test_unknown_download(self):
        """Something newer was downloaded by hand, and nobody can say what it fixes."""
        fix = [{"id": "x", "why": "Fixes a hole."}]
        self.newest, self.fixes = B, {B: {"x": "Fixes a hole."}}
        self.expect([], 0, "available", B, urgent=fix)
        self.staged = C
        self.expect(["--refresh"], 0, "staged", C, urgent=fix, recheck=True)
        self.newest, self.fixes = C, {C: {"x": "Fixes a hole."}}
        self.ran.clear()
        self.expect(["--if-due"], 0, "staged", C, urgent=fix, recheck=False)    # though it just looked
        self.assertIn("upgrade --check", self.ran)

    def test_flatpaks_fail(self):
        self.no_flatpak = True
        status = self.expect([], 0, "none", flatpak_updates=None, flatpak_checked=0)
        self.assertTrue(status["checked"])
        self.no_flatpak, self.apps = False, 2
        good = self.expect([], 0, "none", flatpak_updates=2)
        self.no_flatpak = True
        self.expect([], 0, "none", flatpak_updates=2, flatpak_checked=good["flatpak_checked"])

    def test_changed_system(self):
        """Someone used rpm-ostree install: bootc says no until that's undone."""
        self.newest = B
        self.expect([], 0, "available", B)
        self.changed = {"booted"}
        self.ran.clear()
        checked = checker.previous()["checked"]
        for how, code in (("--refresh", 0), ("--if-due", 0), ("", 0), ("--download", 1)):
            status = self.expect([how] if how else [], code, "blocked", "", urgent=[], checked=checked)
        self.assertNotIn("upgrade --check", self.ran)
        self.assertEqual(status["newest"], B)
        self.ran.clear()
        checker.save({**status, "checked": 0})
        self.go("--if-due")
        self.assertEqual(self.ran, [])                      # not every hour
        self.staged = A                                     # rpm-ostree reset
        self.expect(["--refresh"], 0, "unblocking")
        self.staged, self.changed = B, {"staged"}           # changed, but not restarted yet
        self.expect(["--refresh"], 0, "blocked")
        self.staged, self.changed = None, set()
        self.expect(["--refresh"], 0, "available", B, recheck=True)
        self.newest = A
        self.expect(["--if-due"], 0, "none", recheck=False)

    def test_automatic(self):
        with open(checker.CONF, "w") as f:
            f.write("AUTO_DOWNLOAD=yes\n")
        self.newest, self.apps = B, 3
        self.expect([], 0, "staged", B, flatpak_updates=0)

    def test_if_due(self):
        self.expect(["--if-due"], 0, "none")
        self.ran.clear()
        self.go("--if-due")
        self.assertEqual(self.ran, [])                      # just checked
        status = checker.previous()
        for checked in (time.time() - 6 * 3600, time.time() + DAY):     # six hours ago; a clock that was wrong
            checker.save({**status, "checked": checked})
            self.ran.clear()
            self.go("--if-due")
            self.assertIn("upgrade --check", self.ran)
        # Offline isn't a failure of the timer's service, and it's tried again next time
        checker.save({**status, "checked": time.time() - 7 * 3600})
        self.online = False
        self.assertEqual(self.go("--if-due")[0], 0)
        self.ran.clear()
        self.go("--if-due")
        self.assertIn("upgrade --check", self.ran)

    def test_refresh(self):
        # Before the first check
        self.expect(["--refresh"], 0, "unknown", checked=0)
        self.staged = B
        self.expect(["--refresh"], 0, "staged", B, checked=0)
        self.staged, self.newest, self.apps = None, B, 3
        before = self.expect([], 0, "available", B)
        # Someone ran bootc upgrade and flatpak update
        self.staged, self.apps, self.online = B, 0, False
        self.expect(["--refresh"], 0, "staged", B, flatpak_updates=0, checked=before["checked"])
        self.staged = None
        self.expect(["--refresh"], 0, "available", B)
        # One is updated and one removed in Armory, and the connection is gone:
        # those aren't listed any more, and the others still are
        self.online, self.apps = True, 3
        self.go()
        self.online, self.apps, self.gone = False, 2, 0
        status = self.expect(["--refresh"], 0, "available", B, flatpak_updates=1)
        self.assertEqual([a["name"] for a in status["flatpak_apps"]], ["App 1"])
        # With a connection, what an app is missing is found, too
        self.online, self.apps = True, 0
        self.expect(["--refresh"], 0, "available", B, flatpak_updates=0, flatpak_apps=[])
        self.online = False
        # Nothing changed: the file isn't touched
        os.utime(checker.OUT, (1, 1))
        self.go("--refresh")
        self.assertEqual(os.stat(checker.OUT).st_mtime, 1)

    def test_changes_while_refreshing(self):
        with open(checker.CHANGES[0], "w"):
            pass
        real, count = checker.refresh, []

        def busy():
            count.append(1)
            real()
            if len(count) < 3:
                os.utime(checker.CHANGES[0], (len(count), len(count)))
        checker.refresh = busy
        self.addCleanup(setattr, checker, "refresh", real)
        self.go("--refresh")
        self.assertEqual(len(count), 3)


    def test_whose_fix(self):
        """A runs, B is downloaded, C is the newest and has an urgent fix."""
        fix = [{"id": "x", "why": "Fixes a hole."}]
        self.staged, self.newest, self.fixes = B, C, {C: {"x": "Fixes a hole."}}
        self.mute = {B}
        status = self.expect([], 0, "staged", B, urgent=fix, urgent_fix="unsure", recheck=True)
        notice = notifier.decide(status, {}, time.time())
        self.assertIn("couldn't be found out", notice["body"])
        self.assertNotIn("Restart to use it", icon.understand(status, {}, time.time())[1][0])
        # Asked again within the hour, and then it's clear
        self.mute = set()
        self.expect(["--if-due"], 0, "available", C, urgent=fix, urgent_fix="download", recheck=False)
        # Restarted into B, which didn't have it
        self.booted, self.staged = B, None
        self.expect(["--refresh"], 0, "available", C, urgent=fix, urgent_fix="download")
        self.expect(["--download"], 0, "staged", C, urgent=fix, urgent_fix="restart")
        self.assertIn("starts working when you restart", notifier.decide(checker.previous(), {}, time.time())["body"])

    def test_newest_unreadable(self):
        self.staged, self.newest, self.fixes = B, C, {C: {"x": "Fixes a hole."}}
        self.mute = {C}
        self.expect([], 0, "staged", B, urgent=[], urgent_fix="", recheck=True)
        self.mute = set()
        self.expect(["--if-due"], 0, "available", C, urgent_fix="download", recheck=False)

    def test_bootc_fails(self):
        """What was known before still is, but what runs now isn't an update."""
        good = self.expect([], 0, "none")
        self.no_status = True
        self.expect(["--refresh"], 0, "none", recheck=True, booted=A, checked=good["checked"])
        self.expect([], 1, "error", checked=good["checked"], recheck=True)
        self.no_status, self.newest = False, B
        self.expect(["--if-due"], 0, "available", B, recheck=False)
        self.no_status = True
        for how in (["--refresh"], []):
            self.expect(how, 1 if not how else 0, "available", B, booted=A)
        os.unlink(checker.OUT)
        self.expect(["--refresh"], 0, "unknown", recheck=True)


class Notices(unittest.TestCase):
    def life(self, days, icon, boxes=0, **status):
        """[(day, title)] for one look every hour."""
        state, seen = {}, []
        for hour in range(days * 24):
            notice = notifier.decide({"booted": A, **status}, state, 10 ** 9 + hour * 3600, icon, boxes)
            if notice:
                seen.append((hour // 24, notice["title"]))
        return seen

    def test_without_icon(self):
        self.assertEqual(self.life(15, False, system="available"),
                         [(d, "IndomitusOS update available") for d in (0, 7, 14)])
        self.assertEqual(len(self.life(6, False, system="none", flatpak_updates=2)), 3)
        self.assertEqual(self.life(6, False, boxes=4, system="none"), [])       # announced by the boxes themselves

    def test_with_icon(self):
        self.assertEqual(self.life(15, True, system="available"),
                         [(d, "IndomitusOS update available") for d in (7, 14)])
        self.assertEqual([d for d, _t in self.life(15, True, system="none", flatpak_updates=2)], [7, 14])
        self.assertEqual([d for d, _t in self.life(15, True, boxes=4, system="none")], [7, 14])
        self.assertEqual(self.life(15, True, system="none"), [])

    def test_blocked(self):
        for with_icon in (False, True):
            self.assertEqual(self.life(9, with_icon, system="blocked"), [(d, "System updates are blocked") for d in (0, 7)])

    def test_urgent(self):
        for with_icon in (False, True):
            for system, title in (("available", "Important security update"), ("staged", "Security update: restart soon")):
                self.assertEqual(self.life(3, with_icon, system=system, urgent=[{"id": "x", "why": "Y."}]),
                                 [(d, title) for d in range(3)])


class Icon(unittest.TestCase):
    def test_looks(self):
        now = time.time()
        urgent = [{"id": "x", "why": "Fixes a hole."}]
        for status, boxes, look, first in (
                ({}, {}, "none", "No updates known."),
                ({"system": "error"}, {}, "none", "Couldn't look"),
                ({"system": "none", "checked": now}, {}, "none", "Everything is up to date."),
                ({"system": "none", "checked": now, "flatpak_updates": None}, {}, "none", "IndomitusOS is up to date."),
                ({"system": "none", "checked": now - 9 * DAY, "flatpak_checked": now}, {}, "none", "IndomitusOS hasn't been able"),
                ({"system": "available", "checked": now}, {}, "available", "System update for IndomitusOS."),
                ({"system": "none", "checked": now, "flatpak_updates": 1}, {}, "available", "1 app update."),
                ({"system": "none", "checked": now, "flatpak_updates": 0}, {"counts": {"a": 2, "b": 0}}, "available", "App box with updates: a."),
                ({"system": "staged"}, {}, "restart", "System update for IndomitusOS downloaded."),
                ({"system": "blocked", "checked": now}, {}, "available", "System updates are blocked"),
                ({"system": "unblocking"}, {}, "restart", "Restart to get"),
                ({"system": "staged", "urgent": urgent}, {}, "urgent", "Important security update. Restart"),
                ({"system": "available", "urgent": urgent}, {}, "urgent", "Important security update. Download"),
                ({"system": "none", "urgent": urgent, "checked": now}, {}, "none", "Everything")):
            got, lines, download, restart, _apps = icon.understand(status, boxes, now)
            self.assertEqual(got, look, status)
            self.assertTrue(lines[0].startswith(first), lines)
            self.assertEqual((download, restart), (status.get("system") == "available",
                                                   status.get("system") in ("staged", "unblocking")))
            self.assertTrue(os.path.exists(f"{HERE}/indomitusos-updates-{got}-symbolic.svg"))

    def test_which(self):
        """The icon says which updates there are, the system's apart from the apps'."""
        now = time.time()
        app = lambda name, app=True: {"ref": name, "id": name, "name": name, "app": app}  # noqa: E731
        lines = lambda boxes=None, **more: icon.understand(  # noqa: E731
            {"checked": now, "flatpak_checked": now, **more}, boxes or {}, now)[1][:-1]
        self.assertEqual(lines(system="available", update_built="2026-12-29T17:51:00Z", flatpak_updates=1,
                               flatpak_apps=[app("Bitwarden")]),
                         ["System update for IndomitusOS, built December 29.", "App update: Bitwarden."])
        self.assertEqual(lines(system="none", flatpak_updates=7, flatpak_apps=[app(n) for n in "FEDCBA"] + [app("Mesa", False)]),
                         ["App updates: A, B, C and 3 more.", "Shared parts that your apps use have an update."])
        self.assertEqual(lines({"counts": {"ubuntu-apps": 5, "x": 0}, "titles": {"ubuntu-apps": "Ubuntu apps"}}, system="none"),
                         ["App box with updates: Ubuntu apps."])
        self.assertEqual(lines(system="available", update_built="soon"), ["System update for IndomitusOS."])
        notice = notifier.decide({"system": "none", "flatpak_updates": 2, "flatpak_apps": [app("Bitwarden"), app("Mesa", False)]},
                                 {}, now)
        self.assertTrue(notice["body"].startswith("Bitwarden.\n2 app updates are ready"), notice)

    def test_old_news(self):
        """A count from days ago, or one nobody could get, isn't shown as today's."""
        now = time.time()
        fresh = {"system": "none", "checked": now, "flatpak_updates": 0, "flatpak_checked": now}
        text = lambda boxes=None, own=False, **more: " ".join(  # noqa: E731
            icon.understand({**fresh, **more}, boxes or {}, now, own)[1])
        self.assertIn("Everything is up to date.", text())
        self.assertIn("Everything is up to date.", text({"counts": {"a": 0}, "failed": {"a": 1}}))
        for said, words in ((text(flatpak_checked=now - 3 * DAY), "last looked for"),
                            (text(flatpak_checked=now - 3 * DAY, flatpak_updates=2), "2 app updates. App updates were last looked for"),
                            (text(flatpak_updates=None, flatpak_checked=0), "Couldn't look for app updates"),
                            (text({"unsure": True}), "App boxes couldn't be looked at"),
                            (text({"unsure": True, "counts": {"a": 2}}), "App box with updates: a. App boxes couldn't"),
                            (text({"failed": {"a": 3}}), "App boxes couldn't be looked at"),
                            (text(own=True), "IndomitusOS is up to date. Armory shows")):
            self.assertIn(words, said)
            self.assertNotIn("Everything", said)


if __name__ == "__main__":
    unittest.main()
