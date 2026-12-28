#!/usr/bin/python3
# Tests for how Armory reads Flatpak's sources, with made-up ones. Run in every
# build. SPDX-License-Identifier: GPL-3.0-or-later
import gzip
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ.get("INDOMITUSOS_ARMORY_SOURCE", os.path.dirname(os.path.abspath(__file__))))
import catalog  # noqa: E402

FLATHUB, OTHER = "https://dl.flathub.org/repo/", "https://example.invalid/repo/"
XML = """<components><component type="desktop-application"><id>org.example.{0}</id><name>{0}</name>
<summary>{0}</summary><custom><value key="flathub::verification::verified">true</value></custom></component></components>"""


class Sources(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        for name, value in (("CACHE", self.folder + "/cache"), ("FLATPAK_DIRS", f"{self.folder}/system:{self.folder}/user")):
            self.addCleanup(setattr, catalog, name, getattr(catalog, name))
            setattr(catalog, name, value)

    def source(self, place, remote, url, app=None):
        base = f"{self.folder}/{place}"
        os.makedirs(base + "/repo", exist_ok=True)
        with open(base + "/repo/config", "a") as f:
            f.write(f'[remote "{remote}"]\nurl={url}\n')
        if app:
            folder = f"{base}/appstream/{remote}/{os.uname().machine}/active"
            os.makedirs(folder)
            with open(folder + "/appstream.xml.gz", "wb") as f:
                f.write(gzip.compress(XML.format(app).encode()))

    def found(self):
        """{name: (where it's installed, address, verified)}, twice: also from the cache"""
        first, again = ({a["name"]: (a["where"], a["url"], a.get("verified", False)) for a in catalog.load_flatpaks()} for _ in "ab")
        self.assertEqual(first, again)
        return first

    def test_normal(self):
        self.source("system", "flathub", FLATHUB, "Chess")
        self.assertEqual(self.found(), {"Chess": ("system", FLATHUB, True)})

    def test_same_name_elsewhere(self):
        """A person's own source that's called flathub isn't Flathub."""
        self.source("system", "flathub", FLATHUB)               # its list isn't here yet
        self.source("user", "flathub", OTHER, "Fake")
        self.assertEqual(self.found(), {"Fake": ("user", OTHER, False)})

    def test_both(self):
        self.source("system", "flathub", FLATHUB, "Chess")
        self.source("user", "flathub", OTHER, "Fake")
        self.assertEqual(self.found(), {"Chess": ("system", FLATHUB, True), "Fake": ("user", OTHER, False)})
        self.source("user", "mine", FLATHUB, "Mine")            # Flathub, under another name
        self.assertEqual(self.found()["Mine"], ("user", FLATHUB, True))

    def test_twice(self):
        self.source("system", "flathub", FLATHUB, "Chess")
        self.source("user", "flathub", FLATHUB.rstrip("/"), "Chess")
        self.assertEqual(len(catalog.flatpak_sources()), 1)

    def test_list_only_for_one(self):
        """The same source, and only the person's own list is here."""
        self.source("system", "flathub", FLATHUB)
        self.source("user", "flathub", FLATHUB, "Chess")
        self.assertEqual(self.found(), {"Chess": ("system", FLATHUB, True)})

    def test_one_entry(self):
        """The same app from both is one app, with two places to get it."""
        self.source("system", "flathub", FLATHUB, "Chess")
        self.source("user", "flathub", OTHER, "Chess")
        entry, = catalog.Catalog(catalog.load_flatpaks(), {}).search("chess")
        self.assertEqual([o["where"] for o in entry.offers], ["system", "user"])
        self.assertTrue(entry.offers[0].get("verified") and not entry.offers[1].get("verified"))

    def test_without_address(self):
        self.source("system", "flathub", FLATHUB, "Chess")
        os.unlink(f"{self.folder}/system/repo/config")
        self.assertEqual(catalog.load_flatpaks(), [])

    def test_addresses(self):
        for one, other, same in ((FLATHUB, "https://DL.Flathub.org/repo", True), (FLATHUB, "https://dl.flathub.org/Repo/", False),
                                 ("oci+https://a.b/", "https://a.b", True), (FLATHUB, "http://dl.flathub.org/repo/", False),
                                 ("", "", False)):
            self.assertEqual(catalog.same_place(one, other), same, (one, other))
        link = "https://dl.flathub.org/repo/appstream/org.example.Chess.flatpakref"
        self.assertTrue(catalog.link_fits(FLATHUB, link))
        self.assertTrue(catalog.link_fits(OTHER, "https://example.invalid/apps/x.flatpakref"))
        self.assertFalse(catalog.link_fits(OTHER, link))
        self.assertFalse(catalog.link_fits(FLATHUB, "https://flathub.org.example.invalid/x.flatpakref"))
        self.assertFalse(catalog.is_flathub("https://flathub.org@example.invalid/repo/"))


if __name__ == "__main__":
    unittest.main()
