"""The desktop layouts of IndomitusOS: which panels there are, and what's on them.

Nothing here draws anything. The window and the command (indomitusos-layouts)
use it, and test_layouts.py tests it without a desktop.

A layout says where each kind of applet goes. The applets themselves are the
ones the person has: they keep their number, and with it their settings, such
as the pinned apps. (Cinnamon deletes the settings of an applet that's taken
off, so none ever is, except for those that a layout brought along.) Panels on
other screens than the main one are left alone.
"""
import datetime
import json
import os
import re

SCHEMA = "org.cinnamon"
PANELS = "panels-enabled"
APPLETS = "enabled-applets"
NEXT_ID = "next-applet-id"
LISTS = {"height": "panels-height", "autohide": "panels-autohide",
         "show-delay": "panels-show-delay", "hide-delay": "panels-hide-delay"}
SIZES = {"icons": "panel-zone-icon-sizes", "symbolic": "panel-zone-symbolic-icon-sizes",
         "text": "panel-zone-text-sizes"}
KEYS = [PANELS, APPLETS, *LISTS.values(), *SIZES.values()]
ZONES = ("left", "center", "right")

WINDOW_LIST = "grouped-window-list@cinnamon.org"
WINDOW_LISTS = (WINDOW_LIST, "window-list@cinnamon.org", "panel-launchers@cinnamon.org", "IcingTaskManager@json")
MENU = "menu@cinnamon.org"
MENUS = (MENU, "Cinnamenu@json", "CinnVIIStarkMenu@NikoKrause")
SEPARATOR = "separator@cinnamon.org"
CLOCK = "calendar@cinnamon.org"
CORNER = "cornerbar@cinnamon.org"
# Applets that a layout can bring along
EXTRAS = {"desktop": "show-desktop@cinnamon.org", "workspaces": "workspace-switcher@cinnamon.org"}


def panel(position, height, left=(), center=(), right=(), autohide="false", symbolic=(28, 28, 16)):
    return {"position": position, "height": str(height), "autohide": autohide, "show-delay": "0", "hide-delay": "0",
            "zones": {"left": left, "center": center, "right": right},
            "icons": (0, 0, 24 if "status" in right else 0), "symbolic": symbolic, "text": (0, 0, 0)}


# "windows" is the window list with the pinned apps, "beside" what somebody put
# next to it, and "status" everything that has no other place.
STATUS = ("status", "corner")
LAYOUTS = {
    # The same as the defaults in zz-indomitusos.gschema.override
    "indomitusos": {"panels": [
        panel("top", 25, left=("menu", "separator"), center=("clock",), right=STATUS),
        panel("bottom", 33, center=("windows", "beside"), autohide="intel", symbolic=(28, 28, 28))]},
    "taskbar": {"panels": [
        panel("bottom", 40, left=("menu", "separator", "windows", "beside"), right=("status", "clock", "corner"))]},
    "side-dock": {"panels": [
        panel("top", 25, left=("menu", "separator"), center=("clock",), right=("beside", *STATUS)),
        panel("left", 50, left=("windows",), symbolic=(28, 28, 28))]},
    "two-panels": {
        "panels": [
            panel("top", 27, left=("menu", "separator"), right=("status", "clock", "corner")),
            panel("bottom", 30, left=("desktop", "windows", "beside"), right=("workspaces",), symbolic=(20, 20, 20))],
        # Windows with their titles, each on its own, as it was in those days
        "windows": {"title-display": 3, "group-apps": False}},
}


class Applet:
    """A line of enabled-applets: panel1:left:0:menu@cinnamon.org:0"""

    def __init__(self, line):
        place, self.zone, order, self.uuid, *rest = line.split(":")
        self.panel = int(re.fullmatch(r"panel(\d+)", place)[1])
        self.order = int(order)
        self.id = rest[0] if rest else ""
        self.more = rest[1:]

    @property
    def name(self):
        return self.uuid.replace("!", "")       # "!" marks one that didn't load

    def at(self, number, zone, order):
        return ":".join([f"panel{number}", zone, str(order), self.uuid, self.id, *self.more])


def applets(lines):
    """The applets in the order they're seen in. What can't be read is left out."""
    found = []
    for line in lines:
        try:
            found.append(Applet(line))
        except (ValueError, TypeError):
            pass
    return sorted(found, key=lambda a: (a.panel, ZONES.index(a.zone) if a.zone in ZONES else 3, a.order))


def panels(lines):
    """[(number, screen, position)]; what can't be read is left out."""
    found = []
    for line in lines:
        parts = line.split(":")
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            found.append((int(parts[0]), int(parts[1]), parts[2]))
    return found


def by_panel(lines):
    return {int(line.split(":")[0]): line.split(":", 1)[1] for line in lines if re.match(r"\d+:", line)}


def sizes(text):
    try:
        return {int(entry["panelId"]): entry for entry in json.loads(text)}
    except (ValueError, TypeError, KeyError):
        return {}


