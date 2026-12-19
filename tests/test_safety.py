import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from credentials import configure
from machine import fingerprint, safe_disk, validate
from members import change
from provision import erase


class Safety(unittest.TestCase):
    def setUp(self):
        self.disk = dict(type="disk", serial="abc", model="test", size=10**12,
                         path="/dev/example", tran="nvme", rm=False, ro=False,
                         mountpoints=[None], fstype=None)
        self.data = dict(disk="/dev/disk/by-id/nvme-abc", hostname="hermes", admin="trent",
                         members={"trent": 1}, mac="02:00:00:00:00:01", domain="hermes.home.arpa",
                         trusted4="192.168.40.0/24", keys=["synthetic"])

    def test_disk_guard(self):
        self.assertTrue(safe_disk(self.disk))
        for field, value in (("tran", "usb"), ("rm", True), ("ro", True), ("serial", ""),
                             ("type", "loop"), ("size", 512), ("fstype", "iso9660")):
            self.assertFalse(safe_disk(self.disk | {field: value}))
        for mount in ("/iso", "/mnt", "/", "[SWAP]"):
            partition = self.disk | dict(type="part", mountpoints=[mount])
            self.assertFalse(safe_disk(self.disk | {"children": [partition]}))
        for kind in ("LVM2_member", "linux_raid_member", "zfs_member"):
            self.assertFalse(safe_disk(self.disk | {"fstype": kind}))

    @patch("provision.run")
    def test_dry_run_and_wrong_phrase_cannot_write(self, run):
        self.assertFalse(erase(self.data, self.disk, "not-a-program", True))
        with patch("builtins.input", return_value="yes"), self.assertRaises(ValueError):
            erase(self.data, self.disk, "not-a-program", False)
        run.assert_not_called()

    @patch("provision.run")
    def test_changed_disk_after_confirmation(self, run):
        with patch("builtins.input", return_value="ERASE /dev/disk/by-id/nvme-abc abc"), \
                patch("provision.disks", return_value={}), self.assertRaisesRegex(ValueError, "changed"):
            erase(self.data, self.disk, "not-a-program", False)
        run.assert_not_called()

    def test_ssh_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "disposable"
            subprocess.run(["ssh-keygen", "-q", "-N", "", "-t", "ed25519", "-f", path], check=True)
            self.assertIn("SHA256:", fingerprint(" ".join(path.with_suffix(".pub").read_text().split()[:2])))
        for bad in ("", "ssh-ed25519 garbage", "command=bad ssh-ed25519 x", "invalid\nother"):
            with self.assertRaises(ValueError):
                fingerprint(bad)

    @patch("machine.fingerprint")
    def test_lan(self, _):
        validate(self.data)
        for cidr in ["0.0.0.0/0", "8.8.8.0/24", "192.168.1.5/24", "10.0.0.0/8 accept"]:
            with self.assertRaises(ValueError):
                validate(self.data | {"trusted4": cidr})
        with self.assertRaises(ValueError):
            validate(self.data | {"trusted6": "::/0"})
        with self.assertRaises(ValueError):
            validate(self.data | {"keys": []})

    def test_disabled_slots_not_reused(self):
        for action, name in [("add", "alice"), ("disable", "alice"), ("add", "bob"), ("add", "alice")]:
            change(self.data, action, name)
        self.assertEqual(self.data["members"], {"trent": 1, "alice": 2, "bob": 3})
        for action, name in [("disable", "trent"), ("add", "../bad"), ("add", "all"), ("add", "bob")]:
            with self.assertRaises(ValueError):
                change(self.data, action, name)

    def test_stable_secrets(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "member"
            configure(folder, {"model": {}})
            values = {p: p.read_bytes() for p in folder.iterdir()}
            configure(folder)
            self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 and p.read_bytes() == content
                                for p, content in values.items()))
            configure(folder, rotate="api")
            self.assertNotEqual(values[folder / "api"], (folder / "api").read_bytes())
            self.assertEqual(values[folder / "signing"], (folder / "signing").read_bytes())


if __name__ == "__main__":
    unittest.main()
