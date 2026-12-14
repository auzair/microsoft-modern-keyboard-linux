"""Exercise the real CLI with local stubs, without sudo or a Bluetooth controller."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


INSTALL = Path(__file__).resolve().with_name("install.sh")


class Installer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.bin = Path(temp.name)
        self.stub("uname", 'case "$1" in -s) echo Linux ;; -m) echo aarch64 ;; esac')
        self.stub("sudo", 'echo "$@" >> "$LOG"; [ "$*" = "systemctl start bluetooth.service" ]')
        self.stub("bluetoothctl", 'echo "Paired: yes"; echo "Connected: yes"')
        self.stub("lsusb", "exit 1")

    def stub(self, name, script):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + script + "\n")
        path.chmod(0o755)

    def invoke(self, *args, input="", ok=True):
        result = subprocess.run(
            [INSTALL, *args], cwd=self.bin, input=input, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5,
            env=dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", LOG=str(self.bin / "sudo.log")),
        )
        self.assertEqual(result.returncode == 0, ok, result.stdout)
        return result.stdout

    def test_menu_reprompts_and_quits(self):
        self.assertIn("Enter a number", self.invoke(input="9\nq\n"))
        self.assertFalse((self.bin / "sudo.log").exists())

    def test_read_only_checks(self):
        for output in (self.invoke("--check"), self.invoke(input="6\n")):
            self.assertIn("USB pairing", output)
            self.assertIn("--pair-only", output)
        self.assertFalse((self.bin / "sudo.log").exists())

    def test_invalid_options_fail_before_setup(self):
        for args, error in (
            (["--paired", "bad"], "Invalid Bluetooth address"),
            (["--index"], "needs a value"),
            (["--index", "-1"], "controller number"),
            (["--finger", "index"], "Invalid finger"),
            (["--pair-only", "--finger", "left-thumb"], "requires a fingerprint"),
            (["--verify", "--enroll"], "Choose one"),
            (["--paired", "--index", "1"], "USB pairing only"),
        ):
            with self.subTest(args=args):
                self.assertIn(error, self.invoke(*args, ok=False))
        self.assertFalse((self.bin / "sudo.log").exists())

    @unittest.skipIf(os.geteuid() == 0, "Installer requires a non-root user")
    def test_existing_bond_without_driver(self):
        output = self.invoke("--pair-only", "--paired", "aa:bb:cc:dd:ee:ff", "--skip-packages")
        self.assertIn("Wireless keyboard connected: AA:BB:CC:DD:EE:FF", output)
        self.assertNotIn("Building", output)

    @unittest.skipIf(os.geteuid() == 0, "Installer requires a non-root user")
    def test_wrong_hardware_stops_before_pairing(self):
        self.stub("btmgmt", "exit 1")
        self.assertIn("No wired", self.invoke("--pair-only", "--skip-packages", input="\n", ok=False))
        self.assertIn("x86-64", self.invoke("--paired", ok=False))
        self.assertFalse((self.bin / "sudo.log").exists())