def sort_out(values):
    """The main screen's applets by what they're for."""
    main = {number for number, screen, _position in panels(values[PANELS]) if screen == 0}
    known = {number for number, _screen, _position in panels(values[PANELS])}
    # An applet on a panel that isn't there counts too: it comes back this way.
    mine = [a for a in applets(values[APPLETS]) if a.panel in main or a.panel not in known]
    roles = {role: [] for role in ("menu", "separator", "windows", "beside", "clock", "corner", "status")}
    roles["windows"] = [a for a in mine if a.name in WINDOW_LISTS]
    previous = None
    for applet in mine:
        if applet in roles["windows"]:
            role = None
        elif applet.name in MENUS and not roles["menu"]:
            role = "menu"
        elif applet.name == SEPARATOR and previous is not None and previous in roles["menu"] \
                and (previous.panel, previous.zone) == (applet.panel, applet.zone):
            role = "separator"
        elif applet.name == CLOCK and not roles["clock"]:
            role = "clock"
        elif applet.name == CORNER and not roles["corner"]:
            role = "corner"
        elif any((w.panel, w.zone) == (applet.panel, applet.zone) and w.order < applet.order for w in roles["windows"]):
            role = "beside"
        else:
            role = "status"
        if role:
            roles[role].append(applet)
        previous = applet
    return roles


def arrange(name, values, next_id, added=()):
    """What the settings are with this layout: (values, next number, numbers
    of the applets it brought along). "added" are those of the last one."""
    layout = LAYOUTS[name]
    gone = [line for line in values[APPLETS] if line.split(":")[4:5] and line.split(":")[4] in added
            and line.split(":")[3] in EXTRAS.values()]
    values = {**values, APPLETS: [line for line in values[APPLETS] if line not in gone]}
    old = panels(values[PANELS])
    others = [p for p in old if p[1] != 0]
    roles = sort_out(values)
    used = [int(a.id) for a in applets(values[APPLETS]) if a.id.isdigit()]
    next_id = max([next_id, *(n + 1 for n in used)])
    brought = []

    def new(uuid):
        nonlocal next_id
        applet = Applet(f"panel1:left:0:{uuid}:{next_id}")
        next_id += 1
        return applet

    # Without these two, there'd be no way to start anything.
    roles["menu"] = roles["menu"] or [new(MENU)]
    roles["windows"] = roles["windows"] or [new(WINDOW_LIST)]
    have = {a.name for role in roles.values() for a in role}
    for role, uuid in EXTRAS.items():
        wanted = any(role in zone for p in layout["panels"] for zone in p["zones"].values())
        roles[role] = [new(uuid)] if wanted and uuid not in have else []
        brought += [a.id for a in roles[role]]

    # Panels that stay keep their number.
    numbers = sorted(number for number, screen, _position in old if screen == 0)[:len(layout["panels"])]
    free = (n for n in range(1, 100) if n not in numbers and n not in [p[0] for p in others])
    numbers += [next(free) for _ in range(len(layout["panels"]) - len(numbers))]

    keep = {p[0] for p in others}
    result = {PANELS: [], APPLETS: []}
    lists = {key: {n: v for n, v in by_panel(values[key]).items() if n in keep} for key in LISTS.values()}
    zones = {key: {n: v for n, v in sizes(values[key]).items() if n in keep} for key in SIZES.values()}
    for number, spec in zip(numbers, layout["panels"]):
        result[PANELS].append(f"{number}:0:{spec['position']}")
        for what, key in LISTS.items():
            lists[key][number] = spec[what]
        for what, key in SIZES.items():
            zones[key][number] = {"panelId": number, **dict(zip(ZONES, spec[what]))}
        for zone in ZONES:
            here = [a for role in spec["zones"][zone] for a in roles[role]]
            result[APPLETS] += [a.at(number, zone, order) for order, a in enumerate(here)]
    result[PANELS] += [f"{n}:{screen}:{position}" for n, screen, position in others]
    result[APPLETS] += [line for line in values[APPLETS] if any(a.panel in keep for a in applets([line]))]
    for key, found in lists.items():
        result[key] = [f"{n}:{found[n]}" for n in sorted(found)]
    for key, found in zones.items():
        result[key] = json.dumps([found[n] for n in sorted(found)])
    return result, next_id, brought


def look(values):
    """What matters for whether two settings are the same: Cinnamon writes some
    of them again in its own way."""
    there = {number for number, _screen, _position in panels(values[PANELS])}
    order = [(a.panel, a.zone, a.name, a.id) for a in applets(values[APPLETS]) if a.panel in there]
    found = {"panels": sorted(panels(values[PANELS])), "applets": sorted(order[i] + (
        sum(1 for o in order[:i] if o[:2] == order[i][:2]),) for i in range(len(order)))}
    for what, key in LISTS.items():
        found[what] = sorted((n, v) for n, v in by_panel(values[key]).items() if n in there)
    for what, key in SIZES.items():
        found[what] = sorted((n, *(float(e.get(z, 0)) for z in ZONES)) for n, e in sizes(values[key]).items() if n in there)
    return json.loads(json.dumps(found))        # as it is when read from a file


