#!/usr/bin/python3
# Tests for "indomitusos-security strict on|off" on a made-up computer: a copy
# of the script with its folders moved, and stand-ins for the programs it uses.
# Run in every build. SPDX-License-Identifier: GPL-3.0-or-later
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.environ.get("INDOMITUSOS_SECURITY_SOURCE", os.path.dirname(os.path.abspath(__file__)))
OPTIONS = ["one=1", "two=2", "three=3"]
CONF = "ImplicitPolicyTarget=allow\nPresentDevicePolicy=allow\nIPCAllowedGroups=\n"
SETTINGS = {"kernel/yama/ptrace_scope": "1", "kernel/kexec_load_disabled": "0", "kernel/io_uring_disabled": "0",
            "net/ipv4/conf/all/rp_filter": "2", "net/ipv4/conf/default/rp_filter": "2", "kernel/sysrq": "16"}
TOOLS = {
    # Keeps the kernel options in a file. "broken" makes changes fail.
    "rpm-ostree": """
[[ "$1" == kargs ]] || exit 1
shift
[[ $# -gt 0 ]] || { cat "$T/kargs"; exit; }
[[ ! -e "$T/broken-kargs" ]] || exit 1
echo change >> "$T/kargs-changes"
now=" $(cat "$T/kargs") "
for a in "$@"; do
    k="${a#*=}"
    case "$a" in
        --append-if-missing=*) [[ "$now" == *" $k "* ]] || now="$now$k " ;;
        --delete-if-present=*) now="${now/ $k / }" ;;
    esac
done
xargs <<< "$now" > "$T/kargs"
""",
    "systemctl": """
case "$*" in
    "is-enabled --quiet usbguard.service") [[ -e "$T/usb-enabled" ]] ;;
    "is-active --quiet usbguard.service") [[ -e "$T/usb-active" ]] ;;
    "enable --now usbguard.service") [[ ! -e "$T/broken-usb" ]] && touch "$T/usb-enabled" "$T/usb-active" ;;
    "start usbguard.service") touch "$T/usb-active" ;;
    "disable --now usbguard.service") [[ ! -e "$T/broken-off" ]] && rm -f "$T/usb-enabled" "$T/usb-active" ;;
esac
""",
    "usbguard": "echo 'allow id 1:1'\n",
    "restorecon": "exit 0\n",
    # What's written to a setting; kexec only goes one way, as in the kernel.
    "sysctl": r"""
for a in "$@"; do case "$a" in --load=-) f=/dev/stdin ;; --load=*) f="${a#*=}" ;; --system) f="$T/etc/sysctl.d/90-mine.conf" ;; esac; done
[[ -e "$f" ]] || exit 0
sed -nE 's/^([a-z][^ =]*) *= */\1 /p' "$f" | while read -r name value; do
    file="$T/proc/${name//.//}"
    [[ "$name" == kernel.kexec_load_disabled && "$(cat "$file")" == 1 ]] || echo "$value" > "$file"
done
""",
}


