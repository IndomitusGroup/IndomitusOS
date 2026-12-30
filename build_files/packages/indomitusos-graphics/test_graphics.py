"""Tests for indomitusos-graphics, with made-up computers and made-up programs."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

SCRIPT = os.environ.get("INDOMITUSOS_GRAPHICS",
                        os.path.join(os.path.dirname(os.path.abspath(__file__)), "indomitusos-graphics"))
loader = importlib.machinery.SourceFileLoader("graphics", SCRIPT)
graphics = importlib.util.module_from_spec(importlib.util.spec_from_loader("graphics", loader))
loader.exec_module(graphics)

EFIVARS = "/sys/firmware/efi/efivars"
ENTRIES = ("BootCurrent: 0002\nTimeout: 1 seconds\nBootOrder: 0002,0001\n"
           "Boot0001* Windows\tHD(1,GPT,ab)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)\n"
           "Boot0002* Fedora\tHD(1,GPT,ab)/{}\n")


class Computer(unittest.TestCase):
    def setUp(self):
        self.root = graphics.ROOT = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.asked, self.approved, self.ran = False, False, []
        self.images = [(graphics.STANDARD, "booted")]
        self.entries = ENTRIES.format("File(\\EFI\\fedora\\shimx64.efi)")
        self.bootc = (0, "Queued for next boot")
        graphics.run = self.run_fake
        self.put(graphics.CERTIFICATE, "cert")
        self.put("/boot/efi/EFI/fedora/shimx64.efi")
        self.put("/boot/efi/EFI/fedora/mmx64.efi")

    def put(self, name, text=""):
        os.makedirs(os.path.dirname(self.root + name), exist_ok=True)
        with open(self.root + name, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())

    def drop(self, name):
        os.unlink(self.root + name)

    def card(self, number, slot="01", kind="0x030000", vendor="0x10de"):
        for name, text in (("vendor", vendor), ("class", kind), ("device", number)):
            self.put(f"/sys/bus/pci/devices/0000:{slot}:00.0/{name}", text + "\n")

    def secure_boot(self, on=True):
        self.put(f"{EFIVARS}/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c", b"\6\0\0\0" + bytes([on]))

    def run_fake(self, cmd):
        self.ran.append(" ".join(cmd))
        request = f"{EFIVARS}/MokNew-{graphics.SHIM}"
        if cmd[0] == "rpm-ostree":
            return 0, json.dumps({"deployments": [
                {"booted": state == "booted", "staged": state == "staged",
                 "container-image-reference": f"ostree-image-signed:docker://{image}:latest"}
                for image, state in self.images]})
        if cmd == ["bootc", "rollback"]:
            self.images.reverse()
            return 0, ""
        if cmd[0] == "bootc":
            if self.bootc[0] == 0:
                self.images = [(cmd[-1].rsplit(":", 1)[0], "staged")] + [i for i in self.images if i[1] == "booted"]
            return self.bootc
        if cmd[0] == "efibootmgr":
            return (0, self.entries) if self.entries else (127, "")
        if cmd[0] == "mokutil":
            what = cmd[1].split("=")[0]
            if what == "--test-key":
                return (1, "x is already enrolled") if self.approved else (
                    1, "x is already in the enrollment request") if self.asked else (0, "x is not enrolled")
            if what == "--generate-hash":
                self.code = cmd[1].split("=")[1]
                return 0, "$6$abc\n"
            if what == "--import":
                with open(cmd[4], encoding="utf-8") as f:
                    self.asserted_hash = f.read()
                self.asked = True
                self.put(request)
            if what == "--revoke-import":
                self.asked = False
                self.drop(request)
        return 0, ""

    # --- Cards
    def test_cards(self):
        self.assertEqual(graphics.support(graphics.cards()), "none")
        self.card("0x46a6", slot="00", vendor="0x8086")
        self.card("0x228e", slot="02", kind="0x040300")          # a card's sound part
        self.assertEqual(graphics.cards(), [])
        for number, wanted in (("0x1e04", "yes"), ("0x2184", "yes"), ("0x2c02", "yes"), ("0x1b80", "older"),
                               ("0x1380", "older"), ("0x1d81", "older"), ("0x1287", "no"), ("0x0640", "no")):
            self.card(number)
            self.assertEqual(graphics.support(graphics.cards()), wanted, number)
        self.card("0x2684", slot="03", kind="0x030200")          # in a laptop, without a screen of its own
        self.assertEqual(graphics.status()["support"], "yes")

    # --- When a key is needed
    def test_key_needed(self):
        self.assertEqual(graphics.key_state(), "not-needed")
        self.put("/sys/kernel/security/lockdown", "[none] integrity confidentiality\n")
        self.secure_boot(False)
        self.assertEqual(graphics.key_state(), "not-needed")
        self.secure_boot()
        self.assertEqual(graphics.key_state(), "missing")
        self.approved = True
        self.assertEqual(graphics.key_state(), "approved")
        self.approved = False
        self.secure_boot(False)
        self.put("/sys/kernel/security/lockdown", "none integrity [confidentiality]\n")
        self.assertEqual(graphics.key_state(), "missing")
        self.drop("/sys/kernel/security/lockdown")
        self.put("/etc/indomitusos/security-level", "strict\n")
        self.assertEqual(graphics.key_state(), "missing")
        self.drop(f"{EFIVARS}/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")
        self.assertEqual(graphics.key_state(), "impossible")

    def test_everyone_sees_that_approval_was_asked(self):
        self.secure_boot()
        self.put(f"{EFIVARS}/MokNew-{graphics.SHIM}")             # but not what's in it
        self.assertEqual(graphics.key_state(), "asked")

    # --- Going there
    def test_without_secure_boot(self):
        self.card("0x2184")
        self.assertEqual(graphics.use_nvidia(), {"code": ""})
        self.assertIn(f"bootc switch --enforce-container-sigpolicy {graphics.NVIDIA}:latest", self.ran)
        self.assertEqual(graphics.status()["next"], "nvidia")
        self.assertFalse(self.asked)

    def test_with_secure_boot(self):
        self.card("0x2184")
        self.secure_boot()
        first = graphics.use_nvidia()["code"]
        self.assertRegex(first, r"^[0-9]{8}$")
        self.assertEqual((first, self.asserted_hash), (self.code, "$6$abc\n"))
        self.assertIn("mokutil --timeout -1", self.ran)
        self.assertEqual(graphics.status()["key"], "asked")
        # The code was lost: a new one, and no second download
        self.ran.clear()
        graphics.use_nvidia()
        self.assertIn("mokutil --revoke-import", self.ran)
        self.assertFalse([c for c in self.ran if c.startswith("bootc")])
        self.assertEqual(graphics.status()["key"], "asked")

    def test_already_approved(self):
        self.card("0x2184")
        self.secure_boot()
        self.approved = True
        self.assertEqual(graphics.use_nvidia(), {"code": ""})

    def refused(self, words, call=None):
        with self.assertRaises(graphics.Problem) as caught:
            (call or graphics.use_nvidia)()
        self.assertIn(words, str(caught.exception))
        self.assertFalse(self.asked)

    def test_wrong_cards(self):
        self.refused("no Nvidia graphics card")
        self.card("0x1b80")
        self.refused("older Nvidia driver")
        self.card("0x0640")
        self.refused("any more")
        self.assertFalse([c for c in self.ran if c.startswith("bootc")])
        graphics.use_nvidia(anyway=True)
        self.assertTrue([c for c in self.ran if c.startswith("bootc")])

    def test_no_certificate(self):
        self.card("0x2184")
        self.drop(graphics.CERTIFICATE)
        self.refused("no edition")

    def test_download_fails(self):
        self.card("0x2184")
        self.secure_boot()
        self.bootc = (1, "error: Switching: something\nerror: no space left\n")
        self.refused("no space left")
        self.bootc = (1, "error: reading manifest: denied\n")
        self.refused("can't be downloaded at the moment")

    # --- Never ask for a screen that isn't there: the computer might not start
    def test_no_approval_screen(self):
        self.card("0x2184")
        self.secure_boot()
        self.drop("/boot/efi/EFI/fedora/mmx64.efi")
        self.refused("no MokManager")
        self.assertFalse([c for c in self.ran if c.startswith("bootc")])
        # It has to be next to what this computer starts, not just anywhere
        self.put("/boot/efi/EFI/ubuntu/mmx64.efi")
        self.refused("no MokManager")
        self.entries = ""
        self.refused("no MokManager")

    def test_approval_screen(self):
        for entry in ("File(\\EFI\\fedora\\shimx64.efi)", "\\EFI\\fedora\\shimx64.efi", "\\EFI\\FEDORA\\SHIMX64.EFI 72 00"):
            self.entries = ENTRIES.format(entry)
            self.assertTrue(graphics.approval_screen_there(), entry)
        self.entries = ENTRIES.format("File(\\EFI\\BOOT\\BOOTX64.EFI)")
        self.assertFalse(graphics.approval_screen_there())
        self.put("/boot/efi/EFI/BOOT/mmx64.efi")
        self.assertTrue(graphics.approval_screen_there())
        self.entries = ""                                        # efibootmgr doesn't say
        self.assertTrue(graphics.approval_screen_there())

    def test_strict_without_secure_boot(self):
        self.card("0x2184")
        self.put("/etc/indomitusos/security-level", "strict\n")
        self.refused("no Secure Boot")
        self.assertFalse([c for c in self.ran if c.startswith("bootc")])

    # --- And back
    def test_back(self):
        self.card("0x2184")
        self.put(graphics.EDITION, json.dumps({"driver": "620.85.02"}))
        self.put("/sys/module/nvidia/version", "620.85.02\n")
        self.images = [(graphics.NVIDIA, "booted")]
        now = graphics.status()
        self.assertEqual((now["edition"], now["running"], now["next"]), ("nvidia", "620.85.02", ""))
        graphics.use_standard()
        self.assertEqual(graphics.status()["next"], "standard")
        self.assertIn("Restart to use the open-source driver.", graphics.describe(graphics.status()))
        graphics.use_nvidia()                                    # changed my mind
        self.assertEqual(graphics.image_of(graphics.deployments()[0]), graphics.NVIDIA)

    def test_previous_version_in_the_startup_menu(self):
        """That's for one start. Going back for good has to work from there."""
        self.card("0x2184")
        self.images = [(graphics.NVIDIA, ""), (graphics.STANDARD, "booted")]
        self.assertEqual(graphics.status()["next"], "nvidia")
        graphics.use_standard()
        self.assertIn("bootc rollback", self.ran)
        self.assertEqual(graphics.status()["next"], "")

    def test_changed_my_mind_before_restarting(self):
        self.card("0x2184")
        self.secure_boot()
        graphics.use_nvidia()
        graphics.use_standard()
        self.assertFalse(self.asked)
        self.assertNotEqual(graphics.status()["next"], "nvidia")

    def test_every_state_can_be_described(self):
        for support in ("none", "yes", "older", "no"):
            for edition in ("standard", "nvidia"):
                for key in ("approved", "asked", "missing", "impossible", "not-needed"):
                    for then in ("", "nvidia", "standard"):
                        for available in (True, False):
                            self.assertTrue(graphics.describe({
                                "cards": ["2184"], "support": support, "edition": edition, "driver": "1", "running": "",
                                "key": key, "next": then, "available": available}))


if __name__ == "__main__":
    unittest.main()
