#!/usr/bin/python3
"""Make the part of the app catalog that ships in the image: the desktop apps in
Fedora's, Debian's and Ubuntu's repositories, what each one needs from the
system, and their icons.

    build-catalog.py OUT_DIR

Runs in its own stage of the Containerfile. A source that can't be read is left
out with a warning, so a problem at Debian, say, never stops an IndomitusOS update."""
# SPDX-License-Identifier: GPL-3.0-or-later

import gzip
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, "..", "indomitusos-boxes")]
import boxes  # noqa: E402  (for what counts as a part of the system)
import catalog  # noqa: E402

FEDORA_DATA = os.environ.get("FEDORA_APPSTREAM", "/usr/share/swcatalog")
# Repositories in Debian's format. The release must match the box's image in
# boxes.json. parts: {name: looked after by volunteers}. contents: the lists of
# files in every package, {part} being each of the parts.
ARCHIVES = {
    "debian": {
        "url": os.environ.get("DEBIAN_MIRROR", "http://deb.debian.org/debian"),
        "keyring": os.environ.get("DEBIAN_KEYRING", "/usr/share/keyrings/debian-archive-keyring.gpg"),
        "releases": ["trixie"], "parts": {"main": False},
        "contents": ["{part}/Contents-amd64.gz", "{part}/Contents-all.gz"],
    },
    "ubuntu": {
        "url": os.environ.get("UBUNTU_MIRROR", "http://archive.ubuntu.com/ubuntu"),
        "keyring": os.environ.get("UBUNTU_KEYRING", "/usr/share/keyrings/ubuntu-archive-keyring.gpg"),
        "releases": ["resolute", "resolute-updates"], "parts": {"main": False, "universe": True},
        "contents": ["Contents-amd64.gz"],
    },
}
RULES = json.load(open(os.path.join(HERE, "rules.json"), encoding="utf-8"))


def warn(text):
    print(f"::warning title=App catalog::{text}", flush=True)


