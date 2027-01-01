# The app catalog behind Armory: reads what Flathub, Fedora, Debian and Ubuntu
# publish about their apps, turns it into one entry per app, and searches it.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# All of them use AppStream, a standard for describing apps. Flathub's comes
# from Flatpak itself, which keeps it up to date. The others are put into the
# image when it's built (see build-catalog.py), so searching works offline and
# never tells anyone what you search for.

import configparser
import glob
import gzip
import hashlib
import json
import os
import re
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET

DATA_DIR = os.environ.get("INDOMITUSOS_ARMORY_DATA", "/usr/share/indomitusos-armory")
FLATPAK_DIRS = os.environ.get("INDOMITUSOS_FLATPAK_DIRS") or os.pathsep.join(
    ["/var/lib/flatpak", os.path.expanduser("~/.local/share/flatpak")])
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "indomitusos-armory")
CACHE_VERSION = 2

SOURCES = ("flatpak", "fedora", "debian", "ubuntu")
# The app box each repository's apps go into (see boxes.json)
BOXES = {"fedora": "fedora-apps", "debian": "debian-apps", "ubuntu": "ubuntu-apps"}


def rank(offer):
    """Which source to recommend: the lowest.

    A Flatpak comes first, because it's updated with everything else and has
    limits on what it can open. Then Fedora, which IndomitusOS is built from.
    Debian's security team looks after all of Debian, and Ubuntu's only after
    a small part of Ubuntu, so that part goes before Debian and the rest after."""
    if offer["src"] == "ubuntu":
        return 4 if offer.get("community") else 2
    return {"flatpak": 0, "fedora": 1, "debian": 3}[offer["src"]]


CATEGORIES = [
    ("internet", "Internet", "web-browser-symbolic", {"Network", "WebBrowser", "Email"}),
    ("office", "Office", "x-office-document-symbolic", {"Office"}),
    ("graphics", "Graphics and Photos", "applications-graphics-symbolic", {"Graphics", "Photography"}),
    ("media", "Music and Video", "applications-multimedia-symbolic", {"AudioVideo", "Audio", "Video"}),
    ("games", "Games", "applications-games-symbolic", {"Game"}),
    ("science", "Education and Science", "applications-science-symbolic", {"Education", "Science"}),
    ("development", "Development", "utilities-terminal-symbolic", {"Development"}),
    ("utilities", "Utilities", "applications-utilities-symbolic", {"Utility"}),
    ("system", "System", "applications-system-symbolic", {"System", "Settings"}),
]


# ---------------------------------------------------------------------------
# Reading AppStream
# ---------------------------------------------------------------------------
def squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def plain_description(root):
    """A description's paragraphs and lists as plain text."""
    parts = []
    for child in root:
        if child.tag in ("p", "h1", "h2", "h3"):
            parts.append(squash("".join(child.itertext())))
        elif child.tag in ("ul", "ol"):
            items = [squash("".join(li.itertext())) for li in child if li.tag == "li"]
            parts.append("\n".join(f"• {i}" for i in items if i))
    return "\n\n".join(p for p in parts if p)


def with_bullets(text):
    """Turn "Features: - one - two - three" back into the list it was."""
    parts = []
    for paragraph in text.split("\n\n"):
        items = re.split(r"(?:^|\s+)[-*•]\s+", paragraph)
        if len(items) > 3 and "\n" not in paragraph:
            paragraph = "\n".join(filter(None, [items[0]] + [f"• {i}" for i in items[1:] if i]))
        parts.append(paragraph)
    return "\n\n".join(parts)


def secure(url):
    return url if isinstance(url, str) and url.startswith("https://") else ""


def base_id(name):
    return name[:-8] if name.endswith(".desktop") else name


def _untranslated(node, tag):
    return [e for e in node.findall(tag) if "{http://www.w3.org/XML/1998/namespace}lang" not in e.attrib]


def _first(node, tag):
    found = _untranslated(node, tag)
    return squash("".join(found[0].itertext())) if found else ""