class Strict(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for name, text in TOOLS.items():
            self.put("bin/" + name, "#!/bin/bash\n" + text)
            os.chmod(f"{self.root}/bin/{name}", 0o755)
        with open(f"{HERE}/indomitusos-security") as f:
            script = f.read()
        script = re.sub(r"^need_root\(\) .*$", "need_root() { :; }", script, flags=re.M)
        script = re.sub(r"(?m)^([A-Z_]+=)/(etc|usr|proc/sys)\b", rf"\1{self.root}/\2", script).replace(
            "proc/sys", "proc").replace("/usr/share/indomitusos/", self.root + "/")
        self.put("security", script)
        self.put("strict-kernel-options", "# x\n" + "\n".join(OPTIONS) + "\n")
        for name, value in SETTINGS.items():
            self.put("proc/" + name, value + "\n")
        for folder in ("sysctl.d", "modprobe.d", "indomitusos"):
            os.makedirs(f"{self.root}/etc/{folder}")
        self.put("etc/usbguard/usbguard-daemon.conf", CONF)
        self.put("kargs", "root=x quiet\n")

    def put(self, name, text=""):
        path = f"{self.root}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def get(self, name):
        try:
            with open(f"{self.root}/{name}") as f:
                return f.read()
        except OSError:
            return None

    def drop(self, name):
        os.unlink(f"{self.root}/{name}")

    def run_(self, *args, works=True):
        p = subprocess.run(["bash", f"{self.root}/security", *args], capture_output=True, text=True,
                           env={"PATH": f"{self.root}/bin:/usr/bin:/bin:/usr/sbin", "T": self.root})
        self.assertEqual(p.returncode == 0, works, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def state(self):
        """Everything strict may touch"""
        found = {name: self.get(name) for name in ("kargs", "etc/usbguard/usbguard-daemon.conf", "etc/usbguard/rules.conf",
                                                   "etc/sysctl.d/70-indomitusos-strict.conf", "etc/modprobe.d/70-indomitusos-strict.conf",
                                                   "usb-enabled", "usb-active")}
        return {**found, **{name: self.get("proc/" + name) for name in SETTINGS if "kexec" not in name}}

    def saved(self):
        return os.path.exists(f"{self.root}/etc/indomitusos/before-strict")

    def test_on_and_off(self):
        before = self.state()
        self.run_("strict", "on")
        self.assertEqual(self.get("kargs").split(), ["root=x", "quiet", *OPTIONS])
        self.assertIsNotNone(self.get("usb-active"))
        self.assertIn("ImplicitPolicyTarget=block", self.get("etc/usbguard/usbguard-daemon.conf"))
        self.assertEqual(self.get("proc/kernel/sysrq"), "0\n")
        said = self.run_("strict", "off")
        self.assertEqual(self.state(), before)
        self.assertIn("after the next restart: kernel.kexec_load_disabled", said)
        self.assertFalse(self.saved())

    def test_off_when_it_is_off(self):
        """An administrator's own options and USBGuard aren't strict's to take away."""
        self.put("kargs", "root=x two=2\n")
        self.put("usb-enabled"), self.put("usb-active")
        before = self.state()
        self.assertIn("nothing was changed", self.run_("strict", "off"))
        self.assertEqual(self.state(), before)
        self.run_("strict", "on")
        self.assertEqual(self.get("etc/usbguard/usbguard-daemon.conf"), CONF)
        for _again in range(3):
            self.run_("strict", "off")
            self.assertEqual(self.state(), before)
        self.assertEqual(len(self.get("kargs-changes").split()), 2)

    def test_on_twice(self):
        before = self.state()
        self.run_("strict", "on")
        self.run_("strict", "on")
        self.run_("strict", "off")
        self.assertEqual(self.state(), before)

    def test_older_version(self):
        """Strict is on, and nothing says what was there before."""
        self.run_("strict", "on")
        shutil.rmtree(f"{self.root}/etc/indomitusos/before-strict")
        self.assertIn("--everything", self.run_("strict", "off"))
        self.assertIn("one=1", self.get("kargs"))
        self.assertIsNotNone(self.get("usb-enabled"))
        self.assertIsNone(self.get("etc/sysctl.d/70-indomitusos-strict.conf"))
        self.run_("strict", "off", "--everything")
        self.assertEqual(self.get("kargs").split(), ["root=x", "quiet"])
        self.assertIsNone(self.get("usb-enabled"))
        self.run_("strict", "off", "--what", works=False)

    def test_on_fails(self):
        before = self.state()
        self.put("broken-kargs")
        self.run_("strict", "on", works=False)
        self.assertEqual((self.state(), self.saved()), (before, False))
        self.drop("broken-kargs")
        self.put("broken-usb")
        self.run_("strict", "on", works=False)
        self.assertEqual((self.state(), self.saved()), (before, False))

    def test_interrupted(self):
        """The computer went off after everything was changed, but not noted as on.
        What's there then must not be taken for what was there before."""
        before = self.state()
        self.run_("strict", "on")
        self.drop("etc/indomitusos/security-level")
        self.run_("strict", "off")
        self.assertEqual((self.state(), self.saved()), (before, False))
        self.run_("strict", "on")
        self.drop("etc/indomitusos/security-level")
        self.run_("strict", "on")
        self.run_("strict", "off")
        self.assertEqual((self.state(), self.saved()), (before, False))

    def test_off_fails(self):
        before = self.state()
        self.run_("strict", "on")
        self.put("broken-off")
        self.run_("strict", "off", works=False)
        self.assertTrue(self.saved())
        self.assertEqual(self.get("etc/indomitusos/security-level"), "strict\n")
        self.drop("broken-off")
        self.run_("strict", "off")
        self.assertEqual((self.state(), self.saved()), (before, False))


if __name__ == "__main__":
    unittest.main()