# ---------------------------------------------------------------------------
# Debian and Ubuntu
# ---------------------------------------------------------------------------
class Release:
    """A release in an archive, or its updates."""

    def __init__(self, archive, name, folder):
        self.url, self.name, self.folder, self.sums = archive["url"], name, folder, {}
        signed = os.path.join(folder, f"{name}-InRelease")
        self.fetch(f"dists/{name}/InRelease", signed)
        clear = signed + ".clear"
        # Everything else is checked against the sums in this signed file. It can
        # carry several signatures; one by a key we have is enough, as for apt.
        said = subprocess.run(["gpgv", "--status-fd", "1", "--keyring", archive["keyring"], "--output", clear, signed],
                              capture_output=True, text=True).stdout
        if "[GNUPG:] VALIDSIG " not in said or "[GNUPG:] BADSIG " in said:
            raise ValueError(f"the signature on {name} isn't valid")
        section = None
        for line in open(clear, encoding="utf-8"):
            if not line.startswith(" "):
                section = line.split(":")[0]
            elif section == "SHA256":
                digest, _size, path = line.split()
                self.sums[path] = digest

    def fetch(self, path, target):
        for attempt in range(3):
            try:
                with urllib.request.urlopen(f"{self.url}/{path}", timeout=120) as r, open(target, "wb") as f:
                    shutil.copyfileobj(r, f)
                return
            except OSError:
                if attempt == 2:
                    raise

    def get(self, path):
        """A file from this release, checked against the signed list."""
        target = os.path.join(self.folder, f"{self.name}-{path.replace('/', '-')}")
        self.fetch(f"dists/{self.name}/{path}", target)
        with open(target, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != self.sums[path]:
                raise ValueError(f"{path} doesn't match the signed list")
        return target


def deb_packages(path):
    """{package: {field: value}} for the few fields needed."""
    wanted = {"Version", "Installed-Size", "Depends", "Pre-Depends"}
    found, now = {}, {}
    with lzma.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line == "\n":
                if now:
                    found[now["Package"]] = now
                now = {}
                continue
            field, _, value = line.partition(": ")
            if field in wanted or field == "Package":
                now[field] = value.strip()
    if now:
        found[now["Package"]] = now
    return found


def deb_needs(paths, packages):
    """{package: [parts of the system it brings]} from the archive's file lists."""
    files = {}
    names = re.compile(rb"[^\s,/]+(?=,|$)")
    # Only folders that can hold parts of the system: the rest is 98% of it.
    worth = re.compile(rb"(usr/)?lib(64)?/|etc/|boot/|usr/src/")
    for path in paths:
        with gzip.open(path) as f:
            for line in f:
                if not worth.match(line):
                    continue
                where, _, owners = line.rstrip().rpartition(b" ")
                for owner in names.findall(owners):
                    owner = owner.decode()
                    if owner in packages:
                        files.setdefault(owner, []).append("/" + where.strip().decode("utf-8", "replace"))
    return {p: parts for p, listed in files.items() if (parts := limits(listed))}


def deb_app(d, media):
    def text(field):
        value = d.get(field) or {}
        return catalog.squash(value.get("C") or value.get("en") or "") if isinstance(value, dict) else ""

    if d.get("Type") != "desktop-application" or not text("Name"):
        return None
    desc = (d.get("Description") or {}).get("C") or ""
    try:
        desc = catalog.plain_description(ET.fromstring(f"<d>{desc}</d>"))
    except ET.ParseError:
        desc = catalog.squash(re.sub(r"<[^>]+>", " ", desc))
    desc = catalog.with_bullets(desc)   # many come from plain package descriptions
    maker = (d.get("Developer") or {}).get("name") or d.get("DeveloperName") or {}
    sizes = {i["width"]: i["name"] for i in d.get("Icon", {}).get("cached", []) if i.get("scale", 1) == 1}
    keywords = d.get("Keywords") or {}
    app = {"id": catalog.base_id(d["ID"]), "name": text("Name"), "summary": text("Summary"), "desc": desc,
           "dev": catalog.squash(maker.get("C", "")), "lic": d.get("ProjectLicense", ""),
           "home": catalog.secure((d.get("Url") or {}).get("homepage", "")),
           "cats": d.get("Categories", []), "kw": [str(k) for k in (keywords.get("C") or [])][:20],
           "icon": next((f"{s}x{s}/{sizes[s]}" for s in (128, 64) if s in sizes), ""), "shots": [],
           "desktop": next(iter((d.get("Launchable") or {}).get("desktop-id", [])), ""),
           "ids": [catalog.base_id(i) for i in (d.get("Provides") or {}).get("ids", [])
                   + [r["id"] for r in d.get("Replaces") or [] if isinstance(r, dict) and "id" in r]],
           "ver": "", "pkg": d["Package"], "core": bool(d.get("CompulsoryForDesktops"))}
    for shot in d.get("Screenshots", []):
        images = [(i.get("width", 0), "thumbnail", i["url"]) for i in shot.get("thumbnails", [])]
        if shot.get("source-image"):
            images.append((shot["source-image"].get("width", 0), "source", shot["source-image"]["url"]))
        images = [(w, t, catalog.secure(u if "://" in u else f"{media}/{u}")) for w, t, u in images]
        images = [i for i in images if i[2]]
        if images:
            app["shots"].append(catalog._pick_sizes(images))
    return app


def deb(source, work, icons):
    import yaml
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    archive = ARCHIVES[source]
    apps, packages, tars = {}, {}, {}
    releases = [Release(archive, name, work) for name in archive["releases"]]
    for release in releases:   # updates come last, and win
        for part, community in archive["parts"].items():
            packages.update(deb_packages(release.get(f"{part}/binary-amd64/Packages.xz")))
            media = ""
            with gzip.open(release.get(f"{part}/dep11/Components-amd64.yml.gz"), "rt", encoding="utf-8") as f:
                for d in yaml.load_all(f, Loader=loader):
                    if d and "MediaBaseUrl" in d:
                        media = d["MediaBaseUrl"].rstrip("/")
                    app = d and deb_app(d, media)
                    if app:
                        app.update(src=source, community=community, _from=(release, part))
                        apps[app["id"]] = app
    lists = sorted({c.format(part=part) for c in archive["contents"] for part in archive["parts"]})
    needs = deb_needs([releases[0].get(c) for c in lists], {a["pkg"] for a in apps.values()})
    kept = []
    for app in apps.values():
        package = packages.get(app["pkg"])
        # Ubuntu's Firefox, Chromium and others are only a stand-in that installs
        # a snap, which can't work in a box.
        if not package or re.search(r"(^|[ ,|])snapd\b", package.get("Pre-Depends", "") + "," + package.get("Depends", "")):
            continue
        app["ver"] = re.sub(r"^\d+:", "", package["Version"])
        app["size"] = int(package.get("Installed-Size", 0))
        app["needs"] = needs.get(app["pkg"], [])
        if not belongs(app):
            continue
        release, part = app.pop("_from")
        size, _, name = app["icon"].partition("/")
        app["icon"] = ""
        if name:
            tar = (release, f"{part}/dep11/icons-{size}.tar.gz")
            if tar not in tars:
                with tarfile.open(release.get(tar[1])) as opened:
                    tars[tar] = {os.path.basename(m.name): opened.extractfile(m).read() for m in opened if m.isfile()}
            if name in tars[tar]:
                app["icon"] = save_icon(icons, tars[tar][name])
        kept.append(app)
    return kept


# ---------------------------------------------------------------------------
# Fedora
# ---------------------------------------------------------------------------
def fedora_packages(names):
    """{package: (version, size in KB, [files])} from the repositories."""
    found = {}
    for start in range(0, len(names), 400):
        out = subprocess.run(
            ["dnf", "-q", "repoquery", "--latest-limit=1", "--arch=x86_64,noarch",
             "--setopt=optional_metadata_types=filelists",
             "--qf", "\n@@%{name}\t%{version}-%{release}\t%{installsize}\n%{files}\n", *names[start:start + 400]],
            capture_output=True, text=True, check=True).stdout
        now = None
        for line in out.splitlines():
            if line.startswith("@@"):
                name, version, size = line[2:].split("\t")
                now = found[name] = (version, int(size or 0) // 1024, [])
            elif now and line.startswith("/"):
                now[2].append(line)
    return found


def fedora(icons):
    apps = []
    for path in sorted(os.listdir(os.path.join(FEDORA_DATA, "xml"))):
        if path.startswith("fedora"):
            apps += catalog.read_xml(os.path.join(FEDORA_DATA, "xml", path))
    apps = [a for a in apps if a["pkg"]]
    packages = fedora_packages(sorted({a["pkg"] for a in apps}))
    if not any(files for _v, _s, files in packages.values()):
        raise ValueError("the repositories gave no file lists")
    kept = []
    for app in apps:
        if app["pkg"] not in packages:   # retired since the catalog was made
            continue
        app["ver"], app["size"], files = packages[app["pkg"]]
        app["needs"] = limits(files)
        app["src"] = "fedora"
        if belongs(app):
            name = app["icon"]
            source = os.path.join(FEDORA_DATA, "icons", "fedora", name)
            app["icon"] = ""
            if name and os.path.isfile(source):
                with open(source, "rb") as f:
                    app["icon"] = save_icon(icons, f.read())
            kept.append(app)
    return kept


# ---------------------------------------------------------------------------
# Both
# ---------------------------------------------------------------------------
HIDE = [re.compile(p) for p in RULES["hide_packages"]]
HIDE_NAMES = re.compile("|".join(RULES["hide_names"]), re.I)


def limits(files):
    """What an app brings that only works on the system itself.

    Files that let an app ask for an administrator password don't count: many
    ordinary apps have one for a single menu item."""
    return boxes.system_parts([f for f in files if "/polkit-1/" not in f])


def belongs(app):
    """False for parts of a desktop or system, which make no sense in a box."""
    return not (app.pop("core") or set(app["cats"]) & set(RULES["hide_categories"])
                or HIDE_NAMES.search(app["name"]) or any(p.fullmatch(app["pkg"]) for p in HIDE))


def save_icon(folder, data):
    """Named after its contents: the same icon is often in several sources."""
    name = hashlib.sha256(data).hexdigest()[:24] + ".png"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    return name


def main():
    out = sys.argv[1]
    icons = os.path.join(out, "icons")
    os.makedirs(icons, exist_ok=True)
    everything = []
    for name, least in (("fedora", 500), ("debian", 1000), ("ubuntu", 1000)):
        with tempfile.TemporaryDirectory() as work:
            try:
                apps = fedora(icons) if name == "fedora" else deb(name, work, icons)
                if len(apps) < least:
                    raise ValueError(f"only {len(apps)} apps found")
            except Exception as e:   # one source must never stop the image
                detail = getattr(e, "stderr", "") or ""
                warn(f"{name.capitalize()}'s apps are missing from Software in this build: {e} {str(detail)[-300:]}")
                continue
        together = {}
        for app in apps:
            together[app["pkg"]] = together.get(app["pkg"], 0) + 1
        for app in apps:
            app["set"] = together[app["pkg"]]
        everything += apps
        print(f"{name.capitalize()}: {len(apps)} apps, {sum(bool(a['needs']) for a in apps)} of them limited in a box")
    everything.sort(key=lambda a: (a["src"], a["id"]))
    text = json.dumps({"apps": everything}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    # No date inside, so an unchanged catalog doesn't cost an update.
    with open(os.path.join(out, "repos.json.gz"), "wb") as f, gzip.GzipFile("", "wb", 9, f, 0) as z:
        z.write(text.encode())


if __name__ == "__main__":
    main()