def _xml_app(node, media):
    if node.get("type") not in ("desktop", "desktop-application"):
        return None
    app = {"id": base_id(_first(node, "id")), "name": _first(node, "name"), "summary": _first(node, "summary"),
           "desc": "", "dev": "", "lic": _first(node, "project_license"), "home": "", "cats": [], "kw": [],
           "icon": "", "shots": [], "desktop": "", "ids": [], "ver": ""}
    if not app["id"] or not app["name"]:
        return None
    described = _untranslated(node, "description")
    if described:
        # Translated paragraphs sit beside the originals in some catalogs.
        for part in list(described[0]):
            if "{http://www.w3.org/XML/1998/namespace}lang" in part.attrib:
                described[0].remove(part)
        app["desc"] = plain_description(described[0])
    maker = node.find("developer")
    app["dev"] = (_first(maker, "name") if maker is not None else "") or _first(node, "developer_name")
    for url in node.findall("url"):
        if url.get("type") == "homepage":
            app["home"] = secure(squash(url.text))
    app["cats"] = [squash(c.text) for c in node.findall("categories/category") if c.text]
    app["kw"] = [squash(k.text) for k in node.findall("keywords/keyword")
                 if k.text and "{http://www.w3.org/XML/1998/namespace}lang" not in k.attrib][:20]
    for launch in node.findall("launchable"):
        if launch.get("type") == "desktop-id" and not app["desktop"]:
            app["desktop"] = squash(launch.text)
    app["ids"] = [base_id(squash(i.text)) for i in node.findall("provides/id") + node.findall("replaces/id") if i.text]
    icons = {i.get("width", "64"): squash(i.text) for i in node.findall("icon")
             if i.get("type") == "cached" and i.get("scale", "1") == "1" and i.text}
    app["icon"] = next((f"{s}x{s}/{icons[s]}" for s in ("128", "64") if s in icons), "")
    for shot in node.findall("screenshots/screenshot"):
        images = []
        for image in _untranslated(shot, "image"):
            url = squash(image.text)
            url = secure(url if "://" in url else f"{media}/{url}" if media else "")
            if url:
                images.append((int(image.get("width") or 0), image.get("type"), url))
        if images:
            app["shots"].append(_pick_sizes(images))
    releases = node.findall("releases/release")
    app["ver"] = releases[0].get("version", "") if releases else ""
    app["pkg"] = _first(node, "pkgname")
    for bundle in node.findall("bundle"):
        # The name Flatpak installs it by, which can differ from the entry's ID
        # (and can really end in .desktop, like org.telegram.desktop).
        if bundle.get("type") == "flatpak" and (bundle.text or "").count("/") == 3:
            app["id"] = squash(bundle.text).split("/")[1]
    for value in node.findall("custom/value") + node.findall("metadata/value"):
        if value.get("key") == "flathub::verification::verified" and value.text == "true":
            app["verified"] = True
    app["core"] = node.find("compulsory_for_desktop") is not None
    return app


def _pick_sizes(images):
    """[small, large] addresses from [(width, type, url)]."""
    images = sorted(images, key=lambda i: i[0])
    small = next((u for w, _t, u in images if w >= 600), images[-1][2])
    large = next((u for w, _t, u in images if w >= 1200), None) \
        or next((u for _w, t, u in images if t == "source"), images[-1][2])
    return [small, large]


def read_xml(path):
    """Every desktop app in an AppStream XML file."""
    opener = gzip.open if path.endswith(".gz") else open
    apps, media = [], ""
    with opener(path, "rb") as f:
        depth, root = 0, None
        for event, node in ET.iterparse(f, events=("start", "end")):
            if event == "start":
                if root is None:
                    root = node
                    media = (node.get("media_baseurl") or "").rstrip("/")
                depth += 1
                continue
            depth -= 1
            if depth == 1 and node.tag == "component":
                app = _xml_app(node, media)
                if app:
                    apps.append(app)
                root.clear()   # these files are large; keep only what's needed
    return apps


# ---------------------------------------------------------------------------
# Loading the sources on a running system
# ---------------------------------------------------------------------------
def load_repos():
    """The repositories' apps, from the image."""
    try:
        with gzip.open(os.path.join(DATA_DIR, "repos.json.gz"), "rt", encoding="utf-8") as f:
            return json.load(f)["apps"]
    except (OSError, ValueError, KeyError):
        return []


