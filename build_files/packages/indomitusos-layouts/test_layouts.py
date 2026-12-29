"""Tests for layouts.py, without a desktop. Run: python3 test_layouts.py"""
import json
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
import layouts

DEFAULTS = {
    "panels-enabled": ["1:0:top", "2:0:bottom"], "panels-height": ["1:25", "2:33"],
    "panels-autohide": ["1:false", "2:intel"], "panels-hide-delay": ["1:0", "2:0"], "panels-show-delay": ["1:0", "2:0"],
    "panel-zone-icon-sizes": '[{"panelId":1,"left":0,"center":0,"right":24},{"left":0,"center":0,"right":0,"panelId":2}]',
    "panel-zone-symbolic-icon-sizes": '[{"panelId": 1, "left": 28, "center": 28, "right": 16}, {"left": 28, "center": 28, "right": 28, "panelId": 2}]',
    "panel-zone-text-sizes": '[{"panelId":1,"left":0,"center":0,"right":0},{"left":0,"center":0,"right":0,"panelId":2}]',
    "enabled-applets": [
        "panel1:left:0:menu@cinnamon.org:0", "panel1:left:1:separator@cinnamon.org:1",
        "panel2:center:0:grouped-window-list@cinnamon.org:2", "panel1:right:1:notification-mute@jgillula:15",
        "panel1:right:2:systray@cinnamon.org:3", "panel1:right:3:xapp-status@cinnamon.org:4",
        "panel1:right:11:power@cinnamon.org:12", "panel1:center:0:calendar@cinnamon.org:13",
        "panel1:right:13:cornerbar@cinnamon.org:14"]}


class Fake:
    """Settings in memory, with the window list's own."""

    def __init__(self, **changes):
        self.set, self.number = dict(changes), 16
        self.titles = {"title-display": 1, "group-apps": True}
        self.writes = []

    def values(self):
        return {**DEFAULTS, **self.set}

    def defaults(self):
        return dict(DEFAULTS)

    def own_values(self):
        return {key: self.set.get(key) for key in layouts.KEYS}

    def next_id(self):
        return self.number

    def write(self, values, next_id):
        self.writes.append(values)
        self.set = {key: value for key, value in {**self.set, **values}.items() if value is not None}
        self.number = next_id

    def windows(self):
        return {a.id: dict(self.titles) for a in layouts.applets(self.values()["enabled-applets"])
                if a.name == layouts.WINDOW_LIST}

    def set_windows(self, _number, changes):
        self.titles.update(changes)


def where(store):
    return {a.name: (a.panel, a.zone) for a in layouts.applets(store.values()["enabled-applets"])}


