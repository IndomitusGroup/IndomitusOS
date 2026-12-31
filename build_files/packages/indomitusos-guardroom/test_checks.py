#!/usr/bin/python3
# Tests for Guardroom's checks, against made-up systems. Run in every build.
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import shutil
import subprocess
import tempfile
import time
import tracemalloc
import unittest

import checks
from checks import CHOSEN, GOOD, LOOK, NOTE, UNKNOWN

IMAGE = "ghcr.io/indomitusgroup/indomitusos"
RULES = "kernel.kptr_restrict = 2\n-dev.tty.legacy_tiocsti = 0\nkernel.yama.ptrace_scope = 1\nvm.max_map_count = 1048576\n"
ZONE = """{name}{about}
  target: {target}
  icmp-block-inversion: no
  interfaces: {interfaces}
  sources: 
  services: {services}
  ports: {ports}
  protocols: 
  forward: no
  masquerade: no
  forward-ports: 
  source-ports: 
  icmp-blocks: 
  rich rules: {rules}
"""
FLATHUB_APP = "[Application]\nname={}\n\n[Context]\nshared=network;\nfilesystems={}\n\n[Session Bus Policy]\n{}\n"


class System(unittest.TestCase):
    """A healthy computer. Each test changes something."""
    SIGNED = [{"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/indomitusos.pub"}]

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        checks.ROOT, checks.HOME, checks.CONFIG = self.root, "/home/pat", f"{self.root}/guardroom.json"
        os.environ.pop("XDG_DATA_HOME", None)
        self.said = {
            "rpm-ostree status": self.deployment(f"ostree-unverified-registry:{IMAGE}:latest"),
            "systemctl show": {"firewalld.service": "active", "sshd.service": "inactive", "clamav-freshclam.service": "active"},
            "ss": "udp UNCONN 0 0 0.0.0.0:5353 0.0.0.0:*\nudp UNCONN 0 0 [::]:5353 [::]:*\n"
                  "udp UNCONN 0 0 127.0.0.53%lo:53 0.0.0.0:*\ntcp LISTEN 0 9 127.0.0.1:631 0.0.0.0:*\n"
                  "tcp LISTEN 0 9 [::1]:631 [::]:*\n",
            "ps": "systemd\nbash\ncinnamon\n",
            "loginctl list-sessions": "2 1000 pat seat0 1234 user tty7 no -\nc1 990 lightdm seat0 900 greeter - no -\n",
            "loginctl show-session": {"2": "Name=pat\nRemote=no\nRemoteHost=\nClass=user\n",
                                      "c1": "Name=lightdm\nRemote=no\nClass=greeter\n",
                                      "5": "Name=sam\nRemote=yes\nRemoteHost=192.168.1.9\nClass=user\n",
                                      "6": "Name=kim\nRemote=no\nClass=user\n"},
            "findmnt": "/dev/mapper/luks-1234[/ostree/deploy]\n",
            "lsblk": "crypt\npart\ndisk\n",
            "getent": "wheel:x:10:pat\n",
        }
        self.real, checks.run = checks.run, self.run_
        self.addCleanup(setattr, checks, "run", self.real)
        self.status()
        self.put("/etc/containers/policy.json", json.dumps({
            "default": [{"type": "reject"}],
            "transports": {"docker": {IMAGE: self.SIGNED,
                                      "": [{"type": "insecureAcceptAnything"}]}}}))
        self.put("/etc/pki/containers/indomitusos.pub", "KEY")
        self.put("/usr/etc/pki/containers/indomitusos.pub", "KEY\n")
        self.zones()
        self.put("/usr/lib/firewalld/services/syncthing.xml", '<service><port protocol="tcp" port="22000"/>'
                 '<port port="21027" protocol="udp"/></service>')
        self.put("/usr/lib/firewalld/services/ssh.xml", '<service><port protocol="tcp" port="22"/></service>')
        self.put("/usr/lib/firewalld/services/samba.xml", '<service><include service="samba-client"/><port protocol="tcp" port="445"/></service>')
        self.put("/usr/lib/firewalld/services/samba-client.xml", '<service><include service="samba"/><port protocol="udp" port="137-138"/></service>')
        self.put("/sys/firmware/efi/efivars/SecureBoot-8be4df61", b"\x06\0\0\0\x01")
        self.put("/usr/share/lightdm/lightdm.conf.d/50.conf", "[Seat:*]\n#autologin-user=\nuser-session=x\n")
        self.put("/etc/lightdm/lightdm.conf", "[Seat:*]\n# autologin-user = nobody\n")
        self.put("/sys/fs/selinux/enforce", "1")
        self.put("/usr/lib/sysctl.d/60-indomitusos-hardening.conf", RULES)
        self.put("/proc/sys/kernel/kptr_restrict", "2\n")
        self.put("/proc/sys/kernel/yama/ptrace_scope", "1\n")
        self.put("/proc/sys/dev/tty/legacy_tiocsti", "0\n")
        self.put("/proc/sys/vm/max_map_count", "65530\n")
        self.signatures(1)
        self.app("org.gnome.Chess", "xdg-download;")
        self.put("/etc/pki/ca-trust/source/anchors/.keep", "")
        self.put("/etc/pki/ca-trust/source/README", "x")

    # -- Helpers ------------------------------------------------------------
    def put(self, path, text):
        os.makedirs(os.path.dirname(self.root + path), exist_ok=True)
        with open(self.root + path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())

    def drop(self, path):
        full = self.root + path
        (shutil.rmtree if os.path.isdir(full) else os.unlink)(full)

    def zones(self, public="", home="", ports="", target="default", rules="", more=""):
        self.said["firewall-cmd --get-default-zone"] = "public\n"
        zone = lambda name, about="", target="default", interfaces="", services="", ports="", rules="": ZONE.format(  # noqa: E731
            name=name, about=about, target=target, interfaces=interfaces, services="dhcpv6-client " + services, ports=ports,
            rules=rules)
        self.said["firewall-cmd --list-all-zones"] = "\n".join((
            zone("block", target="%%REJECT%%"), zone("home", services=home), zone("trusted", target="ACCEPT"),
            # For hotspots. NetworkManager brings it, always with this rule.
            zone("nm-shared", services="dhcp dns ssh", rules="\n\trule priority=\"32767\" reject"),
            zone("work", services="ssh mdns"),      # Fedora's, and not used by any network
            zone("public", " (default, active)", target, "wlp1s0", public, ports, rules), more))

    def status(self, **more):
        self.put("/run/indomitusos/updates.json", json.dumps(
            {"checked": int(time.time()) - 600, "system": "none", "urgent": [], "flatpak_updates": 0,
             "flatpak_checked": int(time.time()) - 600, **more}))

    def signatures(self, days):
        made = time.strftime("%d %b %Y %H-%M", time.localtime(time.time() - days * 86400))
        self.put("/var/lib/clamav/daily.cvd", f"ClamAV-VDB:{made} -0500:27861:2000:90:x:y:z:1".encode().ljust(512) + b"\0")

    def app(self, name, filesystems, bus=""):
        self.put(f"/var/lib/flatpak/app/{name}/current/active/metadata", FLATHUB_APP.format(name, filesystems, bus))
        self.put(f"/var/lib/flatpak/exports/share/applications/{name}.desktop",
                 f"[Desktop Entry]\nName={name.rpartition('.')[2]}\n")

    @staticmethod
    def deployment(ref, days=1):
        return json.dumps({"deployments": [{"container-image-reference": ref, "timestamp": int(time.time()) - days * 86400}]})

    def run_(self, *cmd, **_more):
        for key in (" ".join(cmd[:2]), cmd[0]):
            if key in self.said:
                said = self.said[key]
                if said is None:
                    return 1, ""
                if key == "systemctl show" and isinstance(said, dict):
                    return 0, "\n\n".join(
                        "ActiveState={}\nUnitFileState={}".format(said.get(u, "inactive"),
                                                                  "enabled" if said.get(u) == "active" else "disabled")
                        for u in cmd[3:])
                return 0, said[cmd[2]] if isinstance(said, dict) else said
        return self.real(*cmd) if cmd[0] == "openssl" else (127, "")

    def expect(self, function, state, *words):
        found = function()
        everything = "\n".join([found.text, *found.details])
        self.assertEqual(found.state, state, everything)
        for word in words:
            self.assertIn(word, everything)
        return found

    # -- Everything ---------------------------------------------------------
    def test_healthy(self):
        found = {n: f for _g, c in checks.check_all() for n, _t, f in c}
        found.pop("screen-lock")        # asks the desktop, not the files
        self.assertEqual({n: f.text for n, f in found.items() if f.state not in (GOOD, NOTE)}, {})

    def test_nothing_readable(self):
        """What can't be read is never reported as fine, or as wrong."""
        self.said = {}
        shutil.rmtree(self.root)
        os.makedirs(self.root + "/sys/firmware/efi")
        os.makedirs(self.root + "/sys/fs/selinux")
        found = {n: f.state for _g, c in checks.check_all() for n, _t, f in c}
        found.pop("screen-lock")
        # No list of apps means there are none.
        self.assertEqual({n for n, s in found.items() if s == GOOD}, {"box-apps"})
        self.assertEqual({n for n, s in found.items() if s == LOOK}, set())

    def test_broken_check(self):
        self.assertEqual(checks.check("x", lambda: 1 / 0).state, UNKNOWN)

    # -- Updates ------------------------------------------------------------
    def test_updates(self):
        self.expect(checks.system_updates, GOOD, "up to date", "This version was made")
        self.status(system="staged")
        self.expect(checks.system_updates, NOTE, "restart")
        self.status(system="staged", urgent=[{"id": "a", "why": "Fixes a hole."}])
        self.expect(checks.system_updates, LOOK, "Restart to use it", "Fixes a hole.")
        self.status(system="staged", urgent=[{"id": "a", "why": "Fixes a hole."}], urgent_fix="unsure")
        found = self.expect(checks.system_updates, LOOK, "look here again", "Fixes a hole.")
        self.assertNotIn("to use it", found.text)
        self.status(system="available")
        self.assertEqual(self.expect(checks.system_updates, NOTE).action[1], ["indomitusos-armory", "--updates"])
        self.status(system="error", checked=0)
        self.expect(checks.system_updates, UNKNOWN, "hasn't worked")
        self.status(system="unknown", checked=0)
        self.expect(checks.system_updates, UNKNOWN, "yet")
        self.status(system="staged", checked=0)
        self.expect(checks.system_updates, NOTE, "restart")
        self.status(checked=int(time.time()) - 9 * 86400)
        self.expect(checks.system_updates, LOOK, "9 days ago")
        self.status()
        self.said["rpm-ostree status"] = self.deployment(f"ostree-unverified-registry:{IMAGE}:latest", 60)
        self.expect(checks.system_updates, LOOK, "60 days ago")
        self.status(system="unblocking")
        self.expect(checks.system_updates, NOTE, "Restart")
        self.status(system="blocked", checked=0)
        self.expect(checks.system_updates, LOOK, "blocked", "sudo rpm-ostree reset")
        changed = json.loads(self.said["rpm-ostree status"])
        changed["deployments"][0].update({"requested-packages": ["htop"], "requested-local-packages": ["driver-1.0"]})
        self.said["rpm-ostree status"] = json.dumps(changed)
        self.expect(checks.system_updates, LOOK, "blocked", "Added: driver-1.0, htop")

    def test_signature(self):
        for ref in (f"ostree-image-signed:docker://{IMAGE}:latest", f"ostree-unverified-registry:{IMAGE}@sha256:ab",
                    f"ostree-unverified-image:docker://{IMAGE}:latest"):
            self.said["rpm-ostree status"] = self.deployment(ref)
            self.expect(checks.update_signature, GOOD, IMAGE)
        for other in ("ghcr.io/indomitusgroup/indomitusos-evil:latest", "docker.io/library/x"):
            self.said["rpm-ostree status"] = self.deployment(f"ostree-unverified-registry:{other}")
            self.expect(checks.update_signature, LOOK, "aren't checked")

    def rules(self, rules):
        self.put("/etc/containers/policy.json", json.dumps(
            {"default": [{"type": "reject"}], "transports": {"docker": {IMAGE: rules, "": [{"type": "insecureAcceptAnything"}]}}}))

    def test_other_rules(self):
        for rules, state, words in (
                ([{"type": "reject"}], LOOK, "refuses every"), (self.SIGNED + [{"type": "reject"}], LOOK, "refuses every"),
                ([{"type": "sigstoreSigned", "keyPath": "/x"}], LOOK, "not Indomitus"),
                ([{"type": "signedBy", "keyPath": "/x"}], LOOK, "not Indomitus"),
                (self.SIGNED + [{"type": "insecureAcceptAnything"}], GOOD, "Indomitus Group's"),    # all have to be satisfied
                ([], LOOK, "aren't checked")):
            self.rules(rules)
            self.expect(checks.update_signature, state, words)
        self.rules(self.SIGNED)
        self.put("/etc/pki/containers/indomitusos.pub", "ANOTHER")
        self.expect(checks.update_signature, LOOK, "isn't the one that came with")
        self.drop("/etc/pki/containers/indomitusos.pub")
        self.expect(checks.update_signature, UNKNOWN)
        self.put("/etc/pki/containers/indomitusos.pub", "KEY")
        self.drop("/usr/etc/pki/containers/indomitusos.pub")    # nothing to compare it with
        self.expect(checks.update_signature, UNKNOWN, "couldn't be confirmed")
        self.put("/usr/etc/pki/containers/indomitusos.pub", "KEY")
        # Where updates come from now counts, not what this system was made from
        self.put("/etc/pki/containers/indomitusos.pub", "KEY")
        self.status(image="ghcr.io/someone/else:latest")
        self.expect(checks.update_signature, LOOK, "ghcr.io/someone/else", "aren't checked")
        self.drop("/etc/containers/policy.json")
        self.expect(checks.update_signature, UNKNOWN)

    def test_app_updates(self):
        self.status(flatpak_updates=2)
        self.expect(checks.app_updates, NOTE, "2 updates for Flatpak")
        self.put("/home/pat/.local/share/indomitusos-boxes/updates.json", json.dumps({"counts": {"a": 1}, "failed": {"a": 3}}))
        self.expect(checks.app_updates, LOOK, "a")
        self.status()
        self.put("/home/pat/.local/share/indomitusos-boxes/updates.json", json.dumps({"counts": {}, "failed": {}, "unsure": True}))
        self.expect(checks.app_updates, UNKNOWN, "App boxes couldn't")
        self.drop("/home/pat/.local/share/indomitusos-boxes")
        self.status(flatpak_updates=None, flatpak_checked=0)
        self.expect(checks.app_updates, UNKNOWN, "Couldn't look")
        self.status(flatpak_checked=int(time.time()) - 4 * 86400)
        self.expect(checks.app_updates, UNKNOWN, "4 days ago")
        self.status()
        self.put("/home/pat/.local/share/flatpak/app/org.x.Mine/x", "")
        self.expect(checks.app_updates, GOOD, "only for you")

    def test_urgent_after_a_restart(self):
        self.status(system="available", checked=0, urgent=[{"id": "a", "why": "Fixes a hole."}])
        self.expect(checks.system_updates, LOOK, "Fixes a hole.")

    # -- Network ------------------------------------------------------------
    def test_firewall(self):
        self.expect(checks.firewall, GOOD, "Nothing has been opened")
        self.zones(public="syncthing", home="syncthing localsend", ports="8080/tcp")
        self.expect(checks.firewall, NOTE, "every network: port 8080 (TCP) and Syncthing", "trusted networks: LocalSend")
        self.zones(rules="\n\trule family=\"ipv4\" accept\n\trule service name=\"ftp\" accept")
        self.expect(checks.firewall, NOTE, "2 detailed rules")
        self.zones(target="ACCEPT")
        self.expect(checks.firewall, LOOK, "public")
        self.expect(checks.open_ports, LOOK, "doesn't protect")
        # Containers' own networks aren't an opening
        self.zones(more=ZONE.format(name="docker", about=" (active)", target="ACCEPT", interfaces="docker0", services="", ports="",
                                    rules=""))
        self.expect(checks.firewall, GOOD)
        self.said["firewall-cmd --list-all-zones"] = None
        self.expect(checks.firewall, UNKNOWN)       # it runs, but doesn't say
        self.said["systemctl show"]["firewalld.service"] = "failed"
        self.expect(checks.firewall, LOOK, "off", "stays off until")
        # Stopped, but it starts with the computer, or by itself before then
        self.said["systemctl show"] = "ActiveState=inactive\nUnitFileState=enabled\n"
        self.expect(checks.firewall, LOOK, "off", "back on when the computer restarts")
        soon = int(time.time()) + 600
        timer = "indomitusos-firewall-on@{}.timer loaded active waiting Turn the firewall on again\n"
        self.said["systemctl list-units"] = timer.format(soon - 3600) + timer.format(soon)
        self.expect(checks.firewall, LOOK, "by itself at " + time.strftime("%H:%M", time.localtime(soon)))
        self.said["gsettings"] = "false\n"
        self.expect(checks.firewall, LOOK, "by itself at " + time.strftime("%-I:%M %p", time.localtime(soon)))
        self.expect(checks.open_ports, LOOK, "5353")

    def test_reach(self):
        self.zones(public="syncthing", home="syncthing samba", ports="6000-6010/udp")
        status = checks.firewall_status()
        for protocol, port, where in (("tcp", 22000, "everywhere"), ("udp", 22000, ""), ("tcp", 445, "home"), ("udp", 137, "home"),
                                      ("udp", 6005, "everywhere"), ("tcp", 6005, ""), ("tcp", 22, "")):
            self.assertEqual(checks.reach(status, protocol, port), where, (protocol, port))
        self.said["ss"] = 'tcp LISTEN 0 5 *:22000 *:* users:(("syncthing",pid=1,fd=3))\ntcp LISTEN 0 5 *:8000 *:*\n'
        self.expect(checks.open_ports, NOTE, "reach 1 of them", "Port 22000 (TCP): syncthing – open on every network")

    def test_detailed_rules(self):
        """What Guardroom can't work out is never reported as closed."""
        self.said["systemctl show"]["sshd.service"] = "active"
        self.said["ss"] = "tcp LISTEN 0 9 0.0.0.0:22 0.0.0.0:*\n"
        self.expect(checks.remote_login, NOTE, "doesn't let anyone")
        self.zones(rules="\n\trule family=\"ipv4\" source address=\"10.0.0.0/8\" drop")     # only blocks more
        self.expect(checks.remote_login, NOTE, "doesn't let anyone")
        self.zones(rules="\n\trule service name=\"ssh\" accept")
        self.expect(checks.remote_login, LOOK)
        self.expect(checks.open_ports, UNKNOWN, "can't tell", "service name")
        self.zones(public="mystery")        # a service that nothing describes
        self.expect(checks.remote_login, LOOK)
        # On another port, which is open, or on one that can't be seen
        self.zones(ports="2222/tcp")
        self.said["ss"] = "tcp LISTEN 0 9 0.0.0.0:2222 0.0.0.0:*\n"
        self.expect(checks.remote_login, LOOK)
        self.said["ss"] = ""
        self.expect(checks.remote_login, LOOK)
        # firewalld knows better than the file what a service is
        self.said["firewall-cmd --info-service=syncthing"] = "syncthing\n  ports: 2222/tcp\n  protocols: \n  includes: \n"
        self.zones(public="syncthing")
        self.assertEqual(checks.reach(checks.firewall_status(), "tcp", 2222), "everywhere")

    def test_each_reading_once(self):
        asked, real = [], checks.run
        checks.run = lambda *cmd, **more: asked.append(cmd) or real(*cmd, **more)
        checks.check_all()
        checks.run = real
        for shared in ("firewall-cmd", "ss", "rpm-ostree"):
            calls = [cmd for cmd in asked if cmd[0] == shared]
            self.assertEqual(len(calls), len(set(calls)), calls)
        self.zones(target="ACCEPT")         # and the next report looks again
        self.assertIn(LOOK, [f.state for _g, c in checks.check_all() for n, _t, f in c if n == "firewall"])

    def strict(self):
        self.put("/etc/indomitusos/security-level", "strict\n")
        self.put("/etc/sysctl.d/70-indomitusos-strict.conf", "kernel.yama.ptrace_scope = 2\nkernel.sysrq = 0\n")
        self.put("/proc/sys/kernel/yama/ptrace_scope", "2\n")
        self.put("/proc/sys/kernel/sysrq", "0\n")
        self.put("/etc/modprobe.d/70-indomitusos-strict.conf", "# x\n" + "".join(
            f"install firewire-{part} /usr/bin/false\n" for part in ("core", "ohci", "sbp2")))
        self.put("/proc/modules", "xe 1 0 - Live 0x0\n")
        self.said["usbguard get-parameter"] = {"InsertedDevicePolicy": "apply-policy\n", "ImplicitPolicyTarget": "block\n"}
        self.put("/usr/share/indomitusos/strict-kernel-options", "# a=1  not this\ndebugfs=off iommu.strict=1\n")
        self.put("/proc/cmdline", "ro debugfs=off iommu.strict=1\n")
        self.said["systemctl show"]["usbguard.service"] = "active"

    def test_strict(self):
        self.put("/etc/indomitusos/security-level", "strict\n")
        self.expect(checks.hardening, LOOK, "not all of it", "USBGuard isn't running")
        self.strict()
        self.expect(checks.hardening, GOOD, "4 settings, 2 kernel options")
        self.put("/proc/cmdline", "ro debugfs=off\n")
        self.expect(checks.hardening, NOTE, "next restart", "iommu.strict=1")
        self.strict()
        self.put("/proc/sys/kernel/sysrq", "16\n")
        self.expect(checks.hardening, LOOK, "kernel.sysrq: 16 instead of 0")
        self.strict()
        self.said["systemctl show"]["usbguard.service"] = "failed"
        self.expect(checks.hardening, LOOK, "USBGuard isn't running")
        self.strict()
        self.put("/etc/modprobe.d/70-indomitusos-strict.conf", "# install firewire-core /usr/bin/false\n")
        self.expect(checks.hardening, LOOK, "FireWire isn't blocked")
        self.strict()
        self.put("/proc/modules", "firewire_ohci 1 0 - Live 0x0\n")
        self.expect(checks.hardening, NOTE, "next restart", "FireWire")

    def test_usb_rules(self):
        """An administrator's own USBGuard rules can allow everything."""
        self.strict()
        asked = self.said["usbguard get-parameter"]
        asked["ImplicitPolicyTarget"] = "allow\n"
        self.expect(checks.hardening, LOOK, "its rules allow them")
        asked["InsertedDevicePolicy"] = "block\n"
        self.expect(checks.hardening, GOOD)
        self.said["usbguard get-parameter"] = None
        self.expect(checks.hardening, NOTE, "couldn't be checked")

    def states(self, **units):
        """(ActiveState, UnitFileState) of services, in place of the simple ones"""
        run = checks.run

        def answer(*cmd, **more):
            name = cmd[-1].removesuffix(".service").replace("-", "_")
            if cmd[0] == "systemctl" and name in units:
                return 0, "ActiveState={}\nUnitFileState={}\n".format(*units[name])
            return run(*cmd, **more)
        self.addCleanup(setattr, checks, "run", run)
        checks.run = answer

    def test_running_or_only_set_to(self):
        self.strict()
        self.states(usbguard=("failed", "enabled"), clamav_freshclam=("failed", "enabled"))
        self.expect(checks.hardening, LOOK, "USBGuard isn't running")
        self.expect(checks.virus_signatures, LOOK, "isn't running")
        self.states(usbguard=("active", "disabled"), clamav_freshclam=("active", "disabled"))
        self.expect(checks.hardening, LOOK, "only blocked until the next restart")
        self.expect(checks.virus_signatures, NOTE, "only until the next restart")

    def test_ports(self):
        found = self.expect(checks.open_ports, NOTE, "1 port", "Port 5353 (UDP)")
        self.assertEqual(len(found.details), 1)     # not 53 and 631, which are only for this computer
        self.said["ss"] = 'tcp LISTEN 0 5 *:8000 *:* users:(("python3",pid=1,fd=3))\n'
        self.expect(checks.open_ports, NOTE, "Port 8000 (TCP): python3")
        self.said["ss"] = ""
        self.expect(checks.open_ports, GOOD)

    def test_remote(self):
        self.said["systemctl show"]["sshd.socket"] = "active"
        self.said["ss"] += "tcp LISTEN 0 9 *:22 *:*\n"
        self.expect(checks.remote_login, NOTE, "doesn't let anyone")
        self.zones(home="ssh")
        self.expect(checks.remote_login, LOOK)
        # Another port that's open, and nobody can say whose it is
        self.zones(ports="2222/tcp")
        self.said["ss"] += "tcp LISTEN 0 9 *:2222 *:*\n"
        self.expect(checks.remote_login, UNKNOWN, "2222")
        self.said["ss"] = self.said["ss"].replace("*:2222 *:*", '*:2222 *:* users:(("python3",pid=1,fd=3))')
        self.expect(checks.remote_login, NOTE, "doesn't let anyone")
        self.said["ss"] = "tcp LISTEN 0 9 *:2222 *:*\n"        # only there
        self.expect(checks.remote_login, LOOK)
        self.zones(rules="\n\trule family=\"ipv4\" port port=\"22\" protocol=\"tcp\" accept")
        self.expect(checks.remote_login, LOOK)
        self.said["ps"] += "rustdesk\nXvnc\n"
        self.expect(checks.screen_sharing, LOOK, "RustDesk and VNC")
        self.said["ps"] = "bash\n"
        self.said["ss"] = "tcp LISTEN 0 9 0.0.0.0:5900 0.0.0.0:*\n"
        self.expect(checks.screen_sharing, LOOK, "5900")

    def test_signed_in(self):
        self.expect(checks.signed_in, GOOD, "Only you")
        self.said["loginctl list-sessions"] += "6 1002 kim seat0 1 user tty8 yes -\n"
        self.expect(checks.signed_in, NOTE, "kim and pat")
        self.said["loginctl list-sessions"] += "5 1001 sam - 1 user pts/0 no -\n"
        self.expect(checks.signed_in, LOOK, "sam from 192.168.1.9")

    # -- Starting up --------------------------------------------------------
    def test_starting(self):
        self.put("/sys/firmware/efi/efivars/SecureBoot-8be4df61", b"\x06\0\0\0\x00")
        self.expect(checks.secure_boot, LOOK, "Off")
        self.drop("/sys/firmware/efi/efivars/SecureBoot-8be4df61")
        self.expect(checks.secure_boot, UNKNOWN)
        self.put("/sys/firmware/efi/efivars/BootOrder-8be4df61", b"\x07\0\0\0\0\0")
        self.expect(checks.secure_boot, NOTE, "doesn't offer it")
        self.drop("/sys/firmware/efi")
        self.expect(checks.secure_boot, NOTE, "BIOS")
        self.said["findmnt"], self.said["lsblk"] = "/dev/vda3\n", "part\ndisk\n"
        self.expect(checks.disk_encryption, LOOK, "Encrypt my data")
        self.said["getent"] = "wheel:x:10:pat,sam\n"
        self.expect(checks.administrators, NOTE, "pat and sam")

    def test_auto_login(self):
        self.put("/etc/lightdm/lightdm.conf.d/70.conf", "[Seat:*]\nautologin-user=pat\n")
        self.expect(checks.auto_login, LOOK, "pat")
        self.put("/etc/lightdm/lightdm.conf", "[Seat:*]\nautologin-user=\nautologin-guest=false\n")
        self.expect(checks.auto_login, GOOD)    # the last one counts

    def test_screen_lock(self):
        for lock, idle, state in ((True, 900, GOOD), (True, 0, LOOK), (False, 900, LOOK), (True, 7200, NOTE), (True, None, GOOD)):
            self.assertEqual(checks.screen_lock_finding(lock, idle).state, state)

    # -- Protection ---------------------------------------------------------
    def test_protection(self):
        self.put("/sys/fs/selinux/enforce", "0")
        self.expect(checks.selinux, LOOK, "notes")
        self.drop("/sys/fs/selinux")
        self.expect(checks.selinux, LOOK, "off")
        self.put("/proc/sys/kernel/yama/ptrace_scope", "2\n")   # stricter
        self.expect(checks.hardening, GOOD, "3 settings")
        self.put("/proc/sys/kernel/yama/ptrace_scope", "0\n")
        self.expect(checks.hardening, LOOK, "kernel.yama.ptrace_scope: 0 instead of 1")

    def test_virus_list_is_not_read_whole(self):
        with open(self.root + "/var/lib/clamav/daily.cvd", "r+b") as f:
            f.truncate(16 << 20)
        self.put("/var/lib/clamav/main.cvd", b"x")
        with open(self.root + "/var/lib/clamav/main.cvd", "r+b") as f:
            f.truncate(16 << 20)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.expect(checks.virus_signatures, GOOD)
        self.assertLess(tracemalloc.get_traced_memory()[1], 1 << 20)
        for rubbish in (b"", b"ClamAV-VDB:99 Foo 2026 04-25 -0500:1"):
            self.put("/var/lib/clamav/daily.cvd", rubbish)
            self.expect(checks.virus_signatures, UNKNOWN, "how old")

    def test_virus_list(self):
        self.signatures(12)
        self.expect(checks.virus_signatures, LOOK, "12 days old")
        self.signatures(1)
        self.said["systemctl show"]["clamav-freshclam.service"] = "failed"
        self.expect(checks.virus_signatures, LOOK, "isn't being updated")
        self.drop("/var/lib/clamav")
        self.expect(checks.virus_signatures, LOOK)
        self.said["systemctl show"]["clamav-freshclam.service"] = "active"
        self.expect(checks.virus_signatures, NOTE)

    # -- Apps ---------------------------------------------------------------
    def test_flatpaks(self):
        self.expect(checks.flatpaks, GOOD)
        self.put("/usr/share/flatpak/preinstall.d/x.preinstall", "[Flatpak Preinstall com.github.tchx84.Flatseal]\nBranch=stable\n")
        self.app("com.github.tchx84.Flatseal", "xdg-config;", "org.freedesktop.Flatpak=talk")
        self.expect(checks.flatpaks, NOTE, "outside its sandbox")
        self.app("org.x.Reader", "home:ro;xdg-music;")
        self.app("org.x.Editor", "host;")
        found = self.expect(checks.flatpaks, LOOK, "2 Flatpak", "Came with", "Flatseal: run", "Editor: open all your files, and most", "not change them")
        # Taken away in Flatseal, by the user, for one app
        self.put("/home/pat/.local/share/flatpak/overrides/org.x.Editor", "[Context]\nfilesystems=!host;\n")
        after = self.expect(checks.flatpaks, LOOK, "1 Flatpak app you")
        self.assertNotEqual(found.mark, after.mark)
        # ... and given to another one, which nobody but the user did
        self.put("/home/pat/.local/share/flatpak/overrides/org.gnome.Chess", "[Context]\nfilesystems=home;\n")
        self.expect(checks.flatpaks, LOOK, "Chess: open all your files")

    def test_boxes(self):
        self.expect(checks.box_apps, GOOD)
        self.put("/home/pat/.local/share/indomitusos-boxes/apps.json", json.dumps({"x": {"geany": {"name": "Geany"}}}))
        self.expect(checks.box_apps, NOTE, "1 app runs", "Geany")

    def test_certificates(self):
        self.put("/usr/share/pki/ca-trust-source/ca-bundle.trust.p11-kit", "x")     # the system's own
        os.symlink("/usr/share/x", self.root + "/etc/pki/ca-trust/source/ca-bundle.legacy.crt")
        self.expect(checks.certificates, GOOD)
        if shutil.which("openssl"):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "9", "-keyout", os.devnull,
                            "-subj", "/O=Example Corp/CN=Example Inspection CA", "-out",
                            f"{self.root}/etc/pki/ca-trust/source/anchors/corp.pem"], check=True, capture_output=True)
            self.expect(checks.certificates, LOOK, "Example Inspection CA", "1 certificate authority")
        self.put("/etc/pki/ca-trust/source/anchors/odd.crt", "not a certificate")
        self.expect(checks.certificates, LOOK, "odd.crt")

    # -- Choices ------------------------------------------------------------
    def test_choices(self):
        self.said["systemctl show"]["sshd.service"] = "active"
        self.zones(public="ssh")
        found = checks.check("remote-login", checks.remote_login)
        self.assertEqual(found.state, LOOK)
        checks.choose("remote-login", found.mark)
        self.assertEqual(checks.check("remote-login", checks.remote_login).state, CHOSEN)
        checks.choose("remote-login", None)
        self.assertEqual(checks.check("remote-login", checks.remote_login).state, LOOK)
        # A choice about one thing doesn't cover the next
        self.app("org.x.Editor", "host;")
        checks.choose("flatpaks", checks.flatpaks().mark)
        self.assertEqual(checks.check("flatpaks", checks.flatpaks).state, CHOSEN)
        self.app("org.x.New", "host;")
        self.assertEqual(checks.check("flatpaks", checks.flatpaks).state, LOOK)
        with open(checks.CONFIG, "w") as f:
            f.write("not json")
        self.assertEqual(checks.choices(), {})

    def test_report(self):
        text = checks.report(checks.check_all())
        self.assertIn("[Fine] Firewall", text)
        self.assertIn("can't tell whether someone has already broken in", text)


if __name__ == "__main__":
    unittest.main()
