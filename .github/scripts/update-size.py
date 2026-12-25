#!/usr/bin/env python3
"""How much an installed system downloads to go from one image to the next.

Usage: update-size.py OLD-MANIFEST.json NEW-MANIFEST.json   (from "skopeo inspect --raw")
Prints Markdown for the build's summary page. Images are sent in layers, and
only the ones a system doesn't have yet are downloaded.
"""
import json
import sys


def layers(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f).get("layers") or []


def contents(layer):
    """What's in a layer, as far as its annotations say."""
    text = " ".join(str(v) for v in (layer.get("annotations") or {}).values())
    return text if len(text) <= 160 else text[:157] + "…"


def main(old, new):
    have = {layer["digest"] for layer in layers(old)}
    now = layers(new)
    if not have or not now:
        print("Couldn't compare with the previous image.")
        return
    fresh = sorted((x for x in now if x["digest"] not in have), key=lambda x: -x["size"])
    mb = lambda items: round(sum(x["size"] for x in items) / 1e6)
    print("## Update size\n")
    print(f"Going from the previous image to this one downloads **{mb(fresh)} MB** of {mb(now)} MB "
          f"({len(fresh)} of {len(now)} layers).\n")
    if fresh:
        print("| Largest new layers | MB |\n|---|---|")
        for layer in fresh[:12]:
            name = contents(layer).replace("|", "/").replace("\n", " ") or layer["digest"][7:19]
            print(f"| {name} | {layer['size'] / 1e6:.0f} |")


if __name__ == "__main__":
    main(*sys.argv[1:])
