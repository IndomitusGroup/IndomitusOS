#!/usr/bin/env python3
"""Keep the Add Printer window (system-config-printer) from freezing.

When an HP printer on the network is chosen, it runs HP's hp-makeuri and stands
still until that's done. Version 1.5.18 also gives it the name that the printer
announces its service with (Photosmart%206520._ipp._tcp.local) in place of the
printer's address, so it never finds anything. Newer versions look up the
address, but still wait for as long as it takes.

This skips the tools that need an address if there is none, and gives any of
them ten seconds. The printer is then set up without HP's driver, which is how
printers that announce themselves like this are meant to be used.
"""
import py_compile
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "/usr/share/system-config-printer/newprinter.py"
with open(path, encoding="utf-8") as f:
    text = f.read()


def change(what, pattern, new):
    global text
    text, count = re.subn(pattern, new, text, flags=re.M)
    if not count:
        # Nothing breaks without it, so a new version doesn't stop the build.
        print(f"::warning::The Add Printer window may freeze: {what} has changed. See {sys.argv[0]}")


change("importing subprocess", r"^import subprocess$", """import subprocess

def ask_tool (process):
    # IndomitusOS: the window can't do anything while it waits for this
    try:
        return process.communicate (timeout=10)
    except subprocess.TimeoutExpired:
        process.kill ()
        process.wait ()     # not for programs it started, which may be stuck too
        raise""")
change("waiting for tools", r"\(stdout, stderr\) = p\.communicate \(\)", "(stdout, stderr) = ask_tool (p)")
change("asking HP's tools", r"^( +)def get_hplip_uri_for_network_printer ?\(self, host, mode\):$",
       r"""\g<0>
\1    if "._tcp" in host.lower ():    # IndomitusOS: the name of a service, not an address
\1        return None""")
change("asking for the model", r"^( +)if host:(?=\n +args = \[\"/usr/lib/cups/backend/snmp\", host\])",
       r"""\1if host and "._tcp" not in host.lower ():    # IndomitusOS: not the name of a service""")
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
py_compile.compile(path, doraise=True)
