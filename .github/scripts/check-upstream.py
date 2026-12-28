#!/usr/bin/python3
"""Looks for new versions of the apps IndomitusOS builds itself.

Reads every spec in build_files/packages/, asks each project for its newest
version, and asks OSV (https://osv.dev) for known security problems in the
versions we use. Also looks at what's pinned elsewhere: the container images
that builds use (PINNED), and who may sign Node.js releases. Run weekly by .github/workflows/check-upstream.yml.

A comment in a spec can change how it's checked:
  # upstream-check: series 1    only versions 1.x (we hold it back on purpose)
  # upstream-check: branch      compare with the newest commit, not a version

With --issue it keeps one GitHub issue up to date (needs gh and GH_TOKEN):
opened when something is found, commented on when that changes, closed when
everything is current. Without it, the report is only printed.
"""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

PACKAGES = "build_files/packages/*/*.spec"
# Where images are named by digest, as in quay.io/x/y@sha256:..., with "pinned
# 2026-12-28" in a comment above. Some have a new version every few days, so
# it's only said once ours is this old.
PINNED = ["Justfile", "image-template.env", *sorted(glob.glob(".github/workflows/*.yml"))]
RENEW_AFTER = 45 * 86400
NODE_KEYS = "build_files/packages/indomitusos-boxes/nodejs-keys.txt"
OURS = "https://github.com/IndomitusGroup/"
TITLE = "New versions of apps we build ourselves"
LABEL = "upstream-updates"
MARK = "<!-- upstream-check:"


def retry(func):
    """Try three times, so that a hiccup doesn't end up in the issue."""
    def wrapped(*args, **kwargs):
        for wait in (10, 30, None):
            try:
                return func(*args, **kwargs)
            except (OSError, subprocess.SubprocessError):
                if wait is None:
                    raise
                time.sleep(wait)
    return wrapped