def _remotes(base):
    """{remote: address} of one Flatpak installation"""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(os.path.join(base, "repo", "config"), encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        return {}
    found = {}
    for section in parser.sections():
        name = re.fullmatch(r'remote "(.+)"', section)
        if name and parser.has_option(section, "url"):
            found[name[1]] = parser.get(section, "url").strip().strip('"')
    return found


def flatpak_sources():
    """Every Flatpak source whose app list is here, as {"where": "system" or
    "user", "remote", "url", "folder"}. A person can have sources that only
    they have, and those can be called the same as one of the system's. So
    what's read, shown and installed always goes by all of this together, and
    never by the name alone."""
    found, places = [], FLATPAK_DIRS.split(os.pathsep)
    system = _remotes(places[0])
    for number, base in enumerate(places):
        for remote, url in sorted(_remotes(base).items()):
            folder = os.path.join(base, "appstream", remote, os.uname().machine, "active")
            if not os.path.exists(os.path.join(folder, "appstream.xml.gz")):
                continue
            # The same source as the system's: once is enough, and it's
            # installed for everybody.
            same = number and remote in system and same_place(url, system[remote])
            if same and any(s["where"] == "system" and s["remote"] == remote for s in found):
                continue
            found.append({"where": "user" if number and not same else "system", "remote": remote, "url": url, "folder": folder})
    return found


# On a new system, this service adds Flathub as soon as there's a connection.
# When running from the USB stick, it's masked: a link to /dev/null.
UNITS = os.environ.get("INDOMITUSOS_UNITS", "/etc/systemd/system")
FLATHUB_ADDED = os.environ.get("INDOMITUSOS_FLATHUB_ADDED", "/var/lib/flatpak/.indomitusos-flathub-added")


def flathub_set_up():
    return any(is_flathub(url) for base in FLATPAK_DIRS.split(os.pathsep) for url in _remotes(base).values())


def flathub_expected():
    """Whether Flathub's list of apps isn't here yet, but will be"""
    return not any(is_flathub(s["url"]) for s in flatpak_sources()) and (
        flathub_set_up() or not os.path.exists(FLATHUB_ADDED)
        and os.path.lexists(os.path.join(UNITS, "multi-user.target.wants/indomitusos-flathub.service"))
        and not os.path.lexists(os.path.join(UNITS, "indomitusos-flathub.service")))


def _address(url):
    """What makes two addresses the same: upper and lower case don't matter in
    a server's name, but do in what comes after it."""
    parts = urllib.parse.urlsplit(url.strip().removeprefix("oci+"))
    return parts.scheme.casefold(), parts.netloc.casefold(), parts.path.rstrip("/"), parts.query


def same_place(one, other):
    return bool(one and other) and _address(one) == _address(other)


FLATHUB = re.compile(r"https://(dl\.)?flathub\.org/", re.I)


def is_flathub(url):
    return bool(FLATHUB.match(url or ""))


def link_fits(url, link):
    """Whether a link on a website to an app can be about this source. It only
    says which server has the app, not which source it belongs to."""
    return is_flathub(url) if is_flathub(link) else _address(url)[:2] == _address(link)[:2]


def load_flatpaks():
    apps = []
    for source in flatpak_sources():
        # "Verified" is what Flathub says about its own apps. In another
        # source's list it's only something that source wrote there.
        flathub, folder = is_flathub(source["url"]), source["folder"]
        path = os.path.join(folder, "appstream.xml.gz")
        # The folder is a link to a checkout named after its contents.
        stamp = hashlib.sha256(f"{CACHE_VERSION} {os.path.realpath(path)} {os.path.getsize(path)}".encode()).hexdigest()[:20]
        name = f"flatpak-{source['where']}-{source['remote']}"
        cached = os.path.join(CACHE, f"{name}-{stamp}.json")
        try:
            with open(cached, encoding="utf-8") as f:
                here = json.load(f)
        except (OSError, ValueError):
            try:
                here = read_xml(path)
            except (OSError, ET.ParseError, EOFError):
                continue
            _save_cache(cached, f"{glob.escape(name)}-{'[0-9a-f]' * 20}.json", here)
        for app in here:
            app.update(src="flatpak", flathub=flathub, **{k: source[k] for k in ("remote", "where", "url")})
            if not flathub:
                app.pop("verified", None)
            app["icon"] = os.path.join(folder, "icons", app["icon"]) if app["icon"] else ""
            apps.append(app)
    return apps


def _save_cache(path, old, data):
    try:
        os.makedirs(CACHE, exist_ok=True)
        for stale in glob.glob(os.path.join(CACHE, old)):
            os.unlink(stale)
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(path + ".new", path)
    except OSError:
        pass   # only a speed-up


def flatpaks_checked():
    """{a source's file: when Flatpak last looked for a newer app list there}"""
    found = {}
    for base in FLATPAK_DIRS.split(os.pathsep):
        for path in glob.glob(os.path.join(base, "appstream", "*", os.uname().machine, ".timestamp")):
            try:
                found[path] = os.path.getmtime(path)
            except OSError:
                pass
    return found


def refresh_flatpaks():
    """Get the newest app lists from Flatpak's sources. Returns whether any
    source could be reached, and whether anything is new."""
    def lists():
        return [(s["where"], s["remote"], s["url"], os.path.realpath(s["folder"])) for s in flatpak_sources()]
    checked, before = flatpaks_checked(), lists()
    try:
        subprocess.run(["flatpak", "update", "--appstream"], stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return flatpaks_checked() != checked, lists() != before


# ---------------------------------------------------------------------------
# One entry per app
# ---------------------------------------------------------------------------
def key(text):
    return re.sub(r"[\W_]+", "", (text or "").casefold())


def _site(url):
    return re.sub(r"^www\.", "", url.split("://", 1)[-1].casefold()).rstrip("/")


# Names several unrelated apps share
COMMON_NAMES = {"calculator", "calendar", "camera", "clock", "clocks", "contacts", "files", "image viewer",
                "mail", "maps", "music", "notes", "photos", "player", "recorder", "terminal", "text editor",
                "tasks", "timer", "todo", "video player", "videos", "weather", "chess", "sudoku", "mines", "tetris"}


def merge(offers):
    """Group offers of the same app. Returns entries, each with its offers best first."""
    parent = list(range(len(offers)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, offer in enumerate(offers):
        name, last = key(offer["name"]), key(base_id(offer["id"]).rpartition(".")[2])
        marks = {("id", base_id(x).casefold()) for x in [offer["id"], offer["desktop"], *offer["ids"]] if x}
        # The same name alone isn't enough: a second sign has to agree.
        if offer["name"].casefold() not in COMMON_NAMES and len(name) > 2:
            if last == name or key(offer.get("pkg")) == name:
                marks.add(("name", name))
            if offer["home"]:
                marks.add(("site", name, _site(offer["home"])))
        for mark in marks:
            if mark in seen:
                parent[find(i)] = find(seen[mark])
            else:
                seen[mark] = i

    groups = {}
    for i, offer in enumerate(offers):
        groups.setdefault(find(i), []).append(offer)
    return [Entry(g) for g in groups.values()]


def stem(word):
    """The part of a search word that should match: "editor" finds "edit"."""
    return re.sub(r"(ors?|ers?|ing|s)$", "", word) if len(word) > 5 else word


class Entry:
    """One app, and the places it can come from."""

    def __init__(self, offers):
        best = {}
        # One offer per source; the one with system parts loses to one without.
        for o in sorted(offers, key=lambda o: (rank(o), bool(o.get("needs")),
                                               not o.get("verified"), not o.get("flathub"), o.get("where") == "user", o["id"])):
            best.setdefault((o["src"], o.get("where"), o.get("remote", "")), o)
        # An offer that won't fully work goes behind one that will.
        self.offers = sorted(best.values(), key=lambda o: (bool(o.get("needs")), rank(o)))
        main = self.offers[0]
        self.id, self.name = main["id"], main["name"]
        self.summary = self._any("summary")
        self.desc = max((o["desc"] for o in self.offers[:1]), key=len) or self._any("desc")
        self.dev, self.home, self.lic = self._any("dev"), self._any("home"), self._any("lic")
        self.icon = self._any("icon")
        self.shots = self._any("shots") or []
        cats = {c for o in self.offers for c in o["cats"]}
        self.categories = [c[0] for c in CATEGORIES if c[3] & cats] or ["utilities"]
        self._name = self.name.casefold()
        self._names = {o["name"].casefold() for o in self.offers} | \
                      {(o.get("pkg") or "").casefold() for o in self.offers} | {base_id(self.id).rpartition(".")[2].casefold()}
        self._words = " ".join([self._name, *(k.casefold() for o in self.offers for k in o["kw"])])
        self._summary = " ".join(o["summary"].casefold() for o in self.offers)
        self._desc = self.desc.casefold()
        self._sort = self.name.casefold()
        # How well known an app is: nobody publishes that offline, but good ones
        # tend to be in several places and to have screenshots.
        self.weight = 2 * len({o["src"] for o in self.offers}) + bool(self.shots) + bool(main.get("verified")) \
            + ("flatpak" == main["src"]) - 3 * bool(main.get("needs"))

    def _any(self, field):
        return next((o[field] for o in self.offers if o.get(field)), "")

    def score(self, words, stems):
        """How well this app answers a search, or 0. stems: [(start of a word,
        the pattern that finds it)]"""
        total, query = 0, " ".join(words)
        # Most apps don't have the word at all, and this finds that out fastest.
        for start, _pattern in stems:
            if start not in self._words and start not in self._summary and start not in self._desc \
                    and not any(start in n for n in self._names):
                return 0
        if query in self._names:
            total += 200
        elif any(n.startswith(query) for n in self._names):
            total += 100
        for word, pattern in stems:
            if pattern.search(self._name):
                total += 40
            elif any(word in n for n in self._names):
                total += 25
            elif pattern.search(self._words):
                total += 20
            elif pattern.search(self._summary):
                total += 15
            elif len(word) > 3 and pattern.search(self._desc):
                total += 4
            else:
                return 0
        if len(words) > 1 and query in self._summary:
            total += 20
        return total + 3 * self.weight


class Catalog:
    def __init__(self, offers, rules):
        self.rules = rules
        self.entries = merge(offers)
        self.entries.sort(key=lambda e: (-e.weight, e.name.casefold()))
        self.by_id = {}
        for entry in self.entries:
            for offer in entry.offers:
                self.by_id.setdefault(offer["id"].casefold(), entry)

    @classmethod
    def load(cls):
        try:
            with open(os.path.join(DATA_DIR, "rules.json"), encoding="utf-8") as f:
                rules = json.load(f)
        except (OSError, ValueError):
            rules = {}
        return cls(load_flatpaks() + load_repos(), rules)

    def search(self, text, category=None):
        words = text.casefold().split()
        if not words:
            return []
        stems = [(start, re.compile(rf"\b{re.escape(start)}")) for start in map(stem, words)]
        scored = [(-e.score(words, stems), e._sort, n) for n, e in enumerate(self.entries)
                  if category is None or category in e.categories]
        return [self.entries[n] for _s, _name, n in sorted(s for s in scored if s[0])]

    def category(self, name):
        return [e for e in self.entries if name in e.categories]

    def popular(self):
        """The hand-picked apps for the front page that are really available."""
        found = [self.by_id.get(i.casefold()) for i in self.rules.get("popular", [])]
        return list(dict.fromkeys(e for e in found if e))

    def counts(self):
        """What each source adds, for `indomitusos-armory --stats`."""
        only = {s: 0 for s in SOURCES}
        having = {s: 0 for s in SOURCES}
        for entry in self.entries:
            sources = {o["src"] for o in entry.offers}
            for source in sources:
                having[source] += 1
            if len(sources) == 1:
                only[sources.pop()] += 1
        return {"apps": len(self.entries), "having": having, "only": only,
                "limited": sum(bool(e.offers[0].get("needs")) for e in self.entries)}
