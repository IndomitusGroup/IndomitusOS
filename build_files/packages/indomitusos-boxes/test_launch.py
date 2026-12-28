#!/usr/bin/python3
# Tests for what indomitusos-box-launch keeps of an app's output. Run in every
# build. SPDX-License-Identifier: GPL-3.0-or-later
import os
import subprocess
import tempfile
import time
import unittest

HERE = os.environ.get("INDOMITUSOS_BOXES_SOURCE", os.path.dirname(os.path.abspath(__file__)))
APP = """#!/bin/bash
[[ "$1" == -n ]] || exit 0
echo "opening /home/pat/Secret-plan.odt and '/var/home/pat/My letters/To Kim.odt'"
echo "GET https://example.invalid/reset?token=MARK1 for kim-MARK2@example.invalid"
echo "couldn't open MARK3 report.pdf: libfoo.so.1: cannot open shared object file"
exit 3
"""


class Launch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.log = self.folder + "/data/indomitusos-boxes/last-problem.txt"
        for name, text in (("distrobox-enter", APP), ("podman", "#!/bin/sh\necho true\n"), ("notify-send", "#!/bin/sh\necho 1\n")):
            with open(f"{self.folder}/{name}", "w") as f:
                f.write(text)
            os.chmod(f"{self.folder}/{name}", 0o755)
        with open(f"{HERE}/indomitusos-box-launch") as f:
            script = f.read().replace("/usr/bin/distrobox-enter", self.folder + "/distrobox-enter")
        self.script = self.folder + "/launch"
        with open(self.script, "w") as f:
            f.write(script)

    def go(self, **more):
        p = subprocess.run(["python3", "-B", self.script, "b", "--", "writer", "/home/pat/MARK3 report.pdf"], capture_output=True, text=True,
                           env={"PATH": self.folder + ":/usr/bin:/bin", "HOME": self.folder, "XDG_DATA_HOME": self.folder + "/data", **more})
        self.assertEqual(p.returncode, 3, p.stderr)
        with open(self.log) as f:
            return p.stderr, f.read()

    def test_private(self):
        printed, kept = self.go()
        self.assertEqual(printed, "")
        for secret in ("MARK", "Secret", "letters", "Kim", "pat"):
            self.assertNotIn(secret, kept)
        self.assertIn("libfoo.so.1: cannot open shared object file", kept)      # what's needed to fix it
        self.assertEqual(os.stat(self.log).st_mode & 0o777, 0o600)

    def test_everything_on_request(self):
        printed, kept = self.go(INDOMITUSOS_BOX_LOG="1")
        self.assertIn("token=MARK1", printed)
        self.assertNotIn("MARK", kept)

    def test_not_kept_for_long(self):
        self.go()
        os.utime(self.log, (time.time() - 8 * 86400,) * 2)
        with open(self.folder + "/distrobox-enter", "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        subprocess.run(["python3", "-B", self.script, "b", "--", "writer"], env={"PATH": self.folder + ":/usr/bin:/bin",
                       "HOME": self.folder, "XDG_DATA_HOME": self.folder + "/data"}, check=True)
        self.assertFalse(os.path.exists(self.log))


if __name__ == "__main__":
    unittest.main()
