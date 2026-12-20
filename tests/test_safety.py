import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from credentials import configure
from machine import fingerprint, github_username, lans4, lans6, parse_keys, safe_disk, validate
from members import change
from prompt import choose
from provision import erase, fetch_github_keys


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
        with patch("builtins.input", return_value="1"), self.assertRaises(ValueError):
            erase(self.data, self.disk, "not-a-program", False)
        run.assert_not_called()

    @patch("provision.run")
    def test_changed_disk_after_confirmation(self, run):
        with patch("builtins.input", side_effect=["2", "2"]), \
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

    @patch("machine.fingerprint")
    def test_additional_lans(self, _):
        lan = {"cidr": "192.168.50.0/24", "ssh": False}
        validate(self.data | {"additionalLans": [lan, {"cidr": "10.6.0.0/24", "ssh": True}]})
        for invalid in [None, [lan, lan], [lan | {"ssh": "false"}], [{"cidr": "10.0.0.0/8"}],
                        *[[lan | {"cidr": c}] for c in ("0.0.0.0/0", "192.168.40.0/25", "10.2.3.4/24",
                                                         "8.8.8.0/24", "10.0.0.0/8 accept")]]:
            with self.assertRaises(ValueError):
                validate(self.data | {"additionalLans": invalid})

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

    def test_github_username_and_empty_keys(self):
        self.assertEqual(github_username("r0whammer"), "r0whammer")
        self.assertEqual(github_username("github:r0whammer"), "r0whammer")
        self.assertEqual(github_username("@r0whammer"), "r0whammer")
        self.assertIsNone(github_username("ssh-ed25519 AAAA"))
        self.assertEqual(parse_keys(""), [])
        with patch("provision.output", return_value=""), self.assertRaisesRegex(ValueError, "no SSH public keys"):
            fetch_github_keys("r0whammer")

    def test_missing_github_keys_can_retry(self):
        from provision import keys
        key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"
        with patch("provision.fetch_github_keys", side_effect=[ValueError("none yet"), [key]]), \
                patch("provision.fingerprint", return_value="256 SHA256:x (ED25519)"), \
                patch("builtins.input", side_effect=["", "1", ""]):
            self.assertEqual(keys("r0whammer"), [key])
        with patch("provision.fetch_github_keys", side_effect=ValueError("none")), \
                patch("builtins.input", side_effect=["", "2"]), self.assertRaisesRegex(ValueError, "No administrator"):
            keys("r0whammer")

    def test_wifi_from_iso_networkmanager(self):
        from machine import nm_fields, wifi_connection
        self.assertEqual(nm_fields(r"Home\:5G:802-11-wireless:wlp3s0"), ["Home:5G", "802-11-wireless", "wlp3s0"])
        answers = {
            ("nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"):
                "Wired:802-3-ethernet:eno1\nHome\\:5G:802-11-wireless:wlp3s0",
            "802-11-wireless.ssid": "Home\\:5G",
            "802-11-wireless-security.key-mgmt": "sae",
            "802-11-wireless-security.psk": "correct horse battery",
            ("ethtool", "-P", "wlp3s0"): "Permanent address: 3c:21:9c:00:11:22",
        }

        def fake(*args):
            return answers.get(args) or answers[args[4]]

        with patch("machine.output", side_effect=fake):
            (wifi, psk), reason = wifi_connection()
        self.assertIsNone(reason)
        self.assertEqual(wifi, {"ssid": "Home:5G", "mac": "3c:21:9c:00:11:22"})
        self.assertEqual(psk, "correct horse battery")
        answers["802-11-wireless-security.key-mgmt"] = "wpa-eap"
        with patch("machine.output", side_effect=fake):
            found, reason = wifi_connection()
        self.assertIsNone(found)
        self.assertIn("personal", reason)

    def test_wifi_and_console_validation(self):
        from machine import valid_psk
        good = self.data | {"wifi": {"ssid": "Home", "mac": "3c:21:9c:00:11:22"}, "console": True}
        with patch("machine.fingerprint"):
            validate(good)
            for wifi in ({"ssid": 'Bad"Name', "mac": "3c:21:9c:00:11:22"},
                         {"ssid": "Home", "mac": "02:00:00:00:00:01"},
                         {"ssid": "x" * 33, "mac": "3c:21:9c:00:11:22"},
                         {"ssid": "Home", "mac": "3c:21:9c:00:11:22", "psk": "leak"}):
                with self.assertRaises(ValueError):
                    validate(good | {"wifi": wifi})
            with self.assertRaises(ValueError):
                validate(good | {"console": "yes"})
        self.assertTrue(valid_psk("eightchr"))
        self.assertTrue(valid_psk("a" * 64))
        self.assertFalse(valid_psk("short"))
        self.assertFalse(valid_psk("line\nbreak!"))

    def test_secret_files_are_root_only(self):
        from provision import write_secret
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lib/wifi.conf"
            write_secret(path, "psk_fallback=correct horse")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_text(), "psk_fallback=correct horse\n")

    def test_chatgpt_provider_signs_in_as_member_and_offers_models(self):
        import credentials
        calls = []

        def fake_run(args, **kwargs):
            calls.append(args)
            out = '["gpt-6-sol", "gpt-6-luna", "bad model!"]' if "-c" in args else ""
            return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

        with patch("credentials.sp.run", side_effect=fake_run), \
                patch("credentials.hermes_python", return_value="/nix/store/x-env/bin/python3"), \
                patch("builtins.input", side_effect=["", "2"]):
            result = credentials.provider_input("trent")
        self.assertEqual(result, {"model": {"provider": "openai-codex", "default": "gpt-6-luna"},
                                  "auth": "chatgpt"})
        signin = next(c for c in calls if "auth" in c)
        self.assertEqual(signin[:4], ["runuser", "-u", "hermes-trent", "--"])
        self.assertIn("HERMES_HOME=/var/lib/hermes-trent/.hermes", signin)
        self.assertIn("HERMES_MANAGED=nixos", signin)
        self.assertEqual(signin[-5:], ["add", "openai-codex", "--type", "oauth", "--no-browser"])
        self.assertNotIn("key", result)
        # The installer has no service user yet, so ChatGPT is deferred there.
        with patch("builtins.input", return_value=""):
            self.assertEqual(credentials.provider_input(), credentials.DEFERRED)

    def test_room_roles(self):
        data = self.data | dict(members={"trent": 1, "kitchen": 2}, rooms={"kitchen": "Kitchen"},
                                approvers=["trent"], localInference=True, roomLans=[self.data["trusted4"]])
        with patch("machine.fingerprint"):
            validate(data)
            for options in (dict(approvers=["kitchen"]), dict(localInference=False),
                            dict(pascalInference=True, localInference=False),
                            dict(pascalInference="yes"),
                            dict(roomLans=["192.168.99.0/24"]), dict(roomWebPorts=[0])):
                with self.assertRaises(ValueError):
                    validate(data | options)
            validate(change(data, "disable", "kitchen"))
            validate(change(data, "add", "kitchen"))
            self.assertEqual(data["rooms"], {"kitchen": "Kitchen"})

    def test_primary_login(self):
        data = self.data | {"primaryLogin": "alex"}
        with patch("machine.fingerprint"):
            validate(data)
            retired = data | {"disabled": {"alex": 4}}
            validate(retired)
            with self.assertRaises(ValueError):
                validate(change(retired, "add", "alex"))
            for conflict in ({"primaryLogin": "../bad"}, {"members": {"trent": 1, "alex": 2}},
                             {"pages": {"ha": {"domain": "alex.hermes.home.arpa"}}}):
                with self.assertRaises(ValueError):
                    validate(data | conflict)

    def test_proxy_validation(self):
        ok = self.data | {"proxies": {"ha": {"domain": "ha.home.arpa", "upstream": "http://192.168.3.76:8123"}}}
        with patch("machine.fingerprint"):
            validate(ok)
            for proxy in ({"domain": "hermes.home.arpa", "upstream": "http://192.168.3.76:8123"},
                          {"domain": "ha.example.com", "upstream": "http://192.168.3.76:8123"},
                          {"domain": "ha.home.arpa", "upstream": "http://8.8.8.8:80"},
                          {"domain": "ha.home.arpa", "upstream": "http://ha.local:8123"}):
                with self.assertRaises(ValueError):
                    validate(self.data | {"proxies": {"ha": proxy}})

    def test_page_validation(self):
        with patch("machine.fingerprint"):
            validate(self.data | {"pages": {"ha": {"domain": "ha.home.arpa"}}})
            for pages in ({"missing": {"domain": "missing.home.arpa"}},
                          {"ha": {"domain": "hermes.home.arpa"}},
                          {"ha": {"domain": "ha.home.arpa", "upstream": "http://192.168.3.76:8123"}}):
                with self.assertRaises(ValueError):
                    validate(self.data | {"pages": pages})
            with self.assertRaises(ValueError):
                validate(self.data | {"pages": {"ha": {"domain": "ha.home.arpa"}},
                                      "proxies": {"x": {"domain": "ha.home.arpa", "upstream": "http://192.168.3.76:80"}}})

    def test_detected_lans(self):
        text4 = "3: wlan0    inet 192.168.5.209/24 brd 192.168.5.255 scope global dynamic noprefixroute wlan0\n"
        self.assertEqual(lans4(text4), [("192.168.5.0/24", "wlan0")])
        text6 = "3: wlan0    inet6 fd12:3456:789a:1::42/64 scope global dynamic \n"
        self.assertEqual(lans6(text6), [("fd12:3456:789a:1::/64", "wlan0")])

    def test_choose_retries_and_defaults(self):
        with patch("builtins.input", side_effect=["nope", "9", ""]):
            self.assertEqual(choose("Pick", ["One", "Two"], 2), 2)
        with patch("builtins.input", return_value="1"):
            self.assertEqual(choose("Pick", ["One", "Two"], 2), 1)


if __name__ == "__main__":
    unittest.main()