class Layouts(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "sub", "layout.json")

    def tearDown(self):
        self.folder.cleanup()

    def desktop(self, store):
        return layouts.Desktop(store, self.path)

    def test_a_round_through_all_of_them_ends_at_the_defaults(self):
        store = Fake()
        ids = sorted(a.id for a in layouts.applets(DEFAULTS["enabled-applets"]))
        self.assertEqual(self.desktop(store).current(), ("indomitusos", False))
        for name in ("taskbar", "side-dock", "two-panels", "taskbar", "two-panels", "side-dock", "indomitusos"):
            self.desktop(store).switch(name)
            self.assertEqual(self.desktop(store).current(), (name, False))
            now = [a.id for a in layouts.applets(store.values()["enabled-applets"])]
            self.assertEqual(len(now), len(set(now)))
            self.assertLessEqual(set(ids), set(now), f"{name} dropped an applet")
            numbers = {n for n, _s, _p in layouts.panels(store.values()["panels-enabled"])}
            self.assertLessEqual({a.panel for a in layouts.applets(store.values()["enabled-applets"])}, numbers)
            for key in layouts.LISTS.values():
                self.assertEqual(set(layouts.by_panel(store.values()[key])), numbers)
            for key in layouts.SIZES.values():
                self.assertEqual(set(layouts.sizes(store.values()[key])), numbers)
        self.assertEqual(store.set, {}, "the defaults are written out instead of followed")
        self.assertEqual(store.titles, {"title-display": 1, "group-apps": True})
        self.assertIsNone(self.desktop(store).own())

    def test_every_layout_has_a_place_for_everything(self):
        for name, layout in layouts.LAYOUTS.items():
            roles = [role for p in layout["panels"] for zone in p["zones"].values() for role in zone]
            for role in ("menu", "separator", "windows", "beside", "status", "clock", "corner"):
                self.assertEqual(roles.count(role), 1, f"{name}: {role}")

    def test_taskbar(self):
        store = Fake()
        self.desktop(store).switch("taskbar")
        self.assertEqual(store.values()["panels-enabled"], ["1:0:bottom"])
        lines = store.values()["enabled-applets"]
        self.assertIn("panel1:left:2:grouped-window-list@cinnamon.org:2", lines)
        self.assertEqual([a.name.split("@")[0] for a in layouts.applets(lines) if a.zone == "right"],
                         ["notification-mute", "systray", "xapp-status", "power", "calendar", "cornerbar"])

    def test_side_dock(self):
        store = Fake()
        self.desktop(store).switch("side-dock")
        self.assertEqual(store.values()["panels-enabled"], ["1:0:top", "2:0:left"])
        self.assertEqual(where(store)[layouts.WINDOW_LIST], (2, "left"))

    def test_two_panels_bring_and_take_their_own(self):
        store = Fake()
        self.desktop(store).switch("two-panels")
        self.assertEqual(store.titles, {"title-display": 3, "group-apps": False})
        self.assertEqual(where(store)["workspace-switcher@cinnamon.org"], (2, "right"))
        self.assertEqual(store.number, 18)
        self.desktop(store).switch("side-dock")
        self.assertNotIn("workspace-switcher@cinnamon.org", where(store))
        self.assertEqual(store.titles, {"title-display": 1, "group-apps": True})

    def test_titles_changed_meanwhile_stay(self):
        store = Fake()
        self.desktop(store).switch("two-panels")
        store.titles["title-display"] = 2
        self.desktop(store).switch("taskbar")
        self.assertEqual(store.titles, {"title-display": 2, "group-apps": True})

    def test_what_somebody_added_comes_along(self):
        applets = DEFAULTS["enabled-applets"] + ["panel2:center:1:trash@cinnamon.org:20", "panel1:left:2:mine@me:21",
                                                 "panel1:right:5:workspace-switcher@cinnamon.org:22"]
        store = Fake(**{"enabled-applets": applets})
        self.desktop(store).switch("two-panels")
        names = [a.name for a in layouts.applets(store.values()["enabled-applets"])]
        self.assertEqual(names.count("workspace-switcher@cinnamon.org"), 1)
        self.assertIn("mine@me", names)
        self.assertEqual(where(store)["trash@cinnamon.org"], (2, "left"))
        self.desktop(store).switch("taskbar")
        self.assertIn("workspace-switcher@cinnamon.org", where(store), "that one wasn't ours to take")

    def test_own_panels_are_kept_and_come_back(self):
        store = Fake(**{"panels-height": ["1:30", "2:60"]})
        self.assertEqual(self.desktop(store).current(), ("indomitusos", True))
        before = json.dumps(store.set)
        for name in ("taskbar", "two-panels", "side-dock"):
            self.desktop(store).switch(name)
        store.set["enabled-applets"] = store.values()["enabled-applets"] + ["panel1:right:20:new@me:40"]
        self.assertEqual(self.desktop(store).current(), ("side-dock", True))
        self.desktop(store).switch("own")
        self.assertEqual(store.values()["panels-height"], ["1:30", "2:60"])
        self.assertIn("new@me", where(store))
        self.assertEqual(self.desktop(store).current(), ("own", False))
        self.assertIn("panels-height", before)

    def test_undo_and_undo_again(self):
        store = Fake()
        with self.assertRaises(ValueError):
            self.desktop(store).undo()
        self.desktop(store).switch("two-panels")
        self.desktop(store).undo()
        self.assertEqual(store.set, {})
        self.assertEqual(store.titles, {"title-display": 1, "group-apps": True})
        self.assertEqual(self.desktop(store).current(), ("indomitusos", False))
        self.desktop(store).undo()
        self.assertEqual(self.desktop(store).current(), ("two-panels", False))
        self.assertEqual(store.titles, {"title-display": 3, "group-apps": False})
        self.desktop(store).switch("indomitusos")
        self.assertEqual(store.set, {})

    def test_other_screens_are_left_alone(self):
        there = "panel3:left:0:grouped-window-list@cinnamon.org:30"
        store = Fake(**{
            "panels-enabled": ["1:0:top", "2:0:bottom", "3:1:bottom"], "panels-height": ["1:25", "2:33", "3:44"],
            "panels-autohide": ["1:false", "2:intel", "3:true"],
            "enabled-applets": DEFAULTS["enabled-applets"] + [there]})
        for name in ("taskbar", "side-dock", "two-panels", "indomitusos"):
            self.desktop(store).switch(name)
            self.assertIn("3:1:bottom", store.values()["panels-enabled"])
            self.assertIn(there, store.values()["enabled-applets"])
            self.assertIn("3:44", store.values()["panels-height"])
            self.assertIn("3:true", store.values()["panels-autohide"])

    def test_without_a_menu_or_window_list_there_is_one_again(self):
        store = Fake(**{"enabled-applets": ["panel1:left:0:calendar@cinnamon.org:3"]})
        self.desktop(store).switch("taskbar")
        self.assertIn(layouts.MENU, where(store))
        self.assertIn(layouts.WINDOW_LIST, where(store))

    def test_strange_settings(self):
        store = Fake(**{"enabled-applets": ["nonsense", "panel1:left:0:!menu@cinnamon.org:0", "a:b:c:d:e"],
                        "panel-zone-text-sizes": "broken", "panels-enabled": ["what", "7:0:right"]})
        self.desktop(store).switch("side-dock")
        self.assertEqual(store.values()["panels-enabled"][0], "7:0:top")
        self.assertEqual(where(store)[layouts.MENU], (7, "left"))
        with open(self.path, "w") as f:
            f.write("[broken")
        self.desktop(store).switch("taskbar")
        with self.assertRaises(ValueError):
            self.desktop(store).switch("nothing")


if __name__ == "__main__":
    unittest.main()
