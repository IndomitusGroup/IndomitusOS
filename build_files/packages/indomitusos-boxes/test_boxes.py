#!/usr/bin/python3
# Tests for the box engine that don't need Podman. Run in every build.
# SPDX-License-Identifier: GPL-3.0-or-later
import bz2
import contextlib
import gzip
import io
import lzma
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
HERE = os.environ.get("INDOMITUSOS_BOXES_SOURCE", os.path.dirname(os.path.abspath(__file__)))
os.environ["INDOMITUSOS_BOXES_DATA"] = HERE
sys.path.insert(0, HERE)
import boxes  # noqa: E402

CONTROL = "Package: hello\nVersion: 1.2\nArchitecture: amd64\nMaintainer: Pat\nInstalled-Size: 10\nDescription: Says hello\n More.\n"


def tar(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        for name, data in files:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


def zstd(data):
    return subprocess.run(["zstd", "-q"], input=data, capture_output=True, check=True).stdout


PACK = {"": bytes, ".gz": gzip.compress, ".xz": lzma.compress, ".bz2": bz2.compress, ".zst": zstd}


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        for name in ("STATE_DIR", "KEPT", "APPS_FILE", "UPDATES_FILE", "REBUILDS", "COMMANDS", "MADE", "CONFIG", "LAUNCHERS", "BIN_DIR", "SET_ASIDE"):
            self.change(name, f"{self.folder}/{name}")
        self.change("lock", lambda *_a, **_k: contextlib.nullcontext(True))

    def change(self, name, value):
        self.addCleanup(setattr, boxes, name, getattr(boxes, name))
        setattr(boxes, name, value)


class Packages(Base):
    def deb(self, pack, files=(("./usr/bin/hello", b"x"),), cut=0):
        path = f"{self.folder}/a.deb"
        with open(path, "wb") as f:
            f.write(b"!<arch>\n")
            for name, data in (("debian-binary", b"2.0\n"), ("control.tar" + pack, PACK[pack](tar([("./control", CONTROL.encode())]))),
                               ("data.tar" + pack, PACK[pack](tar(files)))):
                f.write(f"{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n".encode() + data + b"\n" * (len(data) % 2))
        if cut:
            os.truncate(path, os.path.getsize(path) - cut)
        return path

    def test_every_compression(self):
        for pack in PACK:
            if pack == ".zst" and not shutil.which("zstd"):
                continue
            info = boxes.read_package(self.deb(pack, (("./usr/bin/hello", b"x" * 5000), ("./lib/systemd/system/a.service", b"")) * 3))
            self.assertEqual((info["package"], info["version"], info["summary"], len(info["files"])), ("hello", "1.2", "Says hello", 6), pack)
            self.assertEqual(info["files"][0], "/usr/bin/hello")
            self.assertEqual(info["system_parts"], ["a background service"])

    def test_broken(self):
        for pack in (".xz", ".gz"):
            with self.assertRaises(boxes.BoxError):
                boxes.read_package(self.deb(pack, cut=30))
        with open(f"{self.folder}/b.deb", "wb") as f:
            f.write(b"!<arch>\nrubbish")
        with self.assertRaises(boxes.BoxError):
            boxes.read_package(f"{self.folder}/b.deb")

    def test_too_much(self):
        self.change("MOST_FILES", 20)
        with self.assertRaisesRegex(boxes.BoxError, "too big"):
            boxes.read_package(self.deb(".xz", [(f"./usr/share/{i}", b"") for i in range(50)]))


class Updates(Base):
    def setUp(self):
        super().setUp()
        self.known = {"counts": {"a": 2, "b": 1}, "failed": {"b": 2}, "updates": {"a": [["x", "1"], ["y", "2"]], "b": [["z", "3"]]},
                      "checked": 1000}
        boxes.save_json(boxes.UPDATES_FILE, self.known)

    def test_podman_fails(self):
        """That isn't the same as having no boxes."""
        for answer in ((125, ""), (0, "not json")):
            self.change("capture", lambda *_a, answer=answer, **_k: answer)
            self.assertTrue(boxes.check_updates()["unsure"])
            self.assertEqual(boxes.load_json(boxes.UPDATES_FILE, {}), {**self.known, "unsure": True})
        self.change("capture", lambda *_a, **_k: (0, "[]"))
        self.assertEqual(boxes.check_updates()["counts"], {})      # really none
        self.assertNotIn("unsure", boxes.load_json(boxes.UPDATES_FILE, {}))

    def test_busy_or_unreadable(self):
        self.change("list_boxes", lambda **_k: [{"name": n, "state": "exited"} for n in "abc"])
        self.change("_while_running", lambda _name, action: action())
        self.change("_list_updates", lambda _name: None)
        status = boxes.check_updates()
        self.assertEqual((status["counts"], status["failed"]), ({"a": 2, "b": 1}, {"a": 1, "b": 3, "c": 1}))
        self.change("lock", lambda *_a, **_k: contextlib.nullcontext(False))
        again = boxes.check_updates()
        self.assertEqual((again["counts"], again["failed"], again["updates"]), (status["counts"], status["failed"], status["updates"]))

    def test_old_list(self):
        """apt couldn't get the new list, so having nothing to upgrade means nothing."""
        asked = []
        self.change("manage", lambda _b, _k, *args, log=None: asked.append(args[0]) or (100 if args[0] == "update" else 0))
        self.change("_while_running", lambda _name, action: action())
        self.change("recipes", lambda: {"a": {"kind": "deb"}})
        with self.assertRaises(boxes.BoxError):
            boxes.update_boxes(["a"], lambda _t: None)
        self.assertEqual(asked, ["update"])
        self.assertEqual(boxes.update_status()["counts"]["a"], 2)


class Rebuild(Base):
    """Two apps from files, and a library installed in the box's terminal."""

    def setUp(self):
        super().setUp()
        self.podman, self.broken, self.stuck = {"b": "id-1"}, set(), set()     # {name: number}, and what fails
        app = lambda name, kind="deb": {"package": name, "name": name.title(), "kind": kind, "version": "1", "launchers": [],  # noqa: E731
                                        "source_launchers": ["/x"] if kind == "launcher" else [], "commands": []}
        self.apps = {"b": {"one": app("one"), "two": app("two"), "three": app("three", "launcher")}}
        boxes.save_json(boxes.APPS_FILE, self.apps)
        for name in ("one", "two"):
            os.makedirs(os.path.dirname(boxes.kept_file("b", name, "deb")), exist_ok=True)
            with open(boxes.kept_file("b", name, "deb"), "w") as f:
                f.write(name)
        self.change("recipes", lambda: {"b": {"kind": "deb", "title": "B"}})
        self.change("exists", lambda name: name in self.podman)
        self.change("capture", self.capture)
        self.change("list_boxes", lambda **_k: [{"name": n, "state": "exited"} for n in sorted(self.podman)])
        self.change("make_box", lambda name, _log: self.podman.update({name: "id-2"}))
        self.change("chosen_packages", lambda box, _kind: {"base", "libx"} if len(self.podman) == 1 else {"base"})
        self.change("launchers_in", lambda _box: [("/x", "Three")] if "three" not in self.broken else [])
        self.change("_install_file", lambda _b, _k, package, _p, _l: self.fails(package))
        self.change("manage", lambda _b, _k, *args, log=None: int(args[-1] in self.broken))
        self.change("update_boxes", lambda *_a: None)

    def fails(self, package):
        if package in self.broken:
            raise boxes.BoxError(f"{package} didn't install.")

    def capture(self, cmd, **_more):
        if cmd[1] in self.stuck:
            return 125, ""
        if cmd[:2] == ["podman", "rename"]:
            self.podman[cmd[3]] = self.podman.pop(cmd[2])
        if cmd[:2] == ["podman", "rm"]:
            self.podman.pop(cmd[-1], None)
        if cmd[:3] == ["podman", "container", "inspect"]:
            return (0, self.podman[cmd[-1]] + "\n") if cmd[-1] in self.podman else (125, "")
        return 0, ""

    def unchanged(self, number="id-1"):
        self.assertEqual(self.podman, {"b": number})
        self.assertEqual(boxes.load_json(boxes.REBUILDS, {}), {})
        self.assertEqual(boxes.load_json(boxes.APPS_FILE, {}), self.apps)
        for name in ("one", "two"):
            self.assertTrue(os.path.exists(boxes.kept_file("b", name, "deb")))

    def test_works(self):
        self.assertEqual(boxes.rebuild_box("b", lambda _t: None), [])
        self.unchanged("id-2")

    def test_something_missing(self):
        for name in ("two", "libx", "three"):
            self.broken = {name}
            with self.assertRaises(boxes.Incomplete) as caught:
                boxes.rebuild_box("b", lambda _t: None)
            self.assertEqual(list(caught.exception.missing), [name])
            self.unchanged()
        # Saying yes to one doesn't cover another
        self.broken = {"two", "one"}
        with self.assertRaises(boxes.Incomplete):
            boxes.rebuild_box("b", lambda _t: None, without={"two"})
        self.unchanged()
        self.broken = {"two"}
        self.assertEqual(boxes.rebuild_box("b", lambda _t: None, without={"two"}), ["Two"])
        self.assertEqual(set(boxes.load_json(boxes.APPS_FILE, {})["b"]), {"one", "three"})
        self.assertFalse(os.path.exists(boxes.kept_file("b", "two", "deb")))

    def test_turned_off_half_way(self):
        """Before and after each step that counts, and finishing it twice"""
        aside, note = "b" + boxes.ASIDE, {"old": "id-1", "apps": self.apps["b"], "done": False}
        for podman, done, number in (({"b": "id-1"}, False, "id-1"), ({aside: "id-1"}, False, "id-1"),
                                     ({"b": "id-2", aside: "id-1"}, False, "id-1"),
                                     ({"b": "id-2", aside: "id-1"}, True, "id-2"), ({"b": "id-2"}, True, "id-2")):
            self.podman = dict(podman)
            boxes.save_json(boxes.REBUILDS, {"b": {**note, "done": done}})
            for _again in range(2):
                self.assertTrue(boxes.finish_rebuild())
                self.unchanged(number)

    def test_podman_fails_afterwards(self):
        """The old box can't be deleted: the new one stays, now and later."""
        self.stuck = {"rm"}
        self.assertEqual(boxes.rebuild_box("b", lambda _t: None), [])
        both = {"b": "id-2", "b" + boxes.ASIDE: "id-1"}
        self.assertEqual(self.podman, both)
        self.assertFalse(boxes.finish_rebuild())
        self.assertEqual(self.podman, both)
        with self.assertRaisesRegex(boxes.BoxError, "still there"):
            boxes.rebuild_box("b", lambda _t: None)
        self.stuck = set()
        self.assertTrue(boxes.finish_rebuild())
        self.unchanged("id-2")

    def test_cannot_go_back(self):
        """Something is missing, and then Podman stops working."""
        self.broken = {"libx"}
        self.change("launchers_in", lambda _b: self.stuck.update({"rm", "rename"}) or [("/x", "Three")])
        with self.assertRaisesRegex(boxes.BoxError, "still there, as b" + boxes.ASIDE):
            boxes.rebuild_box("b", lambda _t: None)
        self.stuck = set()
        self.assertTrue(boxes.finish_rebuild())
        self.unchanged()

    def test_contents_unknown(self):
        self.change("chosen_packages", lambda box, _kind: {"base"} if self.podman[box] == "id-2" else None)
        with self.assertRaises(boxes.Unreadable):
            boxes.rebuild_box("b", lambda _t: None)
        self.unchanged()
        boxes.rebuild_box("b", lambda _t: None, unread=True)
        self.assertEqual(self.podman, {"b": "id-2", "b-old": "id-1"})      # for the person to look at
        # ... and if the new one can't be read, it isn't known to be complete
        self.podman = {"b": "id-1"}
        self.change("chosen_packages", lambda box, _kind: {"base"} if self.podman[box] == "id-1" else None)
        with self.assertRaisesRegex(boxes.BoxError, "still as it was"):
            boxes.rebuild_box("b", lambda _t: None)
        self.unchanged()

    def test_boxes_that_only_look_like_it(self):
        """Nothing is deleted because of its name alone."""
        both = {"b": "id-5", "b" + boxes.ASIDE: "id-6"}
        self.podman = dict(both)
        boxes.finish_rebuild()
        self.assertEqual(self.podman, both)
        boxes.save_json(boxes.REBUILDS, {"b": {"old": "id-1", "apps": {}, "done": True}})
        self.assertFalse(boxes.finish_rebuild())
        self.assertEqual(self.podman, both)
        self.podman = {"b" + boxes.ASIDE: "id-6"}       # left by an older version
        boxes.save_json(boxes.REBUILDS, {})
        boxes.finish_rebuild()
        self.assertEqual(self.podman, {"b": "id-6"})


if __name__ == "__main__":
    start = time.time()
    unittest.main()
