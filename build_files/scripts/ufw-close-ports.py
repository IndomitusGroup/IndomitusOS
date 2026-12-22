#!/usr/bin/python3
"""Close every port ufw opens by default. Users open what they want.

Fedora's ufw comes with two user rules (SSH and mDNS allowed in), and its
built-in rules also let mDNS (UDP 5353) and SSDP/UPnP (UDP 1900) in. This
removes the first and comments out the second, in ufw's live files and in
the templates "ufw reset" restores. A missing file is an error, so a change
in Fedora's file locations stops the build instead of leaving ports open.

What stays, because networking needs it: replies to connections this
computer made, DHCP replies, ping, and IPv6's own control messages.
"""
import re
import sys

LIVE, TEMPLATES = "/var/lib/ufw", "/usr/share/ufw/iptables"
RULES = "/etc/ufw"
# Only rules for a port; never ufw's own "limit" and logging lines.
USER_RULE = re.compile(r"^-A ufw6?-user-(input|output|forward)\b")
DISCOVERY = re.compile(r"^-A \S*before-input .*--dport (5353|1900)\b.*-j ACCEPT")


def close_user_rules(text):
    """Drop each "### tuple ###" line and the rules directly under it."""
    out, in_block, dropped = [], False, 0
    for line in text.split("\n"):
        if line.startswith("### tuple ###"):
            in_block, dropped = True, dropped + 1
        elif in_block and USER_RULE.match(line):
            pass
        else:
            in_block = False
            out.append(line)
    return "\n".join(out), dropped


def close_discovery(text):
    out, closed = [], 0
    for line in text.split("\n"):
        if DISCOVERY.match(line):
            line, closed = "# (closed by IndomitusOS) " + line, closed + 1
        out.append(line)
    return "\n".join(out), closed


def main(root=""):
    open_rules = 0
    for folder in (LIVE, TEMPLATES):
        for name in ("user.rules", "user6.rules"):
            open_rules += apply(f"{root}{folder}/{name}", close_user_rules)
    for folder in (RULES, TEMPLATES):
        for name in ("before.rules", "before6.rules"):
            apply(f"{root}{folder}/{name}", close_discovery)


def apply(path, change):
    with open(path) as f:
        text = f.read()
    new, count = change(text)
    with open(path, "w") as f:
        f.write(new)
    again = change(new)[1]
    print(f"{path}: closed {count}")
    if again:
        sys.exit(f"{path}: {again} rule(s) still open")
    return count


if __name__ == "__main__":
    main(*sys.argv[1:])