@retry
def fetch_json(url, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "indomitusos"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def version(text):
    """(1, 2, 3) for "1.2.3" or "v1.2.3"; None for pre-releases and other tags."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)+)", text)
    return tuple(int(n) for n in m.group(1).split(".")) if m else None


@retry
def git(*args):
    return subprocess.run(["git", "ls-remote", *args], check=True, capture_output=True, text=True,
                          timeout=120, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout


def read_spec(path):
    with open(path) as f:
        text = f.read()

    def field(pattern):
        m = re.search(pattern, text, re.M)
        return m.group(1) if m else None
    return {"name": os.path.basename(path)[:-5], "path": path,
            "version": field(r"^Version:\s*(\S+)"), "url": field(r"^URL:\s*(\S+)"),
            "commit": field(r"^%global commit (\w+)"), "pypi": field(r"^%global pypi_name (\S+)"),
            "rule": field(r"^# upstream-check: (.+?)\s*$") or ""}


def newest(spec):
    """(newest version or commit, link) if it's newer than ours, else None."""
    url = spec["url"]
    if spec["rule"] == "branch":
        head = git(url, "HEAD").split()[0]
        if head == spec["commit"]:
            return None
        return f"commit {head[:10]}", f"{url}/compare/{spec['commit'][:10]}...{head[:10]}"
    if spec["pypi"]:
        releases = fetch_json(f"https://pypi.org/pypi/{spec['pypi']}/json")["releases"]
        names = [v for v, files in releases.items() if files and not all(f.get("yanked") for f in files)]
        link = f"https://pypi.org/project/{spec['pypi']}/#history"
    else:
        names = {line.split("refs/tags/")[1].removesuffix("^{}")
                 for line in git("--tags", url).splitlines()}
        link = f"{url}/tags"
    found = {version(n): n for n in names if version(n)}
    ours = version(spec["version"])
    if ours not in found:
        # Otherwise a change in how a project names its versions would look
        # like "nothing new" for ever.
        raise ValueError(f"our version, {spec['version']}, isn't in the project's list")
    if m := re.fullmatch(r"series ([\d.]+)", spec["rule"]):
        series = tuple(int(n) for n in m.group(1).split("."))
        found = {v: n for v, n in found.items() if v[:len(series)] == series}
    elif spec["rule"]:
        raise ValueError(f"unknown rule: {spec['rule']}")
    top = max(found)
    return (found[top], link) if top > ours else None


def advisories(spec):
    if spec["pypi"]:
        query = {"package": {"name": spec["pypi"], "ecosystem": "PyPI"}, "version": spec["version"]}
    elif spec["commit"]:
        query = {"commit": spec["commit"]}
    else:
        return []
    return [(v["id"], v.get("summary") or "no summary")
            for v in fetch_json("https://api.osv.dev/v1/query", query).get("vulns", [])]


@retry
def digest(image):
    """What an image's "latest" is now"""
    return subprocess.run(["skopeo", "inspect", "--no-tags", "--format", "{{.Digest}}", f"docker://{image}:latest"],
                          check=True, capture_output=True, text=True, timeout=120).stdout.strip()


def pinned_images():
    """[table row] for images that have a newer version than the one we use"""
    rows, seen = [], 0
    for path in PINNED:
        with open(path) as f:
            text = f.read()
        for found in re.finditer(r"\b(quay\.io/[\w./-]+)@(sha256:[0-9a-f]{64})", text):
            seen += 1
            image, ours = found.groups()
            when = re.findall(r"[Pp]inned (\d{4}-\d\d-\d\d)", text[:found.start()])
            if not when:
                raise ValueError(f"{path} doesn't say when {image} was pinned")
            if time.time() - time.mktime(time.strptime(when[-1], "%Y-%m-%d")) < RENEW_AFTER:
                continue
            now = digest(image)
            if now != ours:
                rows.append(f"| {image} (in `{path}`) | {ours[:19]}…, {when[-1]} | "
                            f"[`{now}`](https://{image.replace('quay.io', 'quay.io/repository', 1)}?tab=tags) |")
    if not seen:
        raise ValueError("no images named by digest were found")
    return rows


@retry
def fetch_text(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode()


def node_keys():
    """[table row] if someone we don't know of may sign Node.js releases now"""
    readme = fetch_text("https://raw.githubusercontent.com/nodejs/release-keys/HEAD/README.md")
    active = readme.partition("<!-- Active releasers keys -->")[2].partition("<!-- /Active releasers keys -->")[0]
    theirs = set(re.findall(r"`([0-9A-F]{40})`", active))
    with open(NODE_KEYS) as f:
        ours = set(re.findall(r"^[0-9A-F]{40}$", f.read(), re.M))
    if not theirs or not ours:
        raise ValueError("the list of keys couldn't be read")
    new = sorted(theirs - ours)
    return [f"| Keys for Node.js releases (`{NODE_KEYS}`) | {len(ours)} | [new: {', '.join(new)}]"
            "(https://github.com/nodejs/release-keys) |"] if new else []


def build_report():
    updates, security, errors, unreachable, checked = [], [], [], [], 0
    for name, look in (("images for building", pinned_images), ("keys for Node.js", node_keys)):
        try:
            updates += look()
        except (OSError, subprocess.SubprocessError) as e:
            unreachable.append(f"{name}: {e}")
        except Exception as e:
            errors.append(f"- {name}: {type(e).__name__}: {e}")
    for path in sorted(glob.glob(PACKAGES)):
        spec = read_spec(path)
        if (spec["url"] or "").startswith(OURS):
            continue
        checked += 1
        try:
            if result := newest(spec):
                ours = spec["commit"][:10] if spec["rule"] == "branch" else spec["version"]
                updates.append(f"| {spec['name']} | {ours} | [{result[0]}]({result[1]}) |")
        except (OSError, subprocess.SubprocessError) as e:
            unreachable.append(f"{spec['name']}: {e}")
        except Exception as e:
            errors.append(f"- {spec['name']}: {type(e).__name__}: {e}")
        try:
            security += [f"- **{spec['name']}** {spec['version']}: [{i}](https://osv.dev/vulnerability/{i}) {text}"
                         for i, text in advisories(spec)]
        except (OSError, subprocess.SubprocessError) as e:
            unreachable.append(f"{spec['name']} (security problems): {e}")
        except Exception as e:
            errors.append(f"- {spec['name']} (security problems): {type(e).__name__}: {e}")
    if not checked:
        sys.exit("No specs found; run this from the top of the repository.")
    if unreachable:
        # Half a report would drop things from the issue that still need doing.
        # Leave it as it is; the failed run sends an email.
        sys.exit("Couldn't reach everything, so the issue was left alone. Run this again later.\n"
                 + "\n".join(unreachable))
    parts = []
    if security:
        parts.append("### Known security problems in versions we ship\n\n" + "\n".join(security))
    if updates:
        parts.append("### New versions\n\n| Package | Ours | Newest |\n|---|---|---|\n" + "\n".join(updates)
                     + "\n\nTo update one, change `Version` and `commit` in its spec and add a changelog entry "
                       "(see \"Packages built by IndomitusOS\" in the README).")
    if errors:
        parts.append("### Couldn't check\n\n" + "\n".join(errors))
    print(f"Checked {checked} packages: {len(updates)} with a new version, "
          f"{len(security)} known security problems, {len(errors)} errors.")
    # What decides whether the issue has news: not error texts, which vary.
    news = [*security, *updates, *(e.split(":")[0] for e in errors)]
    return "\n\n".join(parts), hashlib.sha256("\n".join(news).encode()).hexdigest()[:16], bool(security)


def gh(*args, body=None):
    return subprocess.run(["gh", *args], check=True, text=True, input=body, stdout=subprocess.PIPE).stdout


def update_issue(report, fingerprint, urgent):
    found = json.loads(gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number,body"))
    issue = found[0] if found else None
    if not report:
        if issue:
            gh("issue", "close", str(issue["number"]), "--comment", "Everything we build is up to date.")
        return
    title = ("Security: " if urgent else "") + TITLE
    body = f"{report}\n\n{MARK} {fingerprint} -->\n"
    if not issue:
        gh("label", "create", LABEL, "--force", "--description", "Found by the weekly upstream check")
        assign = ["--assignee", os.environ["ASSIGNEE"]] if os.environ.get("ASSIGNEE") else []
        gh("issue", "create", "--title", title, "--label", LABEL, *assign, "--body-file", "-", body=body)
    elif f"{MARK} {fingerprint} -->" not in issue["body"]:
        # GitHub doesn't send email for edits, only for comments.
        gh("issue", "edit", str(issue["number"]), "--title", title, "--body-file", "-", body=body)
        gh("issue", "comment", str(issue["number"]), "--body-file", "-", body=f"The list has changed:\n\n{report}")


def main():
    report, fingerprint, urgent = build_report()
    print(report)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a") as f:
            f.write((report or "Everything we build ourselves is up to date.") + "\n")
    if "--issue" in sys.argv:
        update_issue(report, fingerprint, urgent)


if __name__ == "__main__":
    main()
