#!/usr/bin/python3
"""Decides which urgent security notices this image can announce.

build_files/security-notices.json lists flaws serious enough that users should
restart soon. Each names the package with the fix and the version it's in. A
notice goes into the image only if the fix really is in it, so nobody is told
to restart for nothing. Installed systems then compare a new image's notices
with their own; any they don't have yet are why the update is urgent.

Usage: security-notices.py SOURCE.json OUTPUT.json
"""
import json
import re
import subprocess
import sys


def stop(message):
    sys.exit(f"build_files/security-notices.json: {message}")


def older(a, b):
    """Whether version a comes before b, by RPM's own rules."""
    for text in (a, b):
        if not re.fullmatch(r"[\w.+~^]+", text):
            stop(f"unusual version: {text}")
    out = subprocess.run(["rpm", "--eval", f'%{{lua:print(rpm.vercmp("{a}", "{b}"))}}'],
                         capture_output=True, text=True, check=True).stdout.strip()
    return int(out) < 0


def installed(package):
    """[(version, release)] of the package; empty if it isn't in the image."""
    run = subprocess.run(["rpm", "-q", "--qf", "%{VERSION} %{RELEASE}\n", package],
                         capture_output=True, text=True, check=False)
    return [tuple(line.split()) for line in run.stdout.splitlines()] if run.returncode == 0 else []


def has_fix(package, fixed):
    version, _, release = fixed.partition("-")
    for have_version, have_release in installed(package):
        if older(have_version, version):
            return False
        if release and not older(version, have_version) and older(have_release, release):
            return False
    return True


def check(notices):
    if not isinstance(notices, list):
        stop("must be a list")
    seen = set()
    for n in notices:
        if not isinstance(n, dict) or set(n) - {"id", "why", "package", "fixed", "cve"} \
                or not all(isinstance(n.get(k), str) for k in ("id", "why", "package", "fixed")):
            stop(f"each notice needs id, why, package and fixed (and cve if there is one): {n}")
        if not re.fullmatch(r"[a-z0-9-]{3,60}", n["id"]):
            stop(f"id may only have a-z, 0-9 and -: {n['id']}")
        if n["id"] in seen:
            stop(f"used twice: {n['id']}")
        seen.add(n["id"])
        if not 20 <= len(n["why"]) <= 200 or re.search(r"[<>&\n]", n["why"]):
            stop(f"why must be 20 to 200 characters, without < > or &: {n['id']}")


def main(source, output):
    with open(source, encoding="utf-8") as f:
        try:
            notices = json.load(f)
        except ValueError as e:
            stop(f"not valid JSON: {e}")
    check(notices)
    included = []
    for n in notices:
        if not installed(n["package"]):
            print(f"::warning::Security notice {n['id']}: {n['package']} isn't in the image, so it's left out.")
        elif not has_fix(n["package"], n["fixed"]):
            have = ", ".join("-".join(v) for v in installed(n["package"]))
            print(f"::warning::Security notice {n['id']}: not fixed yet. The image has {n['package']} {have}, "
                  f"the fix is in {n['fixed']}. Users aren't told until a build has it.")
        else:
            included.append({"id": n["id"], "why": n["why"]})
            print(f"Security notice {n['id']}: fixed in this image")
    with open(output, "w", encoding="utf-8") as f:
        json.dump(included, f, separators=(",", ":"))
        f.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