class Desktop:
    """The settings of a running desktop, and what this remembers about them.

    "store" reads and writes them: see indomitusos-layouts."""

    def __init__(self, store, path):
        self.store = store
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.state = json.load(f)
            if not isinstance(self.state, dict):
                self.state = {}
        except (OSError, ValueError):
            self.state = {}

    def save(self, state):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".new", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(self.path + ".new", self.path)
        self.state = state

    def current(self):
        """(layout or "own", whether somebody changed it since)"""
        values = self.store.values()
        name = self.state.get("layout")
        if name == "own" or name in LAYOUTS:
            if look(values) == self.state.get("look"):
                return name, False
            if name == "own":
                return name, True
            shape = [p["position"] for p in LAYOUTS[name]["panels"]]
        else:
            name, shape = "indomitusos", ["top", "bottom"]
            if look(values) == look(self.store.defaults()):
                return name, False
        now = [position for _n, screen, position in panels(values[PANELS]) if screen == 0]
        return (name if sorted(now) == sorted(shape) else "own"), True

    def own(self):
        """When the person's own panels were saved, or None."""
        return self.state.get("own", {}).get("saved")

    def snapshot(self):
        """Everything needed to come back to now. Settings that were never
        changed are None, so that they go on following the system's defaults."""
        return {"set": self.store.own_values(), "windows": self.store.windows(),
                "saved": datetime.date.today().isoformat(),
                "state": {key: self.state[key] for key in ("layout", "look", "added", "before") if key in self.state}}

    def switch(self, name):
        now, changed = self.current()
        if name not in LAYOUTS and not (name == "own" and self.own()):
            raise ValueError(name)
        before = self.snapshot()
        state = {**self.state, "previous": before}
        # What somebody set up is worth keeping; what a layout made isn't. The
        # first one stays: later changes can be undone, but not that one.
        if changed and (now == "own" or not self.own()):
            state["own"] = {**before, "state": {}}
        if name == "own":
            self.restore(self.state["own"])
            state.update(layout="own", added=[], before={})
        else:
            added = self.state.get("added", [])
            values, next_id, brought = arrange(name, self.store.values(), self.store.next_id(), added)
            titles = self.window_titles(name)
            self.write(values, next_id)
            for number, settings in titles["set"].items():
                self.store.set_windows(number, settings)
            state.update(layout=name, added=brought, before=titles["before"])
        state["look"] = look(self.store.values())
        self.save(state)

    def undo(self):
        previous = self.state.get("previous")
        if not previous:
            raise ValueError("nothing to undo")
        back = self.snapshot()
        self.restore(previous)
        state = {key: value for key, value in self.state.items() if key in ("own",)}
        state.update(previous["state"], previous=back)
        self.save(state)

    def window_titles(self, name):
        """The window list's settings that belong to a layout. "before" is what
        they were without it."""
        wanted = LAYOUTS[name].get("windows", {})
        known = self.state.get("before", {})
        last = LAYOUTS.get(self.state.get("layout"), {}).get("windows", {})
        result = {"set": {}, "before": {}}
        for number, now in self.store.windows().items():
            normal = {key: known[number][key] if key in known.get(number, {}) and now[key] == last.get(key) else now[key]
                      for key in now}
            target = {**normal, **{key: value for key, value in wanted.items() if key in now}}
            result["set"][number] = {key: value for key, value in target.items() if value != now[key]}
            if wanted:
                result["before"][number] = {key: normal[key] for key in wanted if key in normal}
        return result

    def restore(self, saved):
        """Put back a snapshot, with the applets that were added since."""
        defaults = self.store.defaults()
        values = {key: defaults[key] if saved["set"].get(key) is None else saved["set"][key] for key in KEYS}
        there = {a.id for a in applets(values[APPLETS])}
        brought = self.state.get("added", [])
        new = [a for a in applets(self.store.values()[APPLETS]) if a.id not in there and a.id not in brought]
        if new:
            found = sort_out(values)
            place = (found["status"] or found["clock"] or found["menu"] or applets(values[APPLETS]))[-1:]
            number, zone = (place[0].panel, place[0].zone) if place else (panels(values[PANELS])[0][0], "right")
            order = max((a.order for a in applets(values[APPLETS]) if (a.panel, a.zone) == (number, zone)), default=0)
            values[APPLETS] = values[APPLETS] + [a.at(number, zone, order + 1 + i) for i, a in enumerate(new)]
        self.write(values, self.store.next_id())
        for number, settings in saved.get("windows", {}).items():
            now = self.store.windows().get(number, {})
            self.store.set_windows(number, {k: v for k, v in settings.items() if k in now and now[k] != v})

    def write(self, values, next_id):
        """What comes down to the defaults isn't written, so that this account
        goes on following them when an update changes them."""
        defaults = self.store.defaults()
        if look(values) == look(defaults):
            values = {key: None for key in KEYS}
        else:
            values = {key: None if value == defaults[key] else value for key, value in values.items()}
        self.store.write(values, next_id)
