#!/usr/bin/python3
"""Remove the "allow SSH from anywhere" rule from ufw's saved rules.

Fedora's ufw package comes with SSH allowed in. IndomitusOS is a desktop
with no SSH server running by default, so incoming SSH stays blocked like
everything else; users who need it can allow it in Gufw. Other rules (such
as mDNS, used to find printers on the network) are kept.

ufw keeps each rule as a block that starts with a "### tuple ###" line and
ends at the next blank line.
"""
import sys

def is_ssh(block):
    head = block[0]
    return "dapp_SSH" in "".join(block) or head.rstrip().split(" ")[-3:-2] == ["SSH"]

for path in sys.argv[1:]:
    try:
        lines = open(path).read().split("\n")
    except FileNotFoundError:
        print(f"{path}: not found, nothing to change")
        continue
    out, i, dropped = [], 0, 0
    while i < len(lines):
        if lines[i].startswith("### tuple ###"):
            j = i
            while j < len(lines) and lines[j].strip():
                j += 1
            block = lines[i:j]
            if is_ssh(block):
                dropped += 1
                i = j + 1 if j < len(lines) else j   # also drop the blank line after it
                continue
            out.extend(block)
            i = j
        else:
            out.append(lines[i])
            i += 1
    open(path, "w").write("\n".join(out))
    print(f"{path}: removed {dropped} SSH rule(s)")
