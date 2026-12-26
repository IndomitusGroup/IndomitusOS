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
A, B, C = ("sha256:" + x * 64 for x in "abc")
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
        checker.CONF, checker.OWN_NOTICES = f"{self.folder}/conf", f"{self.folder}/notices"
        checker.CHANGES = [f"{self.folder}/deploy"]
        self.booted, self.staged, self.newest = A, None, A
        self.online, self.fixes, self.apps, self.ran, self.can_download = True, {}, 0, [], True
        checker.run, checker.bootc = self.run_, self.bootc
        checker.print = lambda *_a, **_k: None
        checker.log = lambda _t: None
        os.environ["INDOMITUSOS_SETTLE"] = "0"

    def bootc(self, *args):
        self.ran.append(" ".join(args))
        entry = lambda d: {"image": {"imageDigest": d}} if d else None  # noqa: E731
        if args[0] == "status":
            return 0, json.dumps({"spec": {"image": {"image": "ghcr.io/x/y:latest"}},
                                  "status": {"booted": entry(self.booted), "staged": entry(self.staged)}}), ""
        if not self.online:
            return 1, "", "no route to host"
        if args == ("upgrade", "--check"):
            return (0, f"Update available for: x\n  Digest: {self.newest}\n", "") if self.newest != self.booted \
                else (0, "No changes in: x\n", "")
        if not self.can_download:
            return 1, "", "connection lost"
        self.staged = self.newest
        return 0, "", ""

    def run_(self, *cmd):
        self.ran.append(" ".join(cmd))
        if cmd[0] == "flatpak":
            if cmd[1] == "update":
                self.apps = 0
            if not self.online and "--cached" not in cmd:
                return 1, "", "offline"
            return 0, "app\n" * self.apps, ""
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
        self.fixes = {C: {"x": "Fixes a hole."}}
        self.expect([], 0, "available", C, urgent=[{"id": "x", "why": "Fixes a hole."}])
        self.expect(["--download"], 0, "staged", C)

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
                ({"system": "available", "checked": now}, {}, "available", "IndomitusOS update available."),
                ({"system": "none", "checked": now, "flatpak_updates": 1}, {}, "available", "1 app update."),
                ({"system": "none", "checked": now, "flatpak_updates": 1}, {"counts": {"a": 2, "b": 0}}, "available", "3 app"),
                ({"system": "staged"}, {}, "restart", "IndomitusOS update ready."),
                ({"system": "staged", "urgent": urgent}, {}, "urgent", "Important security update. Restart"),
                ({"system": "available", "urgent": urgent}, {}, "urgent", "Important security update. Download"),
                ({"system": "none", "urgent": urgent, "checked": now}, {}, "none", "Everything")):
            got, lines, download, restart, _apps = icon.understand(status, boxes, now)
            self.assertEqual(got, look, status)
            self.assertTrue(lines[0].startswith(first), lines)
            self.assertEqual((download, restart), (status.get("system") == "available", status.get("system") == "staged"))
            self.assertTrue(os.path.exists(f"{HERE}/indomitusos-updates-{got}-symbolic.svg"))


if __name__ == "__main__":
    unittest.main()
